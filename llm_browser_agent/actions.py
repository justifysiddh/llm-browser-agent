"""
Actions
-------
Executes a ResolvedAction against a real Playwright page using the
strategy stored in the ref_map, with a self-healing fallback chain:

  1. Try the primary strategy (testid > id > role+name > text > bbox).
  2. If the locator resolves to zero or multiple elements, fall back to
     the next strategy in the chain.
  3. If all strategies fail, surface a structured failure so the caller
     (BrowserAgent) can re-run the resolver with retry_context, giving
     the LLM one more shot with the failure reason.

This fallback chain is what makes the framework "self-healing": a site
redesign that removes a data-testid but keeps the button's visible text
will still work, because we degrade gracefully instead of hard-failing.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Any


class Action(str, Enum):
    CLICK = "click"
    TYPE = "type"
    SELECT = "select"
    CHECK = "check"
    UNCHECK = "uncheck"
    HOVER = "hover"
    SCROLL_TO = "scroll_to"


@dataclass
class ActionResult:
    success: bool
    strategy_used: Optional[str] = None
    error: Optional[str] = None
    screenshot_path: Optional[str] = None


class ActionExecutor:
    """
    Wraps a Playwright `page` object. Kept separate from ElementResolver
    so the resolver can be unit-tested without a real browser.
    """

    def __init__(self, page: Any, timeout_ms: int = 5000):
        self.page = page
        self.timeout_ms = timeout_ms

    def _locator_for_strategy(self, strategy: dict):
        kind = strategy.get("type")
        if kind == "testid":
            return self.page.get_by_test_id(strategy["value"])
        if kind == "id":
            return self.page.locator(f"#{strategy['value']}")
        if kind == "role":
            return self.page.get_by_role(strategy["role"], name=strategy["name"])
        if kind == "text":
            return self.page.get_by_text(strategy["value"], exact=False)
        # bbox fallback handled separately (coordinate click)
        return None

    def execute(self, ref_entry: dict, action: Action, value: Optional[str]) -> ActionResult:
        strategies = ref_entry.get("fallback_chain") or [ref_entry["strategy"]]

        last_error = None
        for strategy in strategies:
            try:
                if strategy.get("type") == "bbox":
                    box = strategy["value"]
                    x = box["x"] + box["width"] / 2
                    y = box["y"] + box["height"] / 2
                    self.page.mouse.click(x, y)
                    return ActionResult(success=True, strategy_used="bbox")

                locator = self._locator_for_strategy(strategy)
                if locator is None:
                    continue

                count = locator.count()
                if count == 0:
                    last_error = f"strategy {strategy} matched 0 elements"
                    continue
                if count > 1:
                    locator = locator.first

                self._perform(locator, action, value)
                return ActionResult(success=True, strategy_used=strategy.get("type"))

            except Exception as e:  # noqa: BLE001 - we deliberately want broad catch here
                last_error = f"strategy {strategy} raised: {e}"
                continue

        return ActionResult(success=False, error=last_error or "no strategy succeeded")

    def _perform(self, locator, action: Action, value: Optional[str]) -> None:
        if action == Action.CLICK:
            locator.click(timeout=self.timeout_ms)
        elif action == Action.TYPE:
            locator.fill(value or "", timeout=self.timeout_ms)
        elif action == Action.SELECT:
            locator.select_option(value, timeout=self.timeout_ms)
        elif action == Action.CHECK:
            locator.check(timeout=self.timeout_ms)
        elif action == Action.UNCHECK:
            locator.uncheck(timeout=self.timeout_ms)
        elif action == Action.HOVER:
            locator.hover(timeout=self.timeout_ms)
        elif action == Action.SCROLL_TO:
            locator.scroll_into_view_if_needed(timeout=self.timeout_ms)
        else:
            raise ValueError(f"Unsupported action: {action}")
