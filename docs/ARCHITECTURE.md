# SignalDesk Architecture

> Educational research only. Not investment advice. Paper trading only. No guaranteed or promised returns.

## 1. Design Principles

1. **Deterministic numbers, bounded LLM synthesis**: Quantitative probabilities (`quant/model.py`), citation checks (`core/verifier.py`), and portfolio limits (`portfolio/engine.py`) run in plain Python. The Judge LLM may adjust the quantitative base probability by at most `+/- 0.10`.
2. **Quarantine before retrieval**: Every external document passes the 5-layer safety pipeline (`safety/pipeline.py`) before indexing in ChromaDB (`core/retrieval.py`). Both ChromaDB metadata filters and SQLite verification ensure quarantined items never enter agent prompts.
3. **Zero synthetic data**: All prices, filings, news, and macro releases come from real public sources (`yfinance`, NSE/BSE/IR, financial RSS, RBI/SEBI), with an offline SQLite snapshot fallback (`data/snapshot/research.db`).

## 2. Module Map

| Package | Responsibility | Key Files |
| --- | --- | --- |
| `core/` | Configuration, SQLite storage, error groups, LLM client & cache, ChromaDB retrieval, citation verifier | `config.py`, `db.py`, `errors.py`, `llm_client.py`, `retrieval.py`, `verifier.py` |
| `data/` | Polite HTTP/PDF extraction and source fetchers with freshness checks | `http_client.py`, `fetch_prices.py`, `fetch_filings.py`, `fetch_news.py`, `fetch_macro.py`, `fetch_social.py`, `refresh.py`, `build.py` |
| `safety/` | Prompt-injection scanner, manipulation rules, and shock corroboration gate | `injection.py`, `rules.py`, `pipeline.py` |
| `quant/` | Walk-forward logistic regression + shrinkage calibration + purged stacking experiment | `model.py`, `training_data.py`, `stack_model.py` |
| `agents/` | Parallel Bull/Bear/Risk debate agents + bounded Judge + EN/HI summaries | `debate.py` |
| `portfolio/` | Risk-capped paper portfolio (`<=20%` stock, `<=40%` sector, `>=10%` cash, `12%` DD rule) & stress tests | `engine.py` |
| `api/` | FastAPI application, security middleware, validated Pydantic schemas, and service helpers | `main.py`, `schemas.py`, `security.py`, `services.py` |
| `frontend/` | Accessible React + Vite + Recharts UI with modular page components | `src/App.jsx`, `src/components/`, `src/utils/` |

## 3. Data & Analysis Flow

```text
Public Sources (yfinance, NSE/BSE/IR, News RSS, RBI/SEBI) + Live Judge Feed
  │
  ▼
SQLite (documents, prices, source_status)
  │
  ▼
5-Layer Safety Pipeline (safety/pipeline.py)
  ├─ Quarantined ──► SQLite quarantine table (shown in UI, excluded from RAG)
  └─ Trusted ──────► BGE-small local embeddings + ChromaDB (published_ts <= as_of)
                       │
                       ▼
Parallel Debate (Bull / Bear / Risk) ──► Plain-Python Citation Verifier
                                           │
Walk-Forward Quant Model (quant/model.py) ─┴─► Judge Agent (+/-10pp bounded adj)
                                                 │
                                                 ▼
                               Paper Portfolio + Stress Tests + React Terminal
```
