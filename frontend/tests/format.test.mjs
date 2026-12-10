import assert from "node:assert/strict";
import test from "node:test";
import {
  buildPriceChartLabel,
  computeCitationTotals,
  formatPct,
  formatSignedPp,
} from "../src/utils/format.js";

test("formatPct handles valid numbers and nullish inputs", () => {
  assert.equal(formatPct(0.625, 1), "62.5%");
  assert.equal(formatPct(0, 1), "0.0%");
  assert.equal(formatPct(null, 1), "--");
  assert.equal(formatPct(undefined, 1), "--");
});

test("formatSignedPp formats positive and negative adjustments", () => {
  assert.equal(formatSignedPp(0.05, 1), "+5.0pp");
  assert.equal(formatSignedPp(-0.075, 1), "-7.5pp");
  assert.equal(formatSignedPp(null, 1), "--");
});

test("computeCitationTotals sums per-agent stats and falls back to cited claims", () => {
  const fromStats = computeCitationTotals(
    {
      Bull: { total: 3, passed: 2, dropped: 1 },
      Bear: { total: 2, passed: 2, dropped: 0 },
    },
    [],
  );
  assert.deepEqual(fromStats, { totalProposed: 5, totalPassed: 4, totalDropped: 1 });

  const fallback = computeCitationTotals({}, [{ claim: "a" }, { claim: "b" }]);
  assert.deepEqual(fallback, { totalProposed: 2, totalPassed: 2, totalDropped: 0 });
});

test("buildPriceChartLabel produces accessible chart summary", () => {
  assert.equal(
    buildPriceChartLabel("TCS.NS", []),
    "TCS.NS versus Nifty 50 rebased price chart.",
  );
  const label = buildPriceChartLabel("TCS.NS", [
    { date: "2026-01-01", stock_rebased: 100, nifty_rebased: 100 },
    { date: "2026-06-01", stock_rebased: 112.5, nifty_rebased: 104.2 },
  ]);
  assert.match(label, /TCS\.NS moved from 100 to 112\.5/);
  assert.match(label, /Nifty 50 moved from 100 to 104\.2/);
});
