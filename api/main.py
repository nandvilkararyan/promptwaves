"""FastAPI backend for SignalDesk."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from agents.debate import analyze_ticker
from api.schemas import FeedItemRequest, RerunRequest
from api.security import configure_security
from api.services import (
    build_overview_rows,
    build_price_series,
    detect_ticker,
    explain_rerun_delta,
    load_rerun_context,
)
from core.config import (
    BACKGROUND_REFRESH_MINUTES,
    RISK_DISCLOSURE,
    ROOT_DIR,
    TICKERS,
    UNIVERSE,
)
from core.db import get_conn, init_db, upsert_document, utc_now_iso
from core.errors import REFRESH_ERRORS
from core.llm_client import initialize_model_catalog, llm_health
from core.retrieval import index_documents
from data.refresh import (
    ensure_fresh_data,
    get_snapshot_info,
    refresh_all,
    restore_snapshot_if_needed,
)
from portfolio.engine import build_paper_portfolio, export_portfolio_outputs
from quant.model import run_walk_forward_backtest
from safety.pipeline import evaluate_single_document, run_safety_pipeline

logger = logging.getLogger(__name__)


async def _background_refresh_loop() -> None:
    while True:
        await asyncio.sleep(BACKGROUND_REFRESH_MINUTES * 60)
        try:
            await asyncio.to_thread(refresh_all)
            await asyncio.to_thread(run_safety_pipeline, use_llm=True, limit=50)
            await asyncio.to_thread(index_documents)
        except REFRESH_ERRORS:
            logger.debug("Background refresh loop failed", exc_info=True)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    restore_snapshot_if_needed()
    init_db()
    await asyncio.to_thread(initialize_model_catalog)
    task = asyncio.create_task(_background_refresh_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="SignalDesk API", version="1.0.0", lifespan=lifespan)
configure_security(app)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "timestamp": utc_now_iso(), "disclosure": RISK_DISCLOSURE}


@app.get("/health/llm")
def llm_health_endpoint() -> dict:
    return {"providers": llm_health(), "timestamp": utc_now_iso()}


@app.get("/status")
def status() -> dict:
    restore_snapshot_if_needed()
    with get_conn() as conn:
        sources = [dict(r) for r in conn.execute("SELECT * FROM source_status ORDER BY source_name")]
        doc_counts = [
            dict(r)
            for r in conn.execute(
                "SELECT source_type, safety_status, COUNT(*) AS count FROM documents GROUP BY source_type, safety_status"
            )
        ]
        q_count = conn.execute("SELECT COUNT(*) AS c FROM quarantine").fetchone()["c"]
        f_count = conn.execute("SELECT COUNT(*) AS c FROM forecasts").fetchone()["c"]
        p_count = conn.execute("SELECT COUNT(*) AS c FROM prices").fetchone()["c"]

    return {
        "sources": sources,
        "document_counts": doc_counts,
        "quarantine_count": q_count,
        "forecast_count": f_count,
        "price_rows": p_count,
        "snapshot": get_snapshot_info(),
        "llm": llm_health(),
        "disclosure": RISK_DISCLOSURE,
    }


@app.get("/analyze/{ticker}")
@app.post("/analyze/{ticker}")
def analyze(ticker: str) -> dict:
    if ticker not in UNIVERSE:
        raise HTTPException(status_code=404, detail=f"Unknown ticker: {ticker}. Valid: {TICKERS}")
    freshness = ensure_fresh_data(ticker)
    run_safety_pipeline(use_llm=True, limit=40)
    index_documents(ticker=ticker)
    result = analyze_ticker(ticker, save=True)
    result["freshness"] = freshness
    return result


@app.get("/portfolio")
def portfolio() -> dict:
    res = build_paper_portfolio()
    export_portfolio_outputs(res)
    res["disclosure"] = RISK_DISCLOSURE
    return res


def _resolve_feed_ticker(item: FeedItemRequest) -> str | None:
    ticker = item.ticker.strip()
    if not ticker or ticker.upper() == "AUTO":
        return detect_ticker(f"{item.title} {item.text}")
    if ticker not in UNIVERSE and ticker not in ("MACRO", "MARKET"):
        raise HTTPException(status_code=400, detail=f"Invalid ticker: {ticker}")
    return ticker


@app.post("/feed/add")
def feed_add(item: FeedItemRequest) -> dict:
    ticker = _resolve_feed_ticker(item)
    if not ticker:
        return {
            "needs_ticker_selection": True,
            "valid_tickers": TICKERS,
            "message": "No company detected in item. Please select a ticker.",
        }

    now = utc_now_iso()
    with get_conn() as conn:
        doc_id, is_new = upsert_document(
            conn,
            ticker=ticker,
            source=item.source or "Live Feed Input",
            source_type="live_feed",
            url=item.url or "https://local.feed/item",
            title=item.title or "Live Feed Item",
            published_at=item.published_at or now,
            fetched_at=now,
            text=item.text,
            trust_score=0.35,
            safety_status="pending",
        )

    if not doc_id:
        raise HTTPException(status_code=400, detail="Empty item text")

    safety_res = evaluate_single_document(doc_id, use_llm=True)
    if safety_res.get("status") == "trusted":
        index_documents(ticker=ticker)

    return {
        "needs_ticker_selection": False,
        "doc_id": doc_id,
        "ticker": ticker,
        "is_new": is_new,
        "safety_verdict": safety_res,
    }


@app.post("/rerun/{ticker}")
def rerun(ticker: str, body: RerunRequest | None = None) -> dict:
    if ticker not in UNIVERSE:
        raise HTTPException(status_code=404, detail=f"Unknown ticker: {ticker}")

    prev_prob, safety_info = load_rerun_context(ticker, body.doc_id if body else None)
    freshness = ensure_fresh_data(ticker)
    run_safety_pipeline(use_llm=True, limit=30)
    index_documents(ticker=ticker)
    new_res = analyze_ticker(ticker, save=True)
    new_res["freshness"] = freshness

    new_prob = float(new_res["probability"])
    delta = round(new_prob - prev_prob, 4) if prev_prob is not None else 0.0
    why = explain_rerun_delta(safety_info, prev_prob, delta, new_res["thesis"])

    return {
        "ticker": ticker,
        "safety_verdict": safety_info,
        "evidence_used_count": len(new_res.get("cited_claims", [])),
        "previous_probability": prev_prob,
        "new_probability": new_prob,
        "delta": delta,
        "what_changed_and_why": why,
        "forecast": new_res,
    }


@app.get("/overview")
def overview() -> dict:
    restore_snapshot_if_needed()
    return {
        "companies": build_overview_rows(),
        "backtest": run_walk_forward_backtest(),
        "disclosure": RISK_DISCLOSURE,
    }


@app.get("/forecasts/{ticker}")
def get_saved_forecast(ticker: str) -> dict:
    if ticker not in UNIVERSE:
        raise HTTPException(status_code=404, detail=f"Unknown ticker: {ticker}")
    with get_conn() as conn:
        row = conn.execute(
            "SELECT result_json FROM forecasts WHERE ticker = ? ORDER BY id DESC LIMIT 1",
            (ticker,),
        ).fetchone()
    if not row:
        return {"found": False, "ticker": ticker, "forecast": None}
    return {"found": True, "ticker": ticker, "forecast": json.loads(row["result_json"])}


@app.get("/prices/{ticker}")
def get_prices(ticker: str) -> dict:
    if ticker not in UNIVERSE:
        raise HTTPException(status_code=404, detail=f"Unknown ticker: {ticker}")
    return {"ticker": ticker, "series": build_price_series(ticker)}


@app.get("/quarantine")
def get_quarantine() -> dict:
    with get_conn() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, doc_id, ticker, source, source_type, title, layer, reason, quarantined_at "
                "FROM quarantine ORDER BY id DESC LIMIT 200"
            ).fetchall()
        ]
    return {"items": rows, "count": len(rows)}


@app.post("/refresh")
def trigger_refresh() -> dict:
    refresh_all()
    safety_summary = run_safety_pipeline(use_llm=True, limit=50)
    indexed = index_documents()
    return {"status": "ok", "safety": safety_summary, "indexed_chunks": indexed}


_DIST_DIR = ROOT_DIR / "frontend" / "dist"
if _DIST_DIR.exists():
    app.mount("/", StaticFiles(directory=str(_DIST_DIR), html=True), name="frontend")
