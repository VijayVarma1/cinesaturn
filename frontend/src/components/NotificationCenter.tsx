import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, Bell, CheckCheck, CheckCircle2, CircleAlert, Clock, LoaderCircle, Server } from "lucide-react";

import { api, type AppNotification, type NotificationList, type WorkspaceTarget } from "../api/client";
import { relativeTime } from "../utils/format";

const POLL_MS = 60_000;

function Icon({ n }: { n: AppNotification }) {
  if (n.category === "system") return <Server size={16} />;
  if (n.severity === "error") return <CircleAlert size={16} />;
  if (n.severity === "warning") return <AlertTriangle size={16} />;
  if (n.category === "approval") return <Clock size={16} />;
  return <CheckCircle2 size={16} />;
}

/** Bell + notification centre: approvals waiting for you, finished or failed AI jobs and renders, runtime problems.
 *  Read state is stored by the backend in the settings folder, so it survives restarts. */
export default function NotificationCenter({ onOpen }: { onOpen: (target: WorkspaceTarget) => void }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<NotificationList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const root = useRef<HTMLDivElement>(null);

  // State is only set when the request settles (never synchronously inside an effect).
  const load = useCallback(() => api.notifications()
    .then((d) => { setData(d); setError(null); })
    .catch((e) => setError(e instanceof Error ? e.message : String(e))), []);

  useEffect(() => {
    void load();
    const t = window.setInterval(() => void load(), POLL_MS);
    return () => window.clearInterval(t);
  }, [load]);

  useEffect(() => {
    if (!open) return;
    void load();                                   // fresh list each time the panel opens
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { e.stopPropagation(); setOpen(false); } };
    const onDown = (e: MouseEvent) => { if (root.current && !root.current.contains(e.target as Node)) setOpen(false); };
    window.addEventListener("keydown", onKey, true);
    document.addEventListener("mousedown", onDown);
    return () => { window.removeEventListener("keydown", onKey, true); document.removeEventListener("mousedown", onDown); };
  }, [open, load]);

  const markRead = async (ids: string[]) => {
    setData((d) => d && { items: d.items.map((n) => (ids.includes(n.id) ? { ...n, read: true } : n)),
      unread: d.items.filter((n) => !n.read && !ids.includes(n.id)).length });
    try { await api.markNotificationsRead(ids); } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
  };
  const markAll = async () => {
    setData((d) => d && { items: d.items.map((n) => ({ ...n, read: true })), unread: 0 });
    try { await api.markAllNotificationsRead(); await load(); } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
  };
  const openItem = (n: AppNotification) => {
    if (!n.read) void markRead([n.id]);
    setOpen(false);
    onOpen(n.target);
  };

  const unread = data?.unread ?? 0;
  return (
    <div className="cf-notify" ref={root}>
      <button className={`icon-button cf-notify-button ${open ? "active" : ""}`} aria-haspopup="dialog" aria-expanded={open}
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"} title="Notifications"
        onClick={() => setOpen((o) => !o)}>
        <Bell size={19} />
        {unread > 0 && <span className="cf-notify-badge" data-testid="notification-badge">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && (
        <div className="cf-notify-panel" role="dialog" aria-label="Notifications" data-testid="notification-panel">
          <header className="cf-notify-head">
            <strong>Notifications</strong>
            <button className="text-button" onClick={() => void markAll()} disabled={!unread}>
              <CheckCheck size={14} /> Mark all as read
            </button>
          </header>
          <div className="cf-notify-list">
            {error && !data ? (
              <p className="cf-notify-empty" role="alert">Could not load notifications: {error}{" "}
                <button className="text-button" onClick={() => void load()}>Retry</button></p>
            ) : !data ? (
              <p className="cf-notify-empty"><LoaderCircle className="cf-spinner" size={16} /> Loading…</p>
            ) : data && data.items.length === 0 ? (
              <p className="cf-notify-empty" data-testid="notification-empty">
                You're all caught up. Approvals waiting for you, finished or failed jobs and renders, and runtime
                problems will appear here.</p>
            ) : (
              data?.items.map((n) => (
                <div key={n.id} className={`cf-notify-item ${n.read ? "" : "unread"} sev-${n.severity}`}
                  data-testid={`notification-${n.id}`}>
                  <button className="cf-notify-main" onClick={() => openItem(n)}>
                    <span className="cf-notify-icon"><Icon n={n} /></span>
                    <span className="cf-notify-text">
                      <strong>{n.title}</strong>
                      <small>{n.detail}</small>
                      <time dateTime={n.at ?? undefined} title={n.at ? new Date(n.at).toLocaleString() : "Current state"}>
                        {relativeTime(n.at)}</time>
                    </span>
                  </button>
                  {!n.read && (
                    <button className="cf-notify-mark" aria-label={`Mark as read: ${n.title}`} title="Mark as read"
                      onClick={() => void markRead([n.id])}><span className="cf-notify-dot" /></button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
