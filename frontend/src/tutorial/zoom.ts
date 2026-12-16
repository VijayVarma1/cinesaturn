/** Geometry for the full-screen diagram viewer (pure functions, unit-tested). */
export const MIN_ZOOM = 0.1;
export const MAX_ZOOM = 8;
export const STEP = 1.25;
export const clampZoom = (z: number) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, z));

export type View = { scale: number; x: number; y: number; fit: boolean };

/** Natural size of a Mermaid SVG (its viewBox, in CSS pixels at 100 %). */
export function svgNaturalSize(svg: Element): { w: number; h: number } {
  const vb = (svg.getAttribute("viewBox") ?? "").trim().split(/[\s,]+/).map(Number);
  if (vb.length === 4 && vb[2] > 0 && vb[3] > 0) return { w: vb[2], h: vb[3] };
  return { w: 800, h: 600 };
}

/** Fit the whole diagram inside a box, centred (like object-fit: contain). */
export function fitView(box: { width: number; height: number }, size: { w: number; h: number }, margin = 0.96): View {
  const scale = clampZoom(Math.min(box.width / size.w, box.height / size.h) * margin);
  return { scale, x: (box.width - size.w * scale) / 2, y: (box.height - size.h * scale) / 2, fit: true };
}

/** Zoom by `factor`, keeping the viewport point (cx, cy) fixed (under the cursor or at the centre). */
export function zoomAround(v: View, factor: number, cx: number, cy: number): View {
  const scale = clampZoom(v.scale * factor);
  const k = scale / v.scale;
  return { scale, x: cx - (cx - v.x) * k, y: cy - (cy - v.y) * k, fit: false };
}

/** 100 %: natural size, centred horizontally, top-aligned when taller than the viewport. */
export function actualSize(box: { width: number; height: number }, size: { w: number; h: number }): View {
  return { scale: 1, x: (box.width - size.w) / 2, y: Math.max(0, (box.height - size.h) / 2), fit: false };
}
