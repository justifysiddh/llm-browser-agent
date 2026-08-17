"""
llm-browser-agent
Self-healing browser automation driven by natural language + LLM-based
DOM element resolution.

Core idea: instead of hardcoded XPath/CSS selectors that break the moment
a site changes its markup, this library compresses the live DOM into a
lightweight, LLM-readable representation, asks the model to point at the
right element for a given natural-language instruction, and executes the
action via Playwright.
"""

from .agent import BrowserAgent
from .dom_compressor import DOMCompressor
from .resolver import ElementResolver
from .actions import Action, ActionResult

__version__ = "0.1.0"

__all__ = [
    "BrowserAgent",
    "DOMCompressor",
    "ElementResolver",
    "Action",
    "ActionResult",
]
