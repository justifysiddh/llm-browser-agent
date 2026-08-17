"""
ElementResolver
---------------
Takes a compressed DOM tree + a natural-language instruction and asks an
LLM to return the target element's `ref` plus the intended action.

Design notes:
  - Forces structured JSON output (schema below) so execution is
    deterministic — no regex-parsing free-form model text.
  - Includes a confidence score + short rationale so the agent can decide
    whether to auto-execute or ask for human confirmation (important for
    destructive actions like "delete", "submit payment", etc).
  - Provider-agnostic: any callable that takes (system, user) -> str works,
    so this can run against Groq, OpenRouter, OpenAI, local Ollama, etc.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable, Optional

LLMCallable = Callable[[str, str], str]  # (system_prompt, user_prompt) -> raw text

RESOLVER_SYSTEM_PROMPT = """You are a DOM element resolver for a browser \
automation agent. You will be given:
1. A compressed JSON representation of the visible page (tag, role, text, \
name, attrs, and a short `ref` id per element).
2. A natural-language instruction describing what the user wants to do.

Return ONLY a single JSON object, no prose, no markdown fences, matching \
exactly this schema:

{
  "ref": "<the ref id of the target element, or null if none match>",
  "action": "click | type | select | check | uncheck | hover | scroll_to",
  "value": "<text to type or option to select, or null>",
  "confidence": <float 0.0-1.0>,
  "rationale": "<one short sentence>",
  "destructive": <true|false — true for delete/submit/pay/confirm-irreversible actions>
}

If multiple elements plausibly match, pick the single best one and lower \
confidence accordingly. If nothing matches, set ref to null and confidence \
to 0.0."""


@dataclass
class ResolvedAction:
    ref: Optional[str]
    action: str
    value: Optional[str]
    confidence: float
    rationale: str
    destructive: bool

    @property
    def is_confident(self) -> bool:
        return self.confidence >= 0.6 and self.ref is not None


class ElementResolver:
    def __init__(self, llm_call: LLMCallable, min_confidence: float = 0.6):
        self.llm_call = llm_call
        self.min_confidence = min_confidence

    def resolve(self, dom_json: str, instruction: str,
                retry_context: Optional[str] = None) -> ResolvedAction:
        user_prompt = f"PAGE:\n{dom_json}\n\nINSTRUCTION:\n{instruction}"
        if retry_context:
            user_prompt += (
                f"\n\nNOTE: A previous attempt failed with: {retry_context}. "
                "Consider alternative elements."
            )

        raw = self.llm_call(RESOLVER_SYSTEM_PROMPT, user_prompt)
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            if raw.startswith("json"):
                raw = raw[4:]
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as e:
            raise ResolverParseError(f"Model did not return valid JSON: {e}\nRaw: {raw}")

        return ResolvedAction(
            ref=parsed.get("ref"),
            action=parsed.get("action", "click"),
            value=parsed.get("value"),
            confidence=float(parsed.get("confidence", 0.0)),
            rationale=parsed.get("rationale", ""),
            destructive=bool(parsed.get("destructive", False)),
        )


class ResolverParseError(Exception):
    pass
