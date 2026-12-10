import React, { useEffect, useState } from "react";
import { api } from "../api";
import { TICKERS } from "../constants";
import { computeCitationTotals } from "../utils/format";
import CompanyKpiGrid from "./company/CompanyKpiGrid";
import DebateSection from "./company/DebateSection";
import LiveFeedForm from "./company/LiveFeedForm";
import PriceChartPanel from "./company/PriceChartPanel";
import SummaryPanel from "./company/SummaryPanel";

function buildSpeechScript(meta, forecast, lang) {
  const probPct = (forecast.probability * 100).toFixed(1);
  if (lang === "hi") {
    return `${meta.name}. अगले 4 हफ्तों का अनुमान: ${probPct} प्रतिशत संभावना। ${
      forecast.plain_hindi_summary || ""
    } यह केवल शैक्षिक शोध है, निवेश सलाह नहीं।`;
  }
  return [
    `${meta.name}. 4-week outlook: ${forecast.direction}, with ${probPct} percent probability.`,
    `Plain language summary: ${forecast.plain_english_summary || ""}`,
    `Judge thesis: ${forecast.thesis || ""}`,
    forecast.risks?.length ? `Key risks: ${forecast.risks.join(". ")}.` : "",
    forecast.what_would_change_view?.length
      ? `What would change this view: ${forecast.what_would_change_view.join(". ")}.`
      : "",
    "Educational research only, not investment advice.",
  ]
    .filter(Boolean)
    .join(" ");
}

export default function CompanyPage({ selectedTicker, onChangeTicker }) {
  const [forecast, setForecast] = useState(null);
  const [prices, setPrices] = useState([]);
  const [lang, setLang] = useState("en");
  const [loading, setLoading] = useState(true);
  const [runningAgents, setRunningAgents] = useState(false);
  const [error, setError] = useState("");

  const [feedTitle, setFeedTitle] = useState("");
  const [feedSource, setFeedSource] = useState("Live Feed Input");
  const [feedText, setFeedText] = useState("");
  const [feedTicker, setFeedTicker] = useState("AUTO");
  const [submittingFeed, setSubmittingFeed] = useState(false);
  const [rerunTrace, setRerunTrace] = useState(null);
  const [feedPromptTicker, setFeedPromptTicker] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);

  const stopSpeech = () => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setIsSpeaking(false);
  };

  useEffect(() => () => stopSpeech(), [selectedTicker]);

  useEffect(() => {
    let active = true;
    const loadCompany = async () => {
      setLoading(true);
      setError("");
      setRerunTrace(null);
      try {
        const [fcRes, prRes] = await Promise.all([
          api.getForecast(selectedTicker),
          api.getPrices(selectedTicker),
        ]);
        if (!active) return;
        setForecast(fcRes.found ? fcRes.forecast : null);
        setPrices(prRes.series || []);
      } catch (err) {
        if (active) setError(err.message);
      } finally {
        if (active) setLoading(false);
      }
    };
    loadCompany();
    return () => {
      active = false;
    };
  }, [selectedTicker]);

  const handleRunAgents = async () => {
    setRunningAgents(true);
    setError("");
    try {
      const res = await api.analyzeTicker(selectedTicker);
      setForecast(res);
      const prRes = await api.getPrices(selectedTicker);
      setPrices(prRes.series || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setRunningAgents(false);
    }
  };

  const handleFeedSubmit = async (e) => {
    e.preventDefault();
    if (!feedText.trim()) {
      setError("Please enter headline or document text to inject.");
      return;
    }
    setSubmittingFeed(true);
    setError("");
    setFeedPromptTicker(false);
    try {
      const addRes = await api.addFeedItem({
        ticker: feedTicker === "AUTO" ? "" : feedTicker,
        title: feedTitle || "Live Feed Item",
        source: feedSource || "Live Feed Input",
        text: feedText,
      });

      if (addRes.needs_ticker_selection) {
        setFeedPromptTicker(true);
        return;
      }

      const targetTicker = addRes.ticker || selectedTicker;
      if (targetTicker !== selectedTicker && TICKERS.some((t) => t.ticker === targetTicker)) {
        onChangeTicker(targetTicker);
      }

      const rerunRes = await api.rerunTicker(targetTicker, addRes.doc_id);
      setRerunTrace({ add: addRes, rerun: rerunRes });
      if (rerunRes.forecast) {
        setForecast(rerunRes.forecast);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmittingFeed(false);
    }
  };

  const meta = TICKERS.find((t) => t.ticker === selectedTicker) || TICKERS[0];

  const handleToggleVoice = () => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      setError("Voice readout is not supported in this browser.");
      return;
    }
    if (isSpeaking) {
      stopSpeech();
      return;
    }
    if (!forecast) return;

    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(buildSpeechScript(meta, forecast, lang));
    utter.lang = lang === "hi" ? "hi-IN" : "en-IN";
    utter.rate = 0.96;
    utter.pitch = 1.0;

    const voices = window.speechSynthesis.getVoices();
    const preferred =
      voices.find((v) => v.lang.toLowerCase() === utter.lang.toLowerCase()) ||
      voices.find((v) => v.lang.toLowerCase().startsWith(lang === "hi" ? "hi" : "en"));
    if (preferred) utter.voice = preferred;

    utter.onend = () => setIsSpeaking(false);
    utter.onerror = () => setIsSpeaking(false);
    setIsSpeaking(true);
    window.speechSynthesis.speak(utter);
  };

  const isOut = forecast?.direction === "Outperform Nifty 50";
  const debate = forecast?.debate || {};
  const stances = debate.stances || {};
  const citStats = debate.citation_stats || {};
  const claims = forecast?.cited_claims || [];
  const { totalProposed, totalPassed, totalDropped } = computeCitationTotals(citStats, claims);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">
            {meta.ticker} — {meta.name}
          </h1>
          <p className="page-subtitle">
            Sector: {meta.sector} | Multi-agent Bull, Bear, Risk debate and bounded Judge synthesis.
          </p>
        </div>
        <div className="page-header-actions" style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <select
            id="company-selector"
            aria-label="Select company"
            className="select"
            style={{ width: 250, maxWidth: "100%" }}
            value={selectedTicker}
            onChange={(e) => onChangeTicker(e.target.value)}
          >
            {TICKERS.map((t) => (
              <option key={t.ticker} value={t.ticker}>
                {t.ticker} — {t.name}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="btn btn-brown"
            onClick={handleRunAgents}
            disabled={runningAgents || loading}
          >
            {runningAgents ? "Running Debate & Judge AI..." : "Run Bull / Bear / Risk & Judge AI"}
          </button>
        </div>
      </div>

      {error && <div id="company-error" className="alert alert-err" role="alert">{error}</div>}

      {loading ? (
        <p aria-live="polite">Loading company research...</p>
      ) : !forecast ? (
        <div className="panel">
          <p>
            No saved forecast for <strong>{selectedTicker}</strong> yet. Click{" "}
            <strong>Run Bull / Bear / Risk &amp; Judge AI</strong> above to generate a live sourced forecast.
          </p>
        </div>
      ) : (
        <>
          <CompanyKpiGrid
            forecast={forecast}
            isOut={isOut}
            totalProposed={totalProposed}
            totalPassed={totalPassed}
            totalDropped={totalDropped}
          />

          <div className="alert" style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
            <span>
              Price as of <strong className="mono">{forecast.data_timestamp || "N/A"}</strong>, source: Yahoo Finance, may be delayed.
              {forecast.latest_close != null && (
                <> Last close: <strong className="mono">{forecast.latest_close} INR</strong>.</>
              )}
            </span>
            <span className="mono" style={{ fontSize: 12, color: "var(--ink-muted)" }}>
              As of {(forecast.as_of || "").slice(0, 19)} UTC
              {forecast.freshness?.used_fallback ? " (SNAPSHOT FALLBACK)" : ""}
            </span>
          </div>

          <SummaryPanel
            forecast={forecast}
            lang={lang}
            isSpeaking={isSpeaking}
            onToggleVoice={handleToggleVoice}
            onSelectLang={(nextLang) => {
              stopSpeech();
              setLang(nextLang);
            }}
          />

          <div className="two-col">
            <div className="panel">
              <div className="panel-header">
                <h2 className="panel-title">Judge Thesis &amp; Invalidation</h2>
              </div>
              <p style={{ marginTop: 0 }}>{forecast.thesis}</p>
              <div className="two-col" style={{ gap: 12 }}>
                <div>
                  <h3 className="kpi-label" style={{ margin: 0 }}>Key Risks</h3>
                  <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
                    {(forecast.risks || []).map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <h3 className="kpi-label" style={{ margin: 0 }}>What Would Change View</h3>
                  <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
                    {(forecast.what_would_change_view || []).map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>

            <PriceChartPanel selectedTicker={selectedTicker} prices={prices} />
          </div>

          <DebateSection stances={stances} citStats={citStats} claims={claims} />
        </>
      )}

      <LiveFeedForm
        feedTitle={feedTitle}
        feedSource={feedSource}
        feedTicker={feedTicker}
        feedText={feedText}
        feedPromptTicker={feedPromptTicker}
        submittingFeed={submittingFeed}
        error={error}
        rerunTrace={rerunTrace}
        onChangeTitle={setFeedTitle}
        onChangeSource={setFeedSource}
        onChangeTicker={setFeedTicker}
        onChangeText={setFeedText}
        onSubmit={handleFeedSubmit}
      />
    </div>
  );
}
