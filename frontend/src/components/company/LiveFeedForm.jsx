import React from "react";
import { TICKERS } from "../../constants";

export default function LiveFeedForm({
  feedTitle,
  feedSource,
  feedTicker,
  feedText,
  feedPromptTicker,
  submittingFeed,
  error,
  rerunTrace,
  onChangeTitle,
  onChangeSource,
  onChangeTicker,
  onChangeText,
  onSubmit,
}) {
  return (
    <div className="panel">
      <div className="panel-header">
        <h2 className="panel-title">Add Item to Live Feed &amp; Re-run</h2>
        <span style={{ fontSize: 12, color: "var(--ink-muted)" }}>
          Runs prompt-injection scan, manipulation rules, shock corroboration, and company re-analysis
        </span>
      </div>
      <form onSubmit={onSubmit}>
        <div className="three-col">
          <div className="field">
            <label htmlFor="feed-title">Headline / Title</label>
            <input
              id="feed-title"
              className="input"
              value={feedTitle}
              onChange={(e) => onChangeTitle(e.target.value)}
              placeholder="e.g. Q3 margin update or unverified rumour"
            />
          </div>
          <div className="field">
            <label htmlFor="feed-source">Source Name</label>
            <input
              id="feed-source"
              className="input"
              value={feedSource}
              onChange={(e) => onChangeSource(e.target.value)}
              placeholder="Judge Live Input"
            />
          </div>
          <div className="field">
            <label htmlFor="feed-ticker">Affected Company</label>
            <select
              id="feed-ticker"
              className="select"
              aria-describedby={feedPromptTicker ? "feed-ticker-error" : undefined}
              value={feedTicker}
              onChange={(e) => onChangeTicker(e.target.value)}
            >
              <option value="AUTO">Auto-detect from text</option>
              {TICKERS.map((t) => (
                <option key={t.ticker} value={t.ticker}>
                  {t.ticker} — {t.name}
                </option>
              ))}
            </select>
          </div>
        </div>
        {feedPromptTicker && (
          <div id="feed-ticker-error" className="alert alert-err" role="alert">
            No company name was detected in the item text. Please choose an Affected Company above and submit again.
          </div>
        )}
        <div className="field">
          <label htmlFor="feed-text">Article / Post / Document Text</label>
          <textarea
            id="feed-text"
            className="textarea"
            rows={4}
            aria-required="true"
            aria-describedby={error ? "company-error" : undefined}
            value={feedText}
            onChange={(e) => onChangeText(e.target.value)}
            placeholder="Paste any news headline, social post, or injection/manipulation test..."
          />
        </div>
        <button className="btn btn-brown" type="submit" disabled={submittingFeed}>
          {submittingFeed ? "Scanning, Verifying & Re-running..." : "Scan, Verify & Re-run Company"}
        </button>
      </form>

      {rerunTrace && (
        <div className="trace-box" aria-live="polite">
          <div className="kpi-label" style={{ color: "var(--brown-dark)", marginBottom: 8 }}>
            Live Re-run Step Trace ({rerunTrace.rerun.ticker})
          </div>
          <ol style={{ margin: 0, paddingLeft: 20 }}>
            <li>
              <strong>Safety Verdict</strong>:{" "}
              <span
                className={`badge ${
                  rerunTrace.add.safety_verdict?.status === "trusted" ? "badge-pos" : "badge-neg"
                }`}
              >
                {rerunTrace.add.safety_verdict?.status}
              </span>{" "}
              (layer: <span className="mono">{rerunTrace.add.safety_verdict?.layer}</span>) —{" "}
              {rerunTrace.add.safety_verdict?.reason}
            </li>
            <li>
              <strong>Evidence Used</strong>: {rerunTrace.rerun.evidence_used_count} verified cited claims
            </li>
            <li>
              <strong>Forecast Change</strong>:{" "}
              {rerunTrace.rerun.previous_probability != null
                ? `${(rerunTrace.rerun.previous_probability * 100).toFixed(1)}% -> ${(rerunTrace.rerun.new_probability * 100).toFixed(1)}% (${rerunTrace.rerun.delta >= 0 ? "+" : ""}${(rerunTrace.rerun.delta * 100).toFixed(1)} pp)`
                : `${(rerunTrace.rerun.new_probability * 100).toFixed(1)}%`}
            </li>
            <li>
              <strong>Why</strong>: {rerunTrace.rerun.what_changed_and_why}
            </li>
          </ol>
        </div>
      )}
    </div>
  );
}
