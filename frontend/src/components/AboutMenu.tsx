// About menu (toolbar, beside the Theme palette): README, Architecture, Acknowledgements & Credits.
// A dropdown anchored to its button; closes on outside click and Escape; arrow keys, Home/End and Enter work.
import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
import { BookOpen, HeartHandshake, Info, Network } from "lucide-react";

export type AboutTarget = "readme" | "architecture" | "credits";

const ITEMS: { id: AboutTarget; title: string; text: string; icon: typeof BookOpen }[] = [
  { id: "readme", title: "README", icon: BookOpen,
    text: "Product overview, installation, configuration and complete user instructions." },
  { id: "architecture", title: "Architecture", icon: Network,
    text: "Technical architecture, system components, workflows and diagrams." },
  { id: "credits", title: "Acknowledgements & Credits", icon: HeartHandshake,
    text: "The people, projects, open-source software, model creators and communities that made Cinesaturn possible." },
];

export default function AboutMenu({ onOpen }: { onOpen: (target: AboutTarget) => void }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const items = useRef<(HTMLButtonElement | null)[]>([]);

  useEffect(() => {
    if (!open) return;
    const outside = (e: MouseEvent) => { if (!wrap.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", esc);
    items.current[0]?.focus();
    return () => { document.removeEventListener("mousedown", outside); document.removeEventListener("keydown", esc); };
  }, [open]);

  function keys(e: ReactKeyboardEvent, i: number) {
    const n = ITEMS.length;
    const go = (j: number) => { e.preventDefault(); items.current[(j + n) % n]?.focus(); };
    if (e.key === "ArrowDown") go(i + 1);
    else if (e.key === "ArrowUp") go(i - 1);
    else if (e.key === "Home") go(0);
    else if (e.key === "End") go(n - 1);
    else if (e.key === "Tab") setOpen(false);
  }

  return (
    <div className="cf-about" ref={wrap}>
      <button ref={button} className={`icon-button about-button ${open ? "active" : ""}`} aria-label="About Cinesaturn"
        title="About Cinesaturn" aria-haspopup="menu" aria-expanded={open} data-tutorial="header-about"
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => { if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); } }}>
        <Info size={19} />
      </button>
      {open && (
        <div className="cf-about-menu" role="menu" aria-label="About Cinesaturn">
          {ITEMS.map((it, i) => (
            <button key={it.id} role="menuitem" ref={(el) => { items.current[i] = el; }} className="cf-about-item"
              onKeyDown={(e) => keys(e, i)} onClick={() => { setOpen(false); onOpen(it.id); }}>
              <span className="cf-about-icon"><it.icon size={18} /></span>
              <span><strong>{it.title}</strong><small>{it.text}</small></span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
