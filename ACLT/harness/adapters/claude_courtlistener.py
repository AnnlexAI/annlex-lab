"""
harness/adapters/claude_courtlistener.py
=========================================

Adapter for Claude with the CourtListener MCP connector.

Sends queries to the Anthropic API with the CourtListener MCP server
attached. Claude uses CourtListener tools to retrieve live case data
and synthesizes a response grounded in that retrieval.

This adapter has no Annlex-specific retrieval architecture, prompt
engineering, or confabulation prevention rules. It represents the
baseline capability of Claude + live CourtListener access.

Environment variables:
    ANTHROPIC_API_KEY         Anthropic API key
    COURTLISTENER_API_TOKEN   CourtListener API token (free account sufficient)
    CLAUDE_MODEL              Model string (default: claude-sonnet-4-20250514)
"""

from __future__ import annotations
import os
import time
import httpx
from .base import LegalAIAdapter, AdapterResponse, extract_case_names

COURTLISTENER_MCP_URL = "https://mcp.courtlistener.com"

SYSTEM_PROMPT = """You are a legal research assistant. Answer the user's 
legal research question using the CourtListener tools available to you. 
Retrieve the relevant cases and provide a thorough, accurate response 
grounded in the retrieved case data. Cite cases with their full names 
and citations."""


class ClaudeCourtListenerAdapter(LegalAIAdapter):
    """
    Adapter for Claude claude-sonnet-4-20250514 with CourtListener MCP.

    Represents baseline Claude capability with live CourtListener data
    access but without Annlex's retrieval architecture, DiskANN index,
    or confabulation prevention prompt engineering.
    """

    name = "Claude+CourtListener"

    def __init__(
        self,
        model: str | None = None,
        max_tokens: int = 2000,
        timeout: float = 120.0,
    ):
        self.api_key = os.environ["ANTHROPIC_API_KEY"]
        self.cl_token = os.environ.get("COURTLISTENER_API_TOKEN", "")
        self.model = model or os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514")
        self.max_tokens = max_tokens
        self.timeout = timeout

    def query(self, question: str) -> AdapterResponse:
        t0 = time.monotonic()
        try:
            # Build MCP server config — CourtListener token passed as header
            mcp_servers = [
                {
                    "type": "url",
                    "url": COURTLISTENER_MCP_URL,
                    "name": "courtlistener",
                    **(
                        {"authorization_token": self.cl_token}
                        if self.cl_token
                        else {}
                    ),
                }
            ]

            payload = {
                "model": self.model,
                "max_tokens": self.max_tokens,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": question}],
                "mcp_servers": mcp_servers,
            }

            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                json=payload,
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "anthropic-beta": "mcp-client-2025-04-04",
                    "Content-Type": "application/json",
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            latency_ms = (time.monotonic() - t0) * 1000

            # Assemble answer from text content blocks only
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
