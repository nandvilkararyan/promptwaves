import React from "react";
import { formatPct, formatSignedPp } from "../../utils/format";

export default function CompanyKpiGrid({
  forecast,
  isOut,
  totalProposed,
  totalPassed,
  totalDropped,
}) {
  const debate = forecast?.debate || {};
  const passRate =
    totalProposed > 0
      ? `${((debate.overall_citation_pass_rate ?? totalPassed / totalProposed) * 100).toFixed(0)}%`
      : "--";

  return (
    <div className="kpi-grid">
      <div className="kpi-card">
        <div className="kpi-label">4-Week Direction</div>
        <div className="kpi-value" style={{ fontSize: 16 }}>
          <span className={`badge ${isOut ? "badge-pos" : "badge-neg"}`}>
            {forecast.direction}
          </span>
        </div>
        <div className="kpi-note">Horizon: {forecast.horizon}</div>
      </div>
      <div className="kpi-card">
        <div className="kpi-label">Final Probability</div>
        <div className="kpi-value">{formatPct(forecast.probability, 1)}</div>
        <div className="kpi-note">Clipped to [5%, 95%]</div>
      </div>
      <div className="kpi-card">
        <div className="kpi-label">Quant Base / Judge Adj</div>
        <div className="kpi-value">
          {formatPct(forecast.base_probability, 1)} / {formatSignedPp(forecast.adjustment, 1)}
        </div>
        <div className="kpi-note">Bounded +/- 10.0pp</div>
      </div>
      <div className="kpi-card">
        <div className="kpi-label">Citation Pass Rate</div>
        <div className="kpi-value">{passRate}</div>
        <div className="kpi-note">
          {totalProposed > 0
            ? `Verified claims: ${totalPassed} of ${totalProposed} proposed (${totalDropped} dropped)`
            : "No verifiable claims (no usable evidence)"}
        </div>
      </div>
    </div>
  );
}
