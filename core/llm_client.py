"""Provider-aware LLM calls with live model validation, retries, and fallback."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import threading
import time
from typing import Any, Literal, TypeVar, overload

import requests
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from groq import Groq, GroqError
from pydantic import BaseModel, ValidationError

from core.config import (
    GEMINI_API_KEY,
    GROQ_API_KEY,
    MODEL_CONFIG,
)
from core.db import get_conn, utc_now_iso
from core.errors import LLM_ERRORS

T = TypeVar("T", bound=BaseModel)
logger = logging.getLogger(__name__)

_LAST_CALL_TS: dict[str, float] = {}
_THROTTLE_LOCK = threading.Lock()
_MIN_INTERVAL_SEC = {"groq": 0.6, "gemini": 1.6}
_MODELS = {provider: {tier: config[tier] for tier in ("small", "large")} for provider, config in MODEL_CONFIG.items()}
_MODEL_CHAINS: dict[str, dict[str, list[str]]] = {
    provider: {tier: [config[tier]] for tier in ("small", "large")}
    for provider, config in MODEL_CONFIG.items()
}
_MODEL_COOLDOWN_UNTIL: dict[str, float] = {}
_MODEL_CATALOG_READY = False
_MODEL_CATALOG_LOCK = threading.Lock()
_MAX_ATTEMPTS = 2
_RETRYABLE_STATUS_CODES = {404, 429, 503}
_PROVIDER_CALL_ERRORS = (*LLM_ERRORS, GroqError, genai_errors.APIError)


class EmptyLLMOutputError(RuntimeError):
    """Raised when a provider returns no usable text."""


def is_configured_key(key: str) -> bool:
    """Return True only if an API key is non-empty and not a template placeholder."""
    val = (key or "").strip()
    if not val:
        return False
    low = val.lower()
    return not (low.startswith("your_") or "your-" in low or low.endswith("_here"))


def _throttle(key: str, est_tokens: int) -> None:
    provider = key.split(":", 1)[0]
    extra = min(2.0, est_tokens / 12000.0)
    interval = _MIN_INTERVAL_SEC.get(provider, 0.5) + extra
    with _THROTTLE_LOCK:
        now = time.time()
        last = _LAST_CALL_TS.get(key, 0.0)
        scheduled = max(now, last + interval)
        _LAST_CALL_TS[key] = scheduled
        wait = scheduled - now
    if wait > 0:
        time.sleep(wait)


def _cache_key(model_tag: str, system: str, prompt: str) -> str:
    raw = f"{model_tag}||{system}||{prompt}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _extract_json_str(raw: str) -> str:
    text = raw.strip()
    if not text:
        raise EmptyLLMOutputError("Provider returned empty output")
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _log_call(
    provider: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    cached: bool,
    status: str,
    error_message: str = "",
) -> None:
    try:
        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO llm_logs (
                    provider, model, prompt_tokens, completion_tokens,
                    cached, status, error_message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (provider, model, prompt_tokens, completion_tokens, int(cached), status, error_message[:400], utc_now_iso()),
            )
    except sqlite3.Error:
        logger.debug("Unable to persist LLM call log", exc_info=True)


def _fetch_groq_models() -> list[str]:
    if not GROQ_API_KEY:
        return []
    response = requests.get(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
        timeout=8,
    )
    response.raise_for_status()
    return sorted(
        item["id"]
        for item in response.json().get("data", [])
        if item.get("active", True)
        and item.get("id")
        and "text" in item.get("input_modalities", ["text"])
        and "text" in item.get("output_modalities", ["text"])
    )


def _fetch_gemini_models() -> list[str]:
    if not GEMINI_API_KEY:
        return []
    page_token = ""
    models: list[str] = []
    while True:
        params: dict[str, Any] = {"pageSize": 100}
        if page_token:
            params["pageToken"] = page_token
        response = requests.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params=params,
            headers={"x-goog-api-key": GEMINI_API_KEY},
            timeout=8,
        )
        response.raise_for_status()
        payload = response.json()
        models.extend(
            item["name"].removeprefix("models/")
            for item in payload.get("models", [])
            if "generateContent" in item.get("supportedGenerationMethods", []) and item.get("name")
        )
        page_token = payload.get("nextPageToken", "")
        if not page_token:
            return sorted(set(models))


def _provider_models(provider: str) -> list[str]:
    return _fetch_groq_models() if provider == "groq" else _fetch_gemini_models()


def _resolve_provider_models(provider: str, available: list[str]) -> None:
    for tier in ("small", "large"):
        configured = MODEL_CONFIG[provider][tier]
        replacements = MODEL_CONFIG[provider].get(f"{tier}_replacements", [])
        candidates = [c for c in [configured, *replacements] if c in available]
        deduped = list(dict.fromkeys(candidates)) or [available[0]]
        _MODELS[provider][tier] = deduped[0]
        _MODEL_CHAINS[provider][tier] = deduped
        if deduped[0] != configured:
            logger.warning("Configured %s %s model %s is unavailable; using %s", provider, tier, configured, deduped[0])


def initialize_model_catalog(*, force: bool = False) -> dict[str, dict[str, str]]:
    """Validate configured model IDs against both API-key-specific live catalogs."""
    global _MODEL_CATALOG_READY
    with _MODEL_CATALOG_LOCK:
        if _MODEL_CATALOG_READY and not force:
            return {provider: models.copy() for provider, models in _MODELS.items()}
        for provider in ("groq", "gemini"):
            key = GROQ_API_KEY if provider == "groq" else GEMINI_API_KEY
            if not is_configured_key(key):
                continue
            try:
                available = _provider_models(provider)
                logger.info("%s models available to configured key (%d): %s", provider, len(available), ", ".join(available))
                if not available:
                    continue
                _resolve_provider_models(provider, available)
            except (requests.RequestException, ValueError, KeyError, RuntimeError) as exc:
                logger.warning("Could not validate %s model catalog; retaining configured models: %s", provider, exc)
        _MODEL_CATALOG_READY = True
        return {provider: models.copy() for provider, models in _MODELS.items()}


def _call_groq(model: str, system: str, prompt: str, json_mode: bool) -> tuple[str, int, int]:
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is not configured")
    client = Groq(api_key=GROQ_API_KEY)
    messages = ([{"role": "system", "content": system}] if system else [])
    messages.append({"role": "user", "content": prompt})
    kwargs: dict[str, Any] = {"model": model, "messages": messages, "temperature": 0.0, "max_tokens": 4096}
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    try:
        resp = client.chat.completions.create(**kwargs)
    except GroqError as exc:
        if json_mode and "json_validate_failed" in str(exc):
            kwargs.pop("response_format", None)
            resp = client.chat.completions.create(**kwargs)
        else:
            raise
    text = resp.choices[0].message.content or ""
    usage = getattr(resp, "usage", None)
    return text, int(getattr(usage, "prompt_tokens", 0) or 0), int(getattr(usage, "completion_tokens", 0) or 0)


def _call_gemini(model: str, system: str, prompt: str, json_mode: bool) -> tuple[str, int, int]:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured")
    client = genai.Client(api_key=GEMINI_API_KEY)
    cfg_kwargs: dict[str, Any] = {"temperature": 0.0}
    if system:
        cfg_kwargs["system_instruction"] = system
    if json_mode:
        cfg_kwargs["response_mime_type"] = "application/json"
    resp = client.models.generate_content(
        model=model,
        contents=prompt,
        config=genai_types.GenerateContentConfig(**cfg_kwargs),
    )
    text = getattr(resp, "text", "") or ""
    meta = getattr(resp, "usage_metadata", None)
    return text, int(getattr(meta, "prompt_token_count", 0) or 0), int(getattr(meta, "candidates_token_count", 0) or 0)


def _status_code(exc: Exception) -> int | None:
    resp = getattr(exc, "response", None)
    code = getattr(exc, "status_code", getattr(exc, "code", None))
    if code is None and resp is not None:
        code = getattr(resp, "status_code", None)
    try:
        return int(code) if code is not None else None
    except (TypeError, ValueError):
        return None


def _provider_order(tier: str, preferred_provider: str | None = None) -> list[tuple[str, str]]:
    initialize_model_catalog()
    has_groq = is_configured_key(GROQ_API_KEY)
    has_gemini = is_configured_key(GEMINI_API_KEY)
    primary = preferred_provider or ("groq" if has_groq else "gemini")
    fallback = "gemini" if primary == "groq" else "groq"
    providers = [p for p in (primary, fallback) if (has_groq if p == "groq" else has_gemini)]
    now = time.time()
    chain: list[tuple[str, str]] = []
    for provider in providers:
        default_model = _MODELS[provider][tier]
        candidates = _MODEL_CHAINS.get(provider, {}).get(tier)
        models = candidates if candidates and default_model in candidates else [default_model]
        ready = [m for m in models if _MODEL_COOLDOWN_UNTIL.get(f"{provider}:{m}", 0.0) <= now]
        ordered = ready or models
        chain.extend((provider, m) for m in ordered)
    return chain


def llm_health() -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    try:
        with get_conn() as conn:
            for provider in ("groq", "gemini"):
                success = conn.execute(
                    "SELECT created_at FROM llm_logs WHERE provider=? AND status='ok' ORDER BY id DESC LIMIT 1", (provider,)
                ).fetchone()
                error = conn.execute(
                    "SELECT error_message FROM llm_logs WHERE provider=? AND status!='ok' AND error_message!='' ORDER BY id DESC LIMIT 1", (provider,)
                ).fetchone()
                key = GROQ_API_KEY if provider == "groq" else GEMINI_API_KEY
                result[provider] = {
                    "configured": is_configured_key(key),
                    "models": _MODELS[provider].copy(),
                    "last_success": success["created_at"] if success else None,
                    "last_error": error["error_message"] if error else None,
                }
    except sqlite3.Error:
        for provider in ("groq", "gemini"):
            key = GROQ_API_KEY if provider == "groq" else GEMINI_API_KEY
            result[provider] = {
                "configured": is_configured_key(key),
                "models": _MODELS[provider].copy(),
                "last_success": None,
                "last_error": None,
            }
    return result


def _read_llm_cache(c_key: str, response_model: type[T] | None) -> T | str | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT provider, model, response_text, prompt_tokens, completion_tokens FROM llm_cache WHERE cache_key = ?",
            (c_key,),
        ).fetchone()
    if not row:
        return None
    _log_call(row["provider"], row["model"], row["prompt_tokens"], row["completion_tokens"], True, "ok")
    if response_model is not None:
        return response_model.model_validate_json(_extract_json_str(row["response_text"]))
    return str(row["response_text"])


def _write_llm_cache(c_key: str, provider: str, model: str, final_text: str, p_tok: int, c_tok: int) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO llm_cache (cache_key, provider, model, response_text, prompt_tokens, completion_tokens, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (c_key, provider, model, final_text, p_tok, c_tok, utc_now_iso()),
        )


def _invoke_provider_with_retries(
    provider: str,
    model: str,
    prompt: str,
    *,
    system: str,
    response_model: type[T] | None,
    est_tokens: int,
    max_attempts: int = _MAX_ATTEMPTS,
) -> tuple[T | str | None, int, int, str]:
    """Attempt a single provider/model up to `max_attempts`, returning `(parsed, p_tok, c_tok, last_error)`."""
    json_mode = response_model is not None
    last_error = ""
    throttle_key = f"{provider}:{model}"
    for attempt in range(max_attempts):
        try:
            _throttle(throttle_key, est_tokens)
            raw, p_tok, c_tok = (
                _call_groq(model, system, prompt, json_mode)
                if provider == "groq"
                else _call_gemini(model, system, prompt, json_mode)
            )
            if not raw or not raw.strip():
                raise EmptyLLMOutputError("Provider returned empty output")
            parsed: T | str = response_model.model_validate_json(_extract_json_str(raw)) if response_model else raw
            return parsed, p_tok, c_tok, ""
        except _PROVIDER_CALL_ERRORS as exc:
            last_error = f"{provider}/{model}: {exc}"
            code = _status_code(exc)
            is_validation = isinstance(exc, (ValidationError, json.JSONDecodeError, EmptyLLMOutputError))
            status = "validation_error" if is_validation else "error"
            _log_call(provider, model, 0, 0, False, status, last_error)
            logger.warning("LLM call failed with %s/%s (attempt %d/%d): %s", provider, model, attempt + 1, max_attempts, exc)
            if code in (404, 429, 503):
                cooldown = 3600.0 if code == 404 else (30.0 if code == 429 else 15.0)
                _MODEL_COOLDOWN_UNTIL[throttle_key] = time.time() + cooldown
            retryable = code is None or code in _RETRYABLE_STATUS_CODES or is_validation
            if attempt + 1 >= max_attempts or not retryable:
                break
            backoff = (1.5 if code in (429, 503) else 0.5) * (2 ** attempt)
            time.sleep(backoff)
    return None, 0, 0, last_error


@overload
def call_llm(
    prompt: str,
    *,
    system: str = "",
    tier: Literal["small", "large"] = "small",
    response_model: type[T],
    use_cache: bool = True,
    preferred_provider: Literal["groq", "gemini"] | None = None,
) -> T: ...


@overload
def call_llm(
    prompt: str,
    *,
    system: str = "",
    tier: Literal["small", "large"] = "small",
    response_model: None = None,
    use_cache: bool = True,
    preferred_provider: Literal["groq", "gemini"] | None = None,
) -> str: ...


def call_llm(
    prompt: str,
    *,
    system: str = "",
    tier: Literal["small", "large"] = "small",
    response_model: type[T] | None = None,
    use_cache: bool = True,
    preferred_provider: Literal["groq", "gemini"] | None = None,
) -> T | str:
    """Call the preferred provider, retry transient/invalid responses, then use its counterpart."""
    chain = _provider_order(tier, preferred_provider)
    if not chain:
        raise RuntimeError("No LLM API keys configured")
    c_key = _cache_key(chain[0][1], system, prompt)
    if use_cache:
        cached = _read_llm_cache(c_key, response_model)
        if cached is not None:
            return cached

    est_tokens = max(100, (len(system) + len(prompt)) // 4)
    last_error = ""
    has_alternates = len({m for _, m in chain}) > 1
    for idx, (provider, model) in enumerate(chain):
        # If multiple candidate models exist for the same provider, fail over faster on rate limits
        same_provider_next = idx + 1 < len(chain) and chain[idx + 1][0] == provider
        attempts = 1 if (has_alternates and same_provider_next) else _MAX_ATTEMPTS
        parsed, p_tok, c_tok, err = _invoke_provider_with_retries(
            provider,
            model,
            prompt,
            system=system,
            response_model=response_model,
            est_tokens=est_tokens,
            max_attempts=attempts,
        )
        if parsed is None:
            last_error = err
            continue
        final_text = parsed.model_dump_json() if isinstance(parsed, BaseModel) else parsed
        if use_cache:
            _write_llm_cache(c_key, provider, model, final_text, p_tok, c_tok)
        _log_call(provider, model, p_tok, c_tok, False, "ok")
        logger.info("LLM call succeeded with %s/%s", provider, model)
        return parsed
    raise RuntimeError(f"All LLM providers failed. Last error: {last_error}")
