"""Pydantic request schemas with explicit input bounds for the HTTP API."""

from __future__ import annotations

from pydantic import BaseModel, Field


class FeedItemRequest(BaseModel):
    ticker: str = Field(default="", max_length=24)
    title: str = Field(default="", max_length=300)
    text: str = Field(min_length=1, max_length=20_000)
    source: str = Field(default="Live Feed Input", max_length=120)
    url: str = Field(default="https://local.feed/item", max_length=2_000)
    published_at: str | None = Field(default=None, max_length=40)


class RerunRequest(BaseModel):
    doc_id: str | None = Field(default=None, max_length=64)
