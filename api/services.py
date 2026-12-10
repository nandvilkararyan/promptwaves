"""Helper functions backing SignalDesk API routes."""

from __future__ import annotations

import json

from core.config import BENCHMARK_TICKER, TICKERS, UNIVERSE
from core.db import get_conn
from quant.model import load_price_panel


def detect_ticker(text: str) -> str | None:
    """Infer a covered NSE ticker from company name or alias mentions."""
    low = (text or "").lower()
    for ticker, meta in UNIVERSE.items():
        if any(alias.lower() in low for alias in meta["aliases"]):
            return ticker
    return None


def load_rerun_context(ticker: str, doc_id: str | None) -> tuple[float | None, dict | None]:
    """Fetch previous forecast probability and optional submitted document safety info."""
    with get_conn() as conn:
        prev_row = conn.execute(
            "SELECT probability FROM forecasts WHERE ticker = ? ORDER BY id DESC LIMIT 1",
            (ticker,),
        ).fetchone()
        safety_info = None
        if doc_id:
            s_row = conn.execute(
                "SELECT doc_id, safety_status, safety_reason, title, source FROM documents WHERE doc_id = ?",
                (doc_id,),
            ).fetchone()
            if s_row:
                safety_info = dict(s_row)
    prev_prob = float(prev_row["probability"]) if prev_row else None
    return prev_prob, safety_info


def explain_rerun_delta(
    safety_info: dict | None,
    prev_prob: float | None,
    delta: float,
    thesis: str,
) -> str:
    """Build a human-readable explanation for why a rerun changed (or held) the forecast."""
    if safety_info and safety_info["safety_status"] == "quarantined":
        return (
            f"Submitted item was QUARANTINED ({safety_info['safety_reason']}), "
            "so it was excluded from retrieval and debate."
        )
    if prev_prob is None:
        return "Initial forecast generated from verified sources."
    if abs(delta) < 0.001:
        return "Forecast unchanged; new verified evidence did not alter the judge's bounded adjustment."
    return f"Probability moved by {delta*100:+.1f} percentage points based on verified evidence: {thesis}"


def build_overview_rows() -> list[dict]:
    """Assemble latest prices, verified document counts, and forecasts for all universe tickers."""
    with get_conn() as conn:
        price_rows = {
            r["ticker"]: dict(r)
            for r in conn.execute(
                """
                SELECT p.ticker, p.date, p.close, p.fetched_at
                FROM prices p
                INNER JOIN (
                    SELECT ticker, MAX(date) AS max_d FROM prices GROUP BY ticker
                ) m ON p.ticker = m.ticker AND p.date = m.max_d
                """
            ).fetchall()
        }
        doc_counts = {
            r["ticker"]: r["c"]
            for r in conn.execute(
                "SELECT ticker, COUNT(*) AS c FROM documents WHERE safety_status != 'quarantined' GROUP BY ticker"
            ).fetchall()
        }
        forecasts: dict[str, dict] = {}
        for ticker in TICKERS:
            row = conn.execute(
                "SELECT result_json FROM forecasts WHERE ticker = ? ORDER BY id DESC LIMIT 1",
                (ticker,),
            ).fetchone()
            if row:
                forecasts[ticker] = json.loads(row["result_json"])

    rows = []
    for ticker in TICKERS:
        meta = UNIVERSE[ticker]
        fc = forecasts.get(ticker)
        pr = price_rows.get(ticker, {})
        rows.append(
            {
                "ticker": ticker,
                "name": meta["name"],
                "sector": meta["sector"],
                "close": round(pr["close"], 2) if pr.get("close") else None,
                "price_date": pr.get("date"),
                "price_fetched_at": pr.get("fetched_at"),
                "direction": fc["direction"] if fc else None,
                "probability": fc["probability"] if fc else None,
                "base_probability": fc["base_probability"] if fc else None,
                "adjustment": fc["adjustment"] if fc else None,
                "citation_pass_rate": fc["debate"]["overall_citation_pass_rate"] if fc else None,
                "as_of": fc["as_of"] if fc else None,
                "verified_docs": doc_counts.get(ticker, 0),
            }
        )
    return rows


def build_price_series(ticker: str) -> list[dict]:
    """Return rebased stock vs Nifty 50 historical price series."""
    panel = load_price_panel([ticker])
    if panel.empty:
        return []
    piv = panel.pivot_table(index="date", columns="ticker", values="close").dropna()
    if ticker not in piv.columns or BENCHMARK_TICKER not in piv.columns or piv.empty:
        return []
    s0 = float(piv[ticker].iloc[0])
    b0 = float(piv[BENCHMARK_TICKER].iloc[0])
    return [
        {
            "date": dt.strftime("%Y-%m-%d"),
            "stock_close": round(float(row[ticker]), 2),
            "nifty_close": round(float(row[BENCHMARK_TICKER]), 2),
            "stock_rebased": round((float(row[ticker]) / s0) * 100.0, 2),
            "nifty_rebased": round((float(row[BENCHMARK_TICKER]) / b0) * 100.0, 2),
        }
        for dt, row in piv.iterrows()
    ]
