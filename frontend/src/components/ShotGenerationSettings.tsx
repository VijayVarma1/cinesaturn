import { Cpu, Sparkles } from "lucide-react";

import type { ImageModel, ImageProfile, ImageShot } from "../types";

type Props = {
  shot: ImageShot;
  models: ImageModel[];
  profiles: ImageProfile[];
  disabled: boolean;
  onChange: (body: { model?: string | null; profile?: string | null; use_default_model?: boolean }) => void;
  onGenerate: () => void;
};

const KIND_LABEL: Record<string, string> = { character: "Characters", location: "Locations", prop: "Props" };

/** What a shot will be generated with: its own image model and quality profile (saved per shot), and its references. */
export default function ShotGenerationSettings({ shot, models, profiles, disabled, onChange, onGenerate }: Props) {
  const gs = shot.generation_settings;
  if (!gs || shot.shot.shot_type === "text_card") return null;
  const effective = models.find((m) => m.key === gs.effective_model);
  const ready = models.filter((m) => m.selectable);
  const profile = profiles.find((p) => p.key === gs.effective_profile);
  const hq = gs.effective_profile === "high_quality";
  const byKind: Record<string, string[]> = {};
  for (const r of shot.identity_refs ?? []) (byKind[r.kind] ??= []).push(r.name);
  const usable = !effective || effective.selectable || effective.status === "available";

  return (
    <div className="cf-shot-gen" data-testid={`shot-gen-${shot.shot_id}`}>
      <div className="cf-shot-gen-row">
        <label>
          <span>Model</span>
          <select aria-label={`Image model for ${shot.shot_id}`} value={gs.model_key ?? ""} disabled={disabled}
            onChange={(e) => onChange(e.target.value ? { model: e.target.value } : { use_default_model: true })}>
            <option value="">Default ({models.find((m) => m.default)?.display_name ?? gs.effective_model ?? "—"})</option>
            {ready.map((m) => <option key={m.key} value={m.key}>{m.display_name}</option>)}
            {gs.model_key && !ready.some((m) => m.key === gs.model_key) && (
              <option value={gs.model_key} disabled>{effective?.display_name ?? gs.model_key} — {effective?.status_label ?? "not found"}</option>
            )}
          </select>
        </label>
        <label>
          <span>Quality</span>
          <select aria-label={`Quality profile for ${shot.shot_id}`} value={gs.quality_profile ?? gs.effective_profile} disabled={disabled}
            onChange={(e) => onChange({ profile: e.target.value })} title={profile?.description}>
            {profiles.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
          </select>
        </label>
        <button className="cf-stage-btn" disabled={disabled || !usable} onClick={onGenerate}
          title="Generate a new version of this shot with its model and quality profile">
          <Sparkles size={12} /> Generate this shot
        </button>
      </div>
      <small className="cf-muted">
        <strong className={effective?.selectable ? "" : "cf-err-count"}>{effective?.display_name ?? gs.effective_model ?? "No model"}</strong>
        {" "}· {effective ? effective.status_label : "status unknown"}
        {" "}· {shot.aspect_ratio ?? "16:9"} · {hq ? `${Math.round(shot.width * 1.5 / 8) * 8}×${Math.round(shot.height * 1.5 / 8) * 8}` : `${shot.width}×${shot.height}`}
        {" "}· <Cpu size={11} /> {effective?.vram ?? "VRAM unknown"}
      </small>
      {Object.keys(byKind).length > 0 && (
        <small className="cf-muted">
          {Object.entries(byKind).map(([k, names]) => `${KIND_LABEL[k] ?? k}: ${names.join(", ")}`).join(" · ")}
        </small>
      )}
    </div>
  );
}
