// Dashboard production overview: every number is counted from the studio database (/api/system/summary) or read
// from the disk (/api/system/storage). Nothing is estimated or invented; while loading or offline a dash is shown.
import { useEffect, useState } from "react";
import { Clapperboard, Film, FileImage, HardDrive, Images, ScrollText, Video } from "lucide-react";

import { API_URL, api } from "../api/client";
import type { StudioStorage } from "../types";

type Summary = { projects: number; projects_active: number; scenes: number; images: number; images_approved: number;
  video_clips: number; audio_files: number; ai_jobs_succeeded: number; final_renders: number; designs: number;
  design_exports: number };

const gb = (n: number) => (n >= 1024 ** 3 ? `${(n / 1024 ** 3).toFixed(1)} GB` : `${Math.max(0, n / 1024 ** 2).toFixed(0)} MB`);

export default function DashboardMetrics({ refreshKey }: { refreshKey: number }) {
  const [s, setS] = useState<Summary | null>(null);
  const [st, setSt] = useState<StudioStorage | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let cancelled = false;
    fetch(`${API_URL}/api/system/summary`).then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((v) => { if (!cancelled) { setS(v); setFailed(false); } }).catch(() => { if (!cancelled) setFailed(true); });
    api.storage().then((v) => { if (!cancelled) setSt(v); }).catch(() => undefined);
    return () => { cancelled = true; };
  }, [refreshKey]);
  const n = (v: number | undefined) => (v === undefined ? "—" : String(v));
  const tiles = [
    { icon: Film, cls: "purple-icon", label: "Projects", value: n(s?.projects),
      note: s ? `${s.projects_active} active` : "Across your workspace" },
    { icon: ScrollText, cls: "blue-icon", label: "Screenplay scenes", value: n(s?.scenes), note: "Written in all projects" },
    { icon: Images, cls: "green-icon", label: "Images", value: n(s?.images),
      note: s ? `${s.images_approved} approved` : "Generated and imported" },
    { icon: Video, cls: "orange-icon", label: "Video clips", value: n(s?.video_clips),
      note: s ? `${s.audio_files} audio files` : "Movement and lip sync" },
    { icon: Clapperboard, cls: "purple-icon", label: "Final films rendered", value: n(s?.final_renders),
      note: s ? `${s.ai_jobs_succeeded} AI generations completed` : "Completed renders" },
    { icon: FileImage, cls: "blue-icon", label: "Posters and banners", value: n(s?.designs),
      note: s ? `${s.design_exports} exports` : "Poster & Banner Studio" },
  ];
  return (
    <>
      {failed && <p className="cf-stage-error" role="alert">The figures could not be read (is the local service running?).</p>}
      <div className="stats-grid dashboard-stats" data-testid="dashboard-metrics">
        {tiles.map((t) => (
          <div className="stat-card" key={t.label}>
            <div className={`stat-icon ${t.cls}`}><t.icon /></div>
            <span>{t.label}</span>
            <h3>{t.value}</h3>
            <small>{t.note}</small>
          </div>
        ))}
        <div className="stat-card storage-stat">
          <div className="stat-icon green-icon"><HardDrive /></div>
          <span>Studio storage</span>
          <h3>{st ? gb(st.data_bytes) : "—"}</h3>
          <small>{st ? `${gb(st.drive_free)} free on the drive · ${st.drive_used_percent}% used` : "Reading storage…"}</small>
          {st && <div className="storage-bar" aria-hidden="true"><div style={{ width: `${st.drive_used_percent}%` }} /></div>}
        </div>
      </div>
    </>
  );
}
