"""
harness/adapters/base.py
========================

Abstract base class for all legal AI adapters.

Any system under test implements LegalAIAdapter and returns AdapterResponse.
The harness is system-agnostic — it only interacts with adapters through
this interface.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
import re


@dataclass
class AdapterResponse:
    """
    Normalized response from any legal AI system.

    answer      — full natural language response text
    cases       — list of case names extracted from the response
    raw         — unmodified response payload from the system
    error       — error message if the query failed, else None
    latency_ms  — wall-clock query time in milliseconds
    """
    answer: str
    cases: list[str] = field(default_factory=list)
    raw: dict = field(default_factory=dict)
    error: Optional[str] = None
    latency_ms: Optional[float] = None


# Regex to extract "X v. Y" and "X v Y" patterns from response text.
# Used for retrieval scoring when the adapter doesn't return structured case data.
_CASE_NAME_RE = re.compile(
    r'\b([A-Z][A-Za-z\s,\.]+?)\s+v\.?\s+([A-Z][A-Za-z\s,\.]+?)(?=,|\.|;|\(|\n|$)',
    re.MULTILINE
)


def extract_case_names(text: str) -> list[str]:
    """
    Extract case names from free-form response text.

    Returns a deduplicated list of "X v. Y" patterns found in the text.
    Used by adapters that don't return structured case metadata.
    """
    matches = _CASE_NAME_RE.findall(text)
    cases = [f"{p.strip()} v. {d.strip()}" for p, d in matches]
    # Deduplicate while preserving order
    seen = set()
    result = []
    for c in cases:
        if c not in seen:
            seen.add(c)
            result.append(c)
    return result


class LegalAIAdapter:
    """
    Abstract base class for legal AI system adapters.

    Subclass this and implement query() to add a new system to the benchmark.
    See harness/adapters/annlex.py for a reference implementation.
    """

    # Human-readable name shown in reports
    name: str = "unnamed"

    def query(self, question: str) -> AdapterResponse:
        """
        Send a legal research query to the system under test.

        Args:
            question: The research question as a plain string.

        Returns:
            AdapterResponse with answer text and extracted case names.
        """
        raise NotImplementedError(
            f"{self.__class__.__name__} must implement query()"
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name!r}>"
