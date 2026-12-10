export function formatPct(value, digits = 1) {
  if (value == null || Number.isNaN(Number(value))) return "--";
  return `${(Number(value) * 100).toFixed(digits)}%`;
}

export function formatSignedPp(value, digits = 1) {
  if (value == null || Number.isNaN(Number(value))) return "--";
  const num = Number(value) * 100;
  return `${num >= 0 ? "+" : ""}${num.toFixed(digits)}pp`;
}

export function computeCitationTotals(citationStats = {}, citedClaims = []) {
  const statValues = Object.values(citationStats);
  if (statValues.length === 0) {
    return {
      totalProposed: citedClaims.length,
      totalPassed: citedClaims.length,
      totalDropped: 0,
    };
  }
  const totalProposed = statValues.reduce((acc, s) => acc + (s?.total || 0), 0);
  const totalPassed = statValues.reduce((acc, s) => acc + (s?.passed || 0), 0);
  const totalDropped = statValues.reduce((acc, s) => acc + (s?.dropped || 0), 0);
  return { totalProposed, totalPassed, totalDropped };
}

export function buildPriceChartLabel(selectedTicker, prices) {
  const firstPrice = prices?.[0];
  const lastPrice = prices?.[prices.length - 1];
  if (firstPrice && lastPrice) {
    return `${selectedTicker} versus Nifty 50 rebased price chart from ${firstPrice.date} to ${lastPrice.date}. ${selectedTicker} moved from ${firstPrice.stock_rebased} to ${lastPrice.stock_rebased}; Nifty 50 moved from ${firstPrice.nifty_rebased} to ${lastPrice.nifty_rebased}.`;
  }
  return `${selectedTicker} versus Nifty 50 rebased price chart.`;
}
