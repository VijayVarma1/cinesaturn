import { describe, expect, it } from "vitest";

import { MAX_ZOOM, MIN_ZOOM, actualSize, fitView, svgNaturalSize, zoomAround } from "./zoom";

describe("diagram zoom geometry", () => {
  const box = { width: 1200, height: 800 };
  const tall = { w: 821.64, h: 1668.33 };   // the "Automatic model discovery and validation" diagram

  it("reads the natural size from the viewBox", () => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 821.640625 1668.328125");
    expect(svgNaturalSize(svg)).toEqual({ w: 821.640625, h: 1668.328125 });
    expect(svgNaturalSize(document.createElementNS("http://www.w3.org/2000/svg", "svg"))).toEqual({ w: 800, h: 600 });
  });

  it("fits the whole diagram, centred, without distortion", () => {
    const v = fitView(box, tall);
    expect(v.fit).toBe(true);
    expect(tall.h * v.scale).toBeLessThanOrEqual(box.height);
    expect(tall.w * v.scale).toBeLessThanOrEqual(box.width);
    expect(v.x + (tall.w * v.scale) / 2).toBeCloseTo(box.width / 2);
    expect(v.y + (tall.h * v.scale) / 2).toBeCloseTo(box.height / 2);
  });

  it("zooms around a point, keeping it fixed, within limits", () => {
    const v = { scale: 1, x: 100, y: 50, fit: true };
    const z = zoomAround(v, 2, 400, 300);
    expect(z.scale).toBe(2);
    expect(z.fit).toBe(false);
    // the diagram point under (400, 300) stays under it: (400-100)/1 == (400-z.x)/2
    expect((400 - z.x) / z.scale).toBeCloseTo((400 - v.x) / v.scale);
    expect((300 - z.y) / z.scale).toBeCloseTo((300 - v.y) / v.scale);
    expect(zoomAround(v, 1000, 0, 0).scale).toBe(MAX_ZOOM);
    expect(zoomAround(v, 0.0001, 0, 0).scale).toBe(MIN_ZOOM);
  });

  it("100 % is the natural size, centred horizontally and top-aligned when taller", () => {
    const v = actualSize(box, tall);
    expect(v.scale).toBe(1);
    expect(v.y).toBe(0);
    expect(v.x).toBeCloseTo((1200 - 821.64) / 2);
  });
});
