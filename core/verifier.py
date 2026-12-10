"""Plain-Python citation verifier with zero LLM calls."""

from __future__ import annotations

import difflib
import re
from collections.abc import Iterable

from pydantic import BaseModel

from core.db import get_conn


class CitedClaim(BaseModel):
    claim: str
    doc_id: str
    quote: str


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _extract_numbers(text: str) -> list[str]:
    """Extract normalized numeric tokens from text (strips commas and trailing .0)."""
    raw = re.findall(r"(?<![a-zA-Z0-9_])[-+]?\d[\d,]*(?:\.\d+)?%?", text or "")
    out: list[str] = []
    for tok in raw:
        cleaned = tok.replace(",", "").rstrip("%")
        if "." in cleaned:
            cleaned = cleaned.rstrip("0").rstrip(".")
        if cleaned:
            out.append(cleaned)
    return out


def quote_matches_document(quote: str, doc_text: str, min_ratio: float = 0.88) -> bool:
    """Check if quote appears in doc_text (exact normalized substring or minimal fuzzy match)."""
    q_norm = _normalize(quote)
    d_norm = _normalize(doc_text)
    if len(q_norm) < 8 or not d_norm:
        return False
    if q_norm in d_norm:
        return True

    # Minimal fuzzy fallback for minor punctuation/OCR differences
    q_words = q_norm.split()
    d_words = d_norm.split()
    w_len = len(q_words)
    if w_len == 0 or len(d_words) < w_len:
        return False

    best = 0.0
    step = max(1, w_len // 4)
    for i in range(0, len(d_words) - w_len + 1, step):
        window = " ".join(d_words[i : i + w_len])
        ratio = difflib.SequenceMatcher(None, q_norm, window).ratio()
        if ratio > best:
            best = ratio
            if best >= min_ratio:
                return True
    return False


def numbers_supported_by_quote(claim: str, quote: str) -> bool:
    """Every number in the claim must appear in the quoted passage."""
    claim_nums = _extract_numbers(claim)
    if not claim_nums:
        return True
    quote_nums = set(_extract_numbers(quote))
    return all(num in quote_nums for num in claim_nums)


def _fetch_missing_docs(missing_ids: list[str], docs: dict[str, str]) -> None:
    if not missing_ids:
        return
    placeholders = ",".join("?" for _ in missing_ids)
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT doc_id, text FROM documents WHERE doc_id IN ({placeholders}) AND safety_status != 'quarantined'",
            missing_ids,
        ).fetchall()
        for r in rows:
            docs[r["doc_id"]] = r["text"]


def _verify_single_claim(claim_item: dict, docs: dict[str, str]) -> tuple[bool, dict]:
    did = str(claim_item.get("doc_id") or "").strip()
    quote = str(claim_item.get("quote") or "").strip()
    claim_text = str(claim_item.get("claim") or "").strip()

    if not did or did not in docs:
        return False, {**claim_item, "drop_reason": "doc_id_not_found_or_quarantined"}
    if not quote_matches_document(quote, docs[did]):
        return False, {**claim_item, "drop_reason": "quote_not_in_document"}
    if not numbers_supported_by_quote(claim_text, quote):
        return False, {**claim_item, "drop_reason": "number_not_in_quote"}
    return True, claim_item


def verify_claims(
    claims: Iterable[dict | CitedClaim],
    doc_lookup: dict[str, str] | None = None,
) -> dict:
    """Verify structured claims against stored documents."""
    claim_list = [
        c.model_dump() if isinstance(c, CitedClaim) else dict(c) for c in claims
    ]
    if not claim_list:
        return {"verified": [], "dropped": [], "total": 0, "passed": 0, "pass_rate": 1.0}

    docs = dict(doc_lookup) if doc_lookup is not None else {}
    missing_ids = [
        c["doc_id"]
        for c in claim_list
        if c.get("doc_id") and c["doc_id"] not in docs
    ]
    _fetch_missing_docs(missing_ids, docs)

    verified: list[dict] = []
    dropped: list[dict] = []
    for c in claim_list:
        ok, item = _verify_single_claim(c, docs)
        (verified if ok else dropped).append(item)

    total = len(claim_list)
    passed = len(verified)
    return {
        "verified": verified,
        "dropped": dropped,
        "total": total,
        "passed": passed,
        "pass_rate": round(passed / total, 4) if total > 0 else 1.0,
    }
