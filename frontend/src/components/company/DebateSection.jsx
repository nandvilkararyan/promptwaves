import React from "react";

export default function DebateSection({ stances, citStats, claims }) {
  return (
    <>
      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Agent Debate Stances (Bull / Bear / Risk)</h2>
        </div>
        <div className="three-col">
          {["Bull", "Bear", "Risk"].map((role) => {
            const st = citStats[role] || {};
            return (
              <div
                key={role}
                style={{
                  border: "1px solid var(--border)",
                  padding: 12,
                  background: "var(--bg)",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                  <strong>{role} Analyst</strong>
                  <span className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                    Pass: {st.passed || 0} / Drop: {st.dropped || 0}
                  </span>
                </div>
                <p style={{ margin: 0, fontSize: 13 }}>{stances[role] || "No stance recorded."}</p>
              </div>
            );
          })}
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Verified Cited Evidence ({claims.length})</h2>
        </div>
        {claims.length === 0 ? (
          <p>No verified cited claims from sources (quant baseline only or API keys not yet used).</p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {claims.map((cl, idx) => (
              <div key={`${cl.doc_id}-${idx}`} style={{ borderBottom: "1px solid var(--border)", paddingBottom: 10 }}>
                <div style={{ fontWeight: 600 }}>{cl.claim}</div>
                <div style={{ fontSize: 12, color: "var(--ink-muted)", marginTop: 2 }}>
                  Source:{" "}
                  {cl.url ? (
                    <a href={cl.url} target="_blank" rel="noreferrer">
                      {cl.source || "Document"}
                    </a>
                  ) : (
                    cl.source || "Document"
                  )}{" "}
                  | <span className="mono">doc_id={cl.doc_id}</span> | published{" "}
                  <span className="mono">{(cl.published_at || "N/A").slice(0, 10)}</span>
                </div>
                <div className="quote-box">&ldquo;{cl.quote}&rdquo;</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );
}
