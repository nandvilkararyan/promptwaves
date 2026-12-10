"""Centralized named exception tuples for graceful degradation across layers."""

from __future__ import annotations

import json
import sqlite3

import pypdf
import requests
from pydantic import ValidationError

PARSE_ERRORS: tuple[type[Exception], ...] = (ValueError, TypeError, KeyError, json.JSONDecodeError)
HTTP_ERRORS: tuple[type[Exception], ...] = (requests.RequestException, OSError, TimeoutError)
PDF_ERRORS: tuple[type[Exception], ...] = (OSError, ValueError, RuntimeError, pypdf.errors.PyPdfError)
STORAGE_ERRORS: tuple[type[Exception], ...] = (sqlite3.Error, OSError, ValueError)
SNAPSHOT_ERRORS: tuple[type[Exception], ...] = (*PARSE_ERRORS, OSError)
DATA_FETCH_ERRORS: tuple[type[Exception], ...] = (*HTTP_ERRORS, *PARSE_ERRORS, RuntimeError)
REFRESH_ERRORS: tuple[type[Exception], ...] = (*DATA_FETCH_ERRORS, *STORAGE_ERRORS)
LLM_ERRORS: tuple[type[Exception], ...] = (
    *HTTP_ERRORS,
    *PARSE_ERRORS,
    ValidationError,
    RuntimeError,
)
