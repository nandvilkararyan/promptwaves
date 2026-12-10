# Security Policy & Threat Model

SignalDesk ingests untrusted external text (financial news RSS, social feeds, corporate filings, and live judge feed submissions) and passes verified excerpts to LLM agents. The architecture treats all external content as potentially adversarial.

## 1. Threat Mitigations

| Threat | Entry Point | Mitigation | Implementation |
| --- | --- | --- | --- |
| **Prompt Injection & Hidden Payloads** | News, social, live `/feed/add` | Scans for instruction overrides, role hijack, delimiter escapes, invisible/zero-width Unicode characters, hidden HTML/CSS (`display:none`, `visibility:hidden`, `opacity:0`, `font-size:0`, HTML comments), NFKC look-alike normalization, and base64-encoded payloads. Flagged items are quarantined before indexing or debate. | `safety/injection.py`, `safety/pipeline.py` |
| **Manipulation, Hype & Coordination** | News, social, live feed | Rule-based detector catches guaranteed-return claims, urgency/pump language, and near-duplicate coordinated campaigns (3-shingle Jaccard similarity >= 0.72 for low-trust sources). | `safety/rules.py` |
| **Unverified Material Shocks** | News, live feed | Material claims (fraud, raid, SEBI ban, default, rate hike/cut) require either an official source (`trust_score >= 0.90`) or >= 2 independent trusted outlets (`trust_score >= 0.70`) plus price/volume confirmation. | `safety/pipeline.py` (`check_shock_corroboration`) |
| **LLM Hallucinations & Fake Citations** | Debate & Judge outputs | Plain-Python verifier checks `doc_id` exists in non-quarantined SQLite documents, verifies normalized/fuzzy substring quote match, and verifies every numeric token in the claim appears in the quote. Failed claims are dropped. | `core/verifier.py` |
| **Prompt Boundary Confusion** | Agent prompts | Retrieved passages are wrapped in randomized `<untrusted_data_...>` delimiters and system prompts instruct agents to treat them strictly as data. Debate agents have no tool execution capabilities. | `agents/debate.py` |
| **Look-Ahead / Future Leakage** | Retrieval & Quant | ChromaDB queries enforce `published_ts <= as_of`; quant backtest uses strict 20-day purge gap (`quant/model.py`) and embargoed splits (`quant/stack_model.py`). | `core/retrieval.py`, `quant/model.py` |

## 2. API & Infrastructure Controls

- **Input Validation**: Request bodies in `api/schemas.py` enforce `min_length` and `max_length` constraints so oversized payloads return `422` before touching the database or LLMs.
- **CORS Policy**: Configured via `CORS_ORIGINS` allow-list (`core/config.py`, `api/main.py`) with explicit methods (`GET`, `POST`) and headers (`Content-Type`), rather than wildcard `*` with credentials.
- **Security Headers**: Every HTTP response sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, and `X-Disclosure`.
- **Secrets Management**: API keys (`GROQ_API_KEY`, `GEMINI_API_KEY`) are loaded from environment variables or gitignored `.env` at runtime, never baked into Docker images.
- **Container Hardening**: `Dockerfile` runs as an unprivileged non-root user (`appuser`) with a built-in `HEALTHCHECK`.
- **Paper Trading Guardrail**: No brokerage integration, order placement API, or real-money execution exists anywhere in the repository.

## 3. Reporting a Vulnerability

Please report security issues privately to the project maintainers rather than opening a public issue.
