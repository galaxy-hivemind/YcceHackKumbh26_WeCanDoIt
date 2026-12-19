import { describe, expect, it } from "vitest";
import fixtureRaw from "../../tests/fixtures/routes_two_passages.json?raw";
import { routeRows } from "../src/structure";
import { badgesFor, caveatFor, chartModel, hasEstimate, NA, regimeText, riskText, tableRows, timeText, type TradeRoute } from "../src/tradeoff";

const fx = JSON.parse(fixtureRaw);
const R = (rank: number, risk: number, t: number, extra: Partial<TradeRoute> = {}): TradeRoute => ({
  rank, risk, time_min: { low: t - 0.5, nominal: t, high: t + 0.5 }, labels: [], dominated: false, dominated_by: [], safety_rank: 1, time_rank: 1, ...extra,
});

describe("formatters", () => {
  it("shows both numbers with what they mean and that speeds are assumed", () => {
    const x = R(2, 0.31, 1.5, { safety_rank: 1, time_rank: 2 });
    expect(riskText(x, 3)).toBe("risk 0.31 on a 0 to 1 scale (lower is lower estimated risk; safety rank 1 of 3)");
    expect(timeText(x, 3)).toBe("about 1.5 min (model range 1.0 to 2.0 with assumed speeds; time rank 2 of 3)");
    expect(regimeText({ rank: 1, regime_m: { upright: 1, crawl: 2.25, squeeze: 0 } })).toContain("2.3 m crawling");
  });
  it("says estimate not available instead of crashing when fields are missing or not numbers", () => {
    for (const bad of [{ rank: 1 }, { rank: 1, risk: "0.3" }, { rank: 1, risk: NaN, time_min: { low: 1, nominal: 1, high: 1 } }, { rank: 1, risk: 0.2, time_min: null }] as any[]) {
      expect(hasEstimate(bad)).toBe(false);
      expect(riskText(bad, 2)).toContain(NA); expect(timeText(bad, 2)).toContain(NA);
      expect(badgesFor(bad, 2)).toEqual([]);
    }
    expect(tableRows([{ rank: 1 } as any])[0]).toContain(NA);
    expect(chartModel([{ rank: 1 } as any], 400, 200)).toBeNull();
  });
});

describe("badges come from the server fields only (nothing is recomputed)", () => {
  it("maps labels, beaten and not-beaten exactly as given, even when the fields contradict each other", () => {
    const a = R(1, 0.2, 1, { labels: ["fastest", "safest"] });
    expect(badgesFor(a, 3).map((b) => b.text)).toEqual(["FASTEST (lowest estimated time)", "SAFEST (lowest estimated risk)", "NOT BEATEN"].filter(() => true).sort((x, y) => (x === "NOT BEATEN" ? 1 : y === "NOT BEATEN" ? -1 : 0)));
    // a route the server calls dominated shows BEATEN even though its numbers look best: the client does not recompute
    const odd = R(2, 0.0, 0.5, { dominated: true, dominated_by: [1, 3] });
    expect(badgesFor(odd, 3).map((b) => b.text)).toEqual(["BEATEN by Route 1, 3"]);
    expect(badgesFor(R(1, 0.2, 1), 1).map((b) => b.text)).toEqual(["ONLY ROUTE FOUND"]);
  });
  it("ignores unknown or hostile label strings", () => {
    const x = R(1, 0.2, 1, { labels: ["__proto__", "constructor", "<img src=x onerror=alert(1)>", "toString", "safest"] as any });
    expect(badgesFor(x, 2).map((b) => b.kind)).toEqual(["safest", "not-beaten"]);
    expect(tableRows([x])[0][6]).toBe("safest");
    expect(badgesFor({ ...R(1, 0.2, 1), labels: "safest" as any }, 2).map((b) => b.kind)).toEqual(["not-beaten"]);
  });
  it("the safest route that still has a problem says so and uses 'lower-risk' only negated", () => {
    const x = R(1, 0.4, 2, { labels: ["safest"], lower_risk: false, max_exposure: 0.3, retreat_ok: false, worst_point: { nearest_element: "wall_a" } });
    const c = caveatFor(x);
    expect(c).toBe("still passes within 0.4 m of a possible keystone (wall_a) and cannot be backed out with a casualty; not a lower-risk route");
    expect(caveatFor({ ...x, lower_risk: true })).toBe("");
    expect(caveatFor({ ...x, labels: ["fastest"] })).toBe("");
  });
});

describe("chart geometry", () => {
  const rs = [R(1, 0.0, 1.5, { labels: ["safest"] }), R(2, 0.4, 1.0, { labels: ["fastest"] }), R(3, 0.5, 2.0, { dominated: true, dominated_by: [1, 2] })];
  it("places points by the stated formulas", () => {
    const m = chartModel(rs, 400, 200)!;
    expect(m.box).toEqual({ x0: 48, y0: 14, x1: 382, y1: 162 });
    expect(m.xMax).toBe(2.5);                   // max high is 2.5, rounded up to a multiple of 0.5
    expect(m.yMax).toBe(0.5);
    const p2 = m.points.find((p) => p.rank === 2)!;
    expect(p2.x).toBeCloseTo(48 + (1.0 / 2.5) * 334, 6);
    expect(p2.y).toBeCloseTo(162 - (0.4 / 0.5) * 148, 6);
    expect(m.points.find((p) => p.rank === 1)!.y).toBe(162);   // risk 0 sits on the axis
    expect(m.points.map((p) => p.filled)).toEqual([true, true, false]);
    expect(m.points.map((p) => p.label)).toEqual(["R1 S", "R2 F", "R3"]);
  });
  it("the front is the not-beaten points ordered by time, data attributes and aria text list them", () => {
    const m = chartModel(rs, 400, 200)!;
    expect(m.front.map((p) => p.rank)).toEqual([2, 1]);
    expect(m.dataFront).toBe("1,2");
    expect(m.aria).toContain("3 routes"); expect(m.aria).toContain("Lowest estimated risk: Route 1");
    expect(m.aria).toContain("Lowest estimated time: Route 2"); expect(m.aria).toContain("Route 1, Route 2");
  });
  it("axis limits have floors and do not suffer from float rounding (0.3 stays 0.3)", () => {
    expect(chartModel([R(1, 0, 0.5)], 300, 200)!.xMax).toBe(1.0);
    expect(chartModel([R(1, 0, 0.5)], 300, 200)!.yMax).toBe(0.2);
    expect(chartModel([R(1, 0.3, 0.5), R(2, 0.1, 0.5)], 300, 200)!.yMax).toBe(0.3);
  });
  it("coincident points get distinct label offsets", () => {
    const m = chartModel([R(1, 0.2, 1), R(2, 0.2, 1), R(3, 0.2, 1)], 300, 200)!;
    expect(new Set(m.points.map((p) => p.dy)).size).toBe(3);
  });
});

describe("the saved two-passage answer", () => {
  it("rows and table rows agree with the server's labels", () => {
    const rows = routeRows(fx, 3);
    expect(rows.length).toBe(fx.routes.length);
    const safest = rows.find((r) => r.badges.some((b) => b.kind === "safest"))!, fastest = rows.find((r) => r.badges.some((b) => b.kind === "fastest"))!;
    expect(safest.rank).toBe(fx.tradeoff.safest_rank); expect(fastest.rank).toBe(fx.tradeoff.fastest_rank);
    expect(fastest.caveat).toBe(""); // the caveat is for the route labelled safest only, and here that route has none
    expect(safest.caveat).toBe("");
    expect(tableRows(fx.routes).length).toBe(fx.routes.length);
    expect(chartModel(fx.routes, 500, 220)!.points.length).toBe(fx.routes.length);
  });
  it("existing minimal route objects still work (no new fields)", () => {
    const rows = routeRows({ routes: [{ rank: 1, length_m: 4, min_width_m: 0.7, retreat_ok: true, max_exposure: 0 }] } as any, 3);
    expect(rows[0].badges).toEqual([]); expect(rows[0].risk).toContain(NA);
  });
});
