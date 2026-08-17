"""
BrowserAgent
------------
Top-level orchestrator. Public API is intentionally tiny:

    agent = BrowserAgent(page, llm_call=my_llm_fn)
    agent.do("click the 'Add to cart' button")
    agent.do("type 'sidharth@example.com' into the email field")

Internally this ties together:
  DOMCompressor  -> compress live page into LLM-readable JSON
  ElementResolver -> ask LLM which ref + action matches the instruction
  ActionExecutor  -> execute with fallback-chain self-healing
  retry loop      -> on failure, re-snapshot + re-resolve with error context
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Optional

from .dom_compressor import DOMCompressor
from .resolver import ElementResolver, LLMCallable, ResolverParseError
from .actions import ActionExecutor, Action, ActionResult

logger = logging.getLogger("llm_browser_agent")

# Injected once per page; walks the live DOM and returns the flat node list
# that DOMCompressor expects. Kept as a separate JS asset for readability.
_DOM_WALKER_JS_PATH = "llm_browser_agent/js/dom_walker.js"


@dataclass
class AgentConfig:
    max_retries: int = 2
    require_confirmation_for_destructive: bool = True
    max_nodes: int = 400


class DestructiveActionBlocked(Exception):
    """Raised when the resolver flags an action as destructive and the
    caller hasn't supplied a confirmation callback that returns True."""


class BrowserAgent:
    def __init__(
        self,
        page: Any,
        llm_call: LLMCallable,
        config: Optional[AgentConfig] = None,
        confirm_callback: Optional[callable] = None,
    ):
        self.page = page
        self.config = config or AgentConfig()
        self.compressor = DOMCompressor(max_nodes=self.config.max_nodes)
        self.resolver = ElementResolver(llm_call)
        self.executor = ActionExecutor(page)
        self.confirm_callback = confirm_callback

    def _snapshot(self) -> tuple[str, dict]:
        with open(_DOM_WALKER_JS_PATH, "r", encoding="utf-8") as f:
            walker_js = f.read()
        raw_nodes = self.page.evaluate(walker_js)
        tree, ref_map = self.compressor.compress(raw_nodes)
        dom_json = self.compressor.to_llm_prompt_fragment(tree)
        return dom_json, ref_map

    def do(self, instruction: str) -> ActionResult:
        """
        Execute a single natural-language browser instruction end-to-end.
        Raises DestructiveActionBlocked if the resolved action is flagged
        destructive and no confirmation is granted.
        """
        retry_context = None

        for attempt in range(self.config.max_retries + 1):
            dom_json, ref_map = self._snapshot()

            try:
                resolved = self.resolver.resolve(dom_json, instruction, retry_context)
            except ResolverParseError as e:
                retry_context = str(e)
                logger.warning("resolver parse failure (attempt %d): %s", attempt, e)
                continue

            if not resolved.is_confident:
                retry_context = (
                    f"low confidence ({resolved.confidence}) or no ref match: "
                    f"{resolved.rationale}"
                )
                logger.warning("low-confidence resolution (attempt %d): %s",
                                attempt, retry_context)
                continue

            if resolved.destructive and self.config.require_confirmation_for_destructive:
                if not self.confirm_callback or not self.confirm_callback(resolved):
                    raise DestructiveActionBlocked(
                        f"Blocked destructive action: {resolved.rationale}"
                    )

            ref_entry = ref_map.get(resolved.ref)
            if not ref_entry:
                retry_context = f"ref {resolved.ref} not found in ref_map"
                continue

            result = self.executor.execute(
                ref_entry, Action(resolved.action), resolved.value
            )
            if result.success:
                logger.info("action succeeded via %s strategy", result.strategy_used)
                return result

            retry_context = result.error
            logger.warning("execution failed (attempt %d): %s", attempt, retry_context)

        return ActionResult(success=False, error=f"exhausted retries: {retry_context}")

    def do_many(self, instructions: list[str]) -> list[ActionResult]:
        return [self.do(instr) for instr in instructions]
