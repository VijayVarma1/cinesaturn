//! CineForge AI Studio desktop shell (Phase 9).
//!
//! Starts the bundled local service (backend\cineforge-backend.exe), waits for its READY line, then opens the
//! studio window pointed at http://127.0.0.1:<port>. The service is bound to loopback only and stops when this
//! window closes: the shell writes "shutdown" to its stdin and waits up to 15 s; the service also stops on its
//! own if the shell process disappears. No network access, no telemetry, nothing installed system-wide.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::{mpsc, Mutex};
use std::time::Duration;

use tauri::{AppHandle, Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};

const START_TIMEOUT: Duration = Duration::from_secs(300); // first start may run a verified database upgrade

struct Backend {
    child: Mutex<Option<Child>>,
    stdin: Mutex<Option<ChildStdin>>,
}

enum Startup {
    Ready(serde_json::Value),
    Failed(String),
}

fn backend_exe(app: &AppHandle) -> Result<PathBuf, String> {
    if let Ok(path) = std::env::var("CINEFORGE_BACKEND_EXE") {
        return Ok(PathBuf::from(path)); // development override
    }
    let dir = app.path().resource_dir().map_err(|e| e.to_string())?;
    let name = if cfg!(windows) { "cineforge-backend.exe" } else { "cineforge-backend" };
    let exe = dir.join("backend").join(name);
    if exe.exists() {
        Ok(exe)
    } else {
        Err(format!("The CineForge service was not found at {}. Please reinstall CineForge AI Studio.", exe.display()))
    }
}

/// Portable copy: a portable.flag file next to the program keeps all data beside it.
fn portable_home() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    let dir = exe.parent()?;
    if dir.join("portable.flag").exists() {
        Some(dir.join("CineForgeData"))
    } else {
        None
    }
}

fn start_backend(app: &AppHandle) -> Result<(Child, ChildStdin, mpsc::Receiver<Startup>), String> {
    let exe = backend_exe(app)?;
    let mut cmd = Command::new(&exe);
    if let Some(home) = portable_home() {
        cmd.arg("--home").arg(home);
    }
    cmd.arg("serve")
        .arg("--watch-stdin")
        .arg("--parent-pid")
        .arg(std::process::id().to_string())
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    if let Some(dir) = exe.parent() {
        cmd.current_dir(dir);
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW: no console window for the service
    }
    let mut child = cmd.spawn().map_err(|e| format!("Could not start the CineForge service: {e}"))?;
    let stdin = child.stdin.take().ok_or("The CineForge service has no input pipe.")?;
    let stdout = child.stdout.take().ok_or("The CineForge service has no output pipe.")?;
    let (tx, rx) = mpsc::channel();
    std::thread::spawn(move || {
        let mut sent = false;
        for line in BufReader::new(stdout).lines() {
            let Ok(line) = line else { break };
            if sent {
                continue; // keep draining so the service never blocks on a full pipe
            }
            if let Some(rest) = line.strip_prefix("CINEFORGE_READY ") {
                let info = serde_json::from_str(rest).unwrap_or(serde_json::Value::Null);
                let _ = tx.send(Startup::Ready(info));
                sent = true;
            } else if let Some(rest) = line.strip_prefix("CINEFORGE_FAILED ") {
                let message = serde_json::from_str::<serde_json::Value>(rest)
                    .ok()
                    .and_then(|v| v.get("message").and_then(|m| m.as_str()).map(String::from))
                    .unwrap_or_else(|| rest.to_string());
                let _ = tx.send(Startup::Failed(message));
                sent = true;
            }
        }
        if !sent {
            let _ = tx.send(Startup::Failed("The CineForge service stopped during start-up.".into()));
        }
    });
    Ok((child, stdin, rx))
}

fn stop_backend(app: &AppHandle) {
    let state = app.state::<Backend>();
    // Take each value out first, so the mutex guard is released before `state` goes out of scope.
    let stdin = state.stdin.lock().unwrap().take();
    let child = state.child.lock().unwrap().take();
    if let Some(mut stdin) = stdin {
        let _ = stdin.write_all(b"shutdown\n");
        let _ = stdin.flush();
        drop(stdin); // closing the pipe is also a stop signal for the service
    }
    if let Some(mut child) = child {
        for _ in 0..150 {
            match child.try_wait() {
                Ok(Some(_)) => return,
                Ok(None) => std::thread::sleep(Duration::from_millis(100)),
                Err(_) => break,
            }
        }
        let _ = child.kill(); // last resort after 15 s; the database is protected by SQLite transactions
        let _ = child.wait();
    }
}

fn open_main(app: &AppHandle, outcome: Result<serde_json::Value, String>) {
    let (page, script) = match outcome {
        Ok(info) => {
            let url = info.get("url").and_then(|u| u.as_str()).unwrap_or("http://127.0.0.1:38100").to_string();
            ("index.html", format!("window.__CINEFORGE_API__ = {};", serde_json::to_string(&url).unwrap()))
        }
        Err(message) => (
            "startup-error.html",
            format!("window.__CINEFORGE_STARTUP_ERROR__ = {};", serde_json::to_string(&message).unwrap()),
        ),
    };
    let built = WebviewWindowBuilder::new(app, "main", WebviewUrl::App(page.into()))
        .title("CineForge AI Studio")
        .inner_size(1440.0, 900.0)
        .min_inner_size(1024.0, 680.0)
        .initialization_script(&script)
        .build();
    if let Some(splash) = app.get_webview_window("splash") {
        let _ = splash.close();
    }
    if built.is_err() {
        stop_backend(app);
        app.exit(1);
    }
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .manage(Backend { child: Mutex::new(None), stdin: Mutex::new(None) })
        .setup(|app| {
            WebviewWindowBuilder::new(app, "splash", WebviewUrl::App("starting.html".into()))
                .title("CineForge AI Studio")
                .inner_size(460.0, 280.0)
                .resizable(false)
                .center()
                .build()?;
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                let outcome = match start_backend(&handle) {
                    Ok((child, stdin, rx)) => {
                        let state = handle.state::<Backend>();
                        *state.child.lock().unwrap() = Some(child);
                        *state.stdin.lock().unwrap() = Some(stdin);
                        match rx.recv_timeout(START_TIMEOUT) {
                            Ok(Startup::Ready(info)) => Ok(info),
                            Ok(Startup::Failed(message)) => Err(message),
                            Err(_) => Err("The CineForge service did not start within 5 minutes.".into()),
                        }
                    }
                    Err(message) => Err(message),
                };
                let main_thread = handle.clone();
                let _ = handle.run_on_main_thread(move || open_main(&main_thread, outcome));
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("CineForge could not start its window")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                stop_backend(app);
            }
        });
}
