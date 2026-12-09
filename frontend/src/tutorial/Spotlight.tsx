import { useEffect, useState } from "react";
import { X } from "lucide-react";

type Props = {
  /** data-tutorial marker of the real control to highlight. */
  target: string;
  what: string;
  why: string;
  next: string;
  /** Module that contains the control, offered when it is not on screen. */
  moduleLabel?: string;
  onOpenModule?: () => void;
  onExit: () => void;
};

type Box = { top: number; left: number; width: number; height: number };

/**
 * Contextual overlay on the real interface: outlines the live control marked data-tutorial="<target>" and explains
 * what it is, why it matters and what comes next. It never clicks anything and lets every click pass through.
 */
export default function Spotlight({ target, what, why, next, moduleLabel, onOpenModule, onExit }: Props) {
  const [box, setBox] = useState<Box | null>(null);
  const [searched, setSearched] = useState(false);

  useEffect(() => {
    const find = () => document.querySelector<HTMLElement>(`[data-tutorial="${target}"]`);
    const measure = () => {
      const el = find();
      setSearched(true);
      if (!el) { setBox(null); return; }
      const r = el.getBoundingClientRect();
      setBox({ top: r.top, left: r.left, width: r.width, height: r.height });
    };
    const frame = window.requestAnimationFrame(() => {
      find()?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
      measure();
    });
    // Pages load their data asynchronously and studio controls appear late, so keep looking while open.
    const timer = window.setInterval(measure, 400);
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      window.cancelAnimationFrame(frame);
      window.clearInterval(timer);
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [target]);

  const pad = 6;
  const visible = box && box.width > 0 && box.height > 0;
  // Below the control when there is room, otherwise kept fully on screen (tall targets such as a whole section).
  const CALLOUT_HEIGHT = 330;
  const calloutTop = visible
    ? Math.max(12, Math.min(box.top + box.height + pad + 10, window.innerHeight - CALLOUT_HEIGHT))
    : 90;
  const calloutLeft = visible ? Math.max(12, Math.min(box.left, window.innerWidth - 360 - 440)) : 24;

  return (
    <div className="cf-tut-spot-layer" data-testid="tutorial-spotlight">
      {visible && (
        <div
          className="cf-tut-spot-ring"
          style={{ top: box.top - pad, left: box.left - pad, width: box.width + pad * 2, height: box.height + pad * 2 }}
        />
      )}
      <div className="cf-tut-callout" role="dialog" aria-label="Tutorial highlight" style={{ top: calloutTop, left: calloutLeft }}>
        <button className="cf-tut-callout-close" aria-label="Exit highlight" onClick={onExit}><X size={14} /></button>
        {!visible && searched && (
          <p className="cf-tut-callout-missing">
            This control is not on the screen right now. It is in {moduleLabel ?? "another module"}; some controls appear
            only after you choose a project or reach that step.
            {onOpenModule && <> <button className="cf-tut-link" onClick={onOpenModule}>Open {moduleLabel}</button></>}
          </p>
        )}
        <dl>
          <dt>What</dt><dd>{what}</dd>
          <dt>Why</dt><dd>{why}</dd>
          <dt>Next</dt><dd>{next}</dd>
        </dl>
        <button className="cf-stage-btn" onClick={onExit}>Exit highlight</button>
      </div>
    </div>
  );
}
