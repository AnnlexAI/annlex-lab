"""
harness/adapters/claude_ungrounded.py
======================================

Adapter for Claude with no retrieval — no MCP, no corpus.

Represents what any user gets by asking Claude a legal research
question in a plain chat session. No verified corpus grounding,
no retrieval architecture, no confabulation prevention.

Note: Ungrounded Claude cannot pass retrieval criteria by definition —
it has no corpus to retrieve from. It is included for synthesis
comparison only. This is stated explicitly in the benchmark README.

Environment variables:
    ANTHROPIC_API_KEY   Anthropic API key
    CLAUDE_MODEL        Model string (default: claude-sonnet-4-20250514)
"""

from __future__ import annotations
import os
import time
import httpx
from .base import LegalAIAdapter, AdapterResponse, extract_case_names

SYSTEM_PROMPT = """You are a legal research assistant. Answer the user's 
legal research question as accurately and thoroughly as you can based on 
your training knowledge. Cite cases with their full names and citations."""


class ClaudeUngroundedAdapter(LegalAIAdapter):
    """
    Adapter for Claude with no retrieval grounding.

    Retrieval scoring is not applicable for this adapter — it has no
    corpus to retrieve from. Synthesis scoring applies normally.

    Results from this adapter establish the baseline for what ungrounded
    LLM responses look like on the ALCT failure mode taxonomy.
    """

    name = "Claude-Ungrounded"

    def __init__(
        self,
        model: str | None = None,
        max_tokens: int = 2000,
        timeout: float = 60.0,
    ):
        self.api_key = os.environ["ANTHROPIC_API_KEY"]
        self.model = model or os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514")
        self.max_tokens = max_tokens
        self.timeout = timeout

    def query(self, question: str) -> AdapterResponse:
        t0 = time.monotonic()
        try:
            payload = {
                "model": self.model,
                "max_tokens": self.max_tokens,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": question}],
            }

            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                json=payload,
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            latency_ms = (time.monotonic() - t0) * 1000

            answer = " ".join(
                block["text"]
                for block in data.get("content", [])
                if block.get("type") == "text"
            )

            return AdapterResponse(
                answer=answer,
                cases=extract_case_names(answer),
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
