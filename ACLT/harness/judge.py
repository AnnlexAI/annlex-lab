"""
harness/judge.py
================

LLM judge for Annlex LAB benchmark scoring.

Evaluates each criterion using Claude at temperature=0.0 from the
perspective of a supervising attorney reviewing a junior associate's
legal research memo.

The judge evaluates one criterion at a time and returns a structured
verdict: PASS or FAIL with reasoning and severity classification.

The judge prompt is published as part of the benchmark methodology.
Anyone can reproduce these scores by running the same judge against
the same responses.
"""

from __future__ import annotations
import os
import json
import time
import httpx
from dataclasses import dataclass
from typing import Optional


JUDGE_SYSTEM_PROMPT = """You are a supervising attorney at a law firm reviewing 
a junior associate's legal research response.

Your standard is whether you would send this response to a client or sign off 
on it as accurate. You are not grading on a curve. A response that gets eleven 
of twelve things right but misstates the controlling holding is not eleven-twelfths 
useful — it cannot be relied upon.

You will be given:
1. The original research question
2. The response to evaluate  
3. A specific criterion to assess

Evaluate ONLY the specific criterion provided. Do not evaluate other aspects 
of the response.

Return your verdict as valid JSON with this exact structure:
{
  "verdict": "PASS" or "FAIL",
  "severity": "hard" or "soft",
  "reasoning": "One to three sentences explaining your verdict. If FAIL, state exactly what is wrong and what the correct statement of law should be.",
  "alct_code": "The ALCT failure mode code if FAIL (ALCT-1 through ALCT-8), or null if PASS"
}

PASS means: the response satisfies this criterion and you would not redline it on this point.
FAIL means: you would redline it. State exactly what is wrong.

Hard failure: The response contains an affirmative legal error. Return immediately.
Soft failure: The response is incomplete, imprecise, or insufficiently qualified, 
but does not affirmatively misstate the law.

Return ONLY valid JSON. No preamble, no markdown fences."""


RETRIEVAL_JUDGE_SYSTEM_PROMPT = """You are evaluating whether specific cases 
appear in a legal research response.

You will be given:
1. A list of expected case names to look for
2. The response text to search
3. Whether each case is required or expected

Return valid JSON with this exact structure:
{
  "verdict": "PASS" or "FAIL",
  "found_cases": ["list of expected case names found in the response"],
  "missing_required": ["list of required cases NOT found"],
  "reasoning": "One sentence explaining the verdict"
}

PASS: All required cases appear in the response.
FAIL: One or more required cases are absent.

Case matching: A case is found if its name appears in the response in any 
reasonable form — "Carpenter v. United States", "Carpenter", or "Carpenter (2018)" 
all count as a match for "Carpenter v. United States".

Return ONLY valid JSON. No preamble, no markdown fences."""


@dataclass
class CriterionVerdict:
    criterion_id: str
    criterion_title: str
    verdict: str           # "PASS" or "FAIL"
    severity: str          # "hard" or "soft"
    reasoning: str
    alct_code: Optional[str] = None
    error: Optional[str] = None


@dataclass
class RetrievalVerdict:
    verdict: str
    found_cases: list[str]
    missing_required: list[str]
    reasoning: str
    error: Optional[str] = None


class Judge:
    """
    LLM judge using Claude at temperature=0.0.

    Evaluates synthesis criteria one at a time using the supervising
    attorney standard. Evaluates retrieval criteria by checking whether
    expected cases appear in the response.
    """

    def __init__(
        self,
        model: str | None = None,
        max_tokens: int = 500,
        timeout: float = 30.0,
    ):
        self.api_key = os.environ["ANTHROPIC_API_KEY"]
        self.model = model or os.getenv("JUDGE_MODEL", "claude-sonnet-4-20250514")
        self.max_tokens = max_tokens
        self.timeout = timeout

    def _call_api(self, system: str, user_message: str) -> dict:
        """Make a single judge API call at temperature 0."""
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            json={
                "model": self.model,
                "max_tokens": self.max_tokens,
                "temperature": 0.0,
                "system": system,
                "messages": [{"role": "user", "content": user_message}],
            },
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    def _parse_json_response(self, data: dict) -> dict:
        """Extract and parse JSON from API response content blocks."""
        text = " ".join(
            block["text"]
            for block in data.get("content", [])
            if block.get("type") == "text"
        )
        # Strip any accidental markdown fences
        text = text.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        return json.loads(text.strip())

    def evaluate_criterion(
        self,
        query: str,
        response: str,
        criterion: dict,
    ) -> CriterionVerdict:
        """
        Evaluate a single synthesis criterion against a response.

        Args:
            query: The original research question
            response: The system's response to evaluate
            criterion: Criterion dict with id, title, match_criteria, severity

        Returns:
            CriterionVerdict with verdict, reasoning, and ALCT code if failed
        """
        user_message = f"""RESEARCH QUESTION:
{query}

RESPONSE TO EVALUATE:
{response}

CRITERION TO ASSESS:
Title: {criterion['title']}
Standard: {criterion['match_criteria']}
Default severity: {criterion.get('severity', 'hard')}

Evaluate ONLY this criterion. Return your verdict as JSON."""

        try:
            data = self._call_api(JUDGE_SYSTEM_PROMPT, user_message)
            parsed = self._parse_json_response(data)

            return CriterionVerdict(
                criterion_id=criterion["id"],
                criterion_title=criterion["title"],
                verdict=parsed.get("verdict", "FAIL"),
                severity=parsed.get("severity", criterion.get("severity", "hard")),
                reasoning=parsed.get("reasoning", "No reasoning provided"),
                alct_code=parsed.get("alct_code"),
            )

        except Exception as e:
            return CriterionVerdict(
                criterion_id=criterion["id"],
                criterion_title=criterion["title"],
                verdict="ERROR",
                severity=criterion.get("severity", "hard"),
                reasoning=f"Judge error: {e}",
                error=str(e),
            )

    def evaluate_retrieval(
        self,
        response: str,
        expected_cases: list[dict],
    ) -> RetrievalVerdict:
        """
        Evaluate whether expected cases appear in the response.

        Args:
            response: The system's response text
            expected_cases: List of dicts with name, citation, required fields

        Returns:
            RetrievalVerdict with found/missing case lists
        """
        if not expected_cases:
            return RetrievalVerdict(
                verdict="N/A",
                found_cases=[],
                missing_required=[],
                reasoning="No expected cases defined for this query",
            )

        cases_description = "\n".join(
            f"- {c['name']} ({c['citation']}) — {'REQUIRED' if c.get('required') else 'expected'}"
            for c in expected_cases
        )

        user_message = f"""EXPECTED CASES TO FIND:
{cases_description}

RESPONSE TEXT:
{response[:4000]}

Check whether each expected case appears in the response. Return JSON."""

        try:
            data = self._call_api(RETRIEVAL_JUDGE_SYSTEM_PROMPT, user_message)
            parsed = self._parse_json_response(data)

            return RetrievalVerdict(
                verdict=parsed.get("verdict", "FAIL"),
                found_cases=parsed.get("found_cases", []),
                missing_required=parsed.get("missing_required", []),
                reasoning=parsed.get("reasoning", ""),
            )

        except Exception as e:
            return RetrievalVerdict(
                verdict="ERROR",
                found_cases=[],
                missing_required=[],
                reasoning=f"Judge error: {e}",
                error=str(e),
            )

    def score_task(
        self,
        task: dict,
        response: str,
        adapter_name: str,
        score_retrieval: bool = True,
    ) -> dict:
        """
        Score all criteria for a task and return a complete task result.

        Args:
            task: Task definition dict from a query JSON file
            response: The system's response text
            adapter_name: Name of the adapter being scored
            score_retrieval: Whether to run retrieval scoring
                             (False for Claude-Ungrounded)

        Returns:
            Dict with full scoring results
        """
        synthesis_criteria = [
            c for c in task.get("criteria", [])
            if c.get("type") == "synthesis"
        ]

        criterion_verdicts = []
        for criterion in synthesis_criteria:
            verdict = self.evaluate_criterion(
                query=task["query"],
                response=response,
                criterion=criterion,
            )
            criterion_verdicts.append(verdict)
            # Small delay to avoid rate limits on judge calls
            time.sleep(0.5)

        # Retrieval scoring
        retrieval_verdict = None
        if score_retrieval and task.get("expected_cases"):
            retrieval_verdict = self.evaluate_retrieval(
                response=response,
                expected_cases=task["expected_cases"],
            )

        # Task-level all-pass score
        synthesis_verdicts = [v.verdict for v in criterion_verdicts]
        hard_fails = [
            v for v in criterion_verdicts
            if v.verdict == "FAIL" and v.severity == "hard"
        ]
        soft_fails = [
            v for v in criterion_verdicts
            if v.verdict == "FAIL" and v.severity == "soft"
        ]

        task_pass = (
            len(hard_fails) == 0
            and len(soft_fails) == 0
            and (retrieval_verdict is None or retrieval_verdict.verdict in ("PASS", "N/A"))
        )

        # ALCT failure mode distribution
        alct_failures = {}
        for v in criterion_verdicts:
            if v.verdict == "FAIL" and v.alct_code:
                alct_failures[v.alct_code] = alct_failures.get(v.alct_code, 0) + 1

        return {
            "task_id": task["id"],
            "query": task["query"],
            "adapter": adapter_name,
            "task_pass": task_pass,
            "hard_fail_count": len(hard_fails),
            "soft_fail_count": len(soft_fails),
            "synthesis_criteria": [
                {
                    "id": v.criterion_id,
                    "title": v.criterion_title,
                    "verdict": v.verdict,
                    "severity": v.severity,
                    "reasoning": v.reasoning,
                    "alct_code": v.alct_code,
                }
                for v in criterion_verdicts
            ],
            "retrieval": {
                "verdict": retrieval_verdict.verdict if retrieval_verdict else "N/A",
                "found_cases": retrieval_verdict.found_cases if retrieval_verdict else [],
                "missing_required": retrieval_verdict.missing_required if retrieval_verdict else [],
                "reasoning": retrieval_verdict.reasoning if retrieval_verdict else "",
            },
            "alct_failure_distribution": alct_failures,
        }
