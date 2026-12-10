import React from "react";

export default function SummaryPanel({
  forecast,
  lang,
  isSpeaking,
  onToggleVoice,
  onSelectLang,
}) {
  return (
    <div className="panel">
      <div className="panel-header">
        <h2 className="panel-title">Plain-Language Summary (First-Time Investor)</h2>
        <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
          <button
            type="button"
            className={`btn ${isSpeaking ? "btn-brown" : "btn-secondary"}`}
            style={{ padding: "4px 10px", fontSize: 12 }}
            aria-pressed={isSpeaking}
            onClick={onToggleVoice}
            title="Listen to Judge summary and thesis"
          >
            <svg
              width="13"
              height="13"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
              {isSpeaking ? (
                <line x1="23" y1="9" x2="17" y2="15" />
              ) : (
                <>
                  <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
                  <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
                </>
              )}
            </svg>
            {isSpeaking ? "Stop Voice" : "Listen to Judge Brief"}
          </button>
          <button
            type="button"
            className={`btn ${lang === "en" ? "btn-brown" : "btn-secondary"}`}
            style={{ padding: "4px 10px", fontSize: 12 }}
            aria-pressed={lang === "en"}
            onClick={() => onSelectLang("en")}
          >
            English
          </button>
          <button
            type="button"
            className={`btn ${lang === "hi" ? "btn-brown" : "btn-secondary"}`}
            style={{ padding: "4px 10px", fontSize: 12 }}
            aria-pressed={lang === "hi"}
            onClick={() => onSelectLang("hi")}
          >
            Hindi
          </button>
        </div>
      </div>
      <p lang={lang === "hi" ? "hi" : "en"} style={{ margin: 0, fontSize: 14.5 }}>
        {lang === "hi"
          ? forecast.plain_hindi_summary || "Hindi summary unavailable."
          : forecast.plain_english_summary || "Summary unavailable."}
      </p>
    </div>
  );
}
