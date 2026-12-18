import { describe, expect, it } from "vitest";
import { dist, fmt, toThree, weightColour } from "../src/geometry";

describe("geometry helpers", () => {
  it("maps domain frame (Z up) to three.js frame (Y up) preserving handedness and distances", () => {
    expect(toThree([1, 2, -3])).toEqual([1, -3, -2]);
    const a: [number, number, number] = [0, 0, 0], b: [number, number, number] = [3, 4, -12];
    expect(dist(toThree(a), toThree(b))).toBeCloseTo(dist(a, b), 12);
    // x cross y = z in the domain; the mapped basis must satisfy the same relation (right-handedness kept)
    const ex = toThree([1, 0, 0]), ey = toThree([0, 1, 0]), ez = toThree([0, 0, 1]);
    const cross = [ex[1] * ey[2] - ex[2] * ey[1], ex[2] * ey[0] - ex[0] * ey[2], ex[0] * ey[1] - ex[1] * ey[0]];
    cross.forEach((v, i) => expect(v).toBeCloseTo(ez[i], 12)); // tolerance: avoids -0 vs 0
  });
  it("euclidean distance is exact for a 3-4-12 triple", () => {
    expect(dist([0, 0, 0], [3, 4, 12])).toBe(13);
  });
  it("weight colour is clamped and monotone in brightness", () => {
    expect(weightColour(-1)).toEqual(weightColour(0));
    expect(weightColour(2)).toEqual(weightColour(1));
    expect(weightColour(0.8)[0]).toBeGreaterThan(weightColour(0.2)[0]);
  });
  it("fmt never prints NaN", () => {
    expect(fmt(NaN)).toBe("—");
    expect(fmt(null)).toBe("—");
    expect(fmt(1.2345, 2)).toBe("1.23");
  });
});
