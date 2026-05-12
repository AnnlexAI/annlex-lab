"""
harness/adapters/annlex.py
==========================

Adapter for Annlex Chat.

Calls the non-streaming POST endpoint at /api/annlex-chat/query.
Case names are extracted from sources_used metadata when available,
with fallback to regex extraction from the answer text.

Environment variables:
    ANNLEX_API_URL   Base URL (e.g. https://annlex.com)
"""

from __future__ import annotations
import os
import time
import httpx
from .base import LegalAIAdapter, AdapterResponse, extract_case_names


class AnnlexAdapter(LegalAIAdapter):
    """
    Adapter for Annlex Chat (annlex.com).

    Uses the /api/annlex-chat/query POST endpoint which returns a
    complete JSON response rather than an SSE stream — easier to
    consume programmatically in the harness.
    """

    name = "Annlex"

    def __init__(self, base_url: str | None = None, timeout: float = 60.0):
        self.base_url = (base_url or os.getenv("ANNLEX_API_URL", "https://annlex.com")).rstrip("/")
        self.timeout = timeout
        self._endpoint = f"{self.base_url}/api/annlex-chat/query"

    def query(self, question: str) -> AdapterResponse:
        t0 = time.monotonic()
        try:
            resp = httpx.post(
                self._endpoint,
                json={"query": question},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            latency_ms = (time.monotonic() - t0) * 1000

            answer = data.get("answer", "")

            # Extract case names from structured sources_used if available
            sources = data.get("sources_used", [])
            cases = []
            for source in sources:
                name = source.get("case_name") or source.get("case_name_short") or ""
                if name:
                    cases.append(name)

            # Fall back to regex if no structured case metadata
            if not cases:
                cases = extract_case_names(answer)

            return AdapterResponse(
                answer=answer,
                cases=cases,
                raw=data,
                latency_ms=latency_ms,
            )

        except httpx.HTTPStatusError as e:
            return AdapterResponse(
                answer="",
                error=f"HTTP {e.response.status_code}: {e.response.text[:200]}",
                latency_ms=(time.monotonic() - t0) * 1000,
            )
        except Exception as e:
            return AdapterResponse(
                answer="",
                error=str(e),
                latency_ms=(time.monotonic() - t0) * 1000,
            )
