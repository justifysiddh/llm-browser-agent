# Contributing

Thanks for considering a contribution — this project genuinely needs help in a few hard areas, listed below.

## Setup

```bash
git clone https://github.com/YOUR_USERNAME/llm-browser-agent.git
cd llm-browser-agent
pip install -e ".[dev]"
playwright install chromium
pytest tests/ -v
```

## Where to start

- **`good first issue`** label — small, scoped tasks (new fallback strategies, more test coverage, docs).
- **`help wanted`** label — bigger, open-ended problems (see below).

## High-value / hard areas (help wanted)

1. **DOM compression heuristics** (`dom_compressor.py`) — the pruning logic that decides which of 500+ page elements make it into the LLM's context. Better heuristics = fewer tokens = better resolution accuracy = lower cost.
2. **Shadow DOM / iframe traversal** — `js/dom_walker.js` currently only walks `document.body`. Needs recursive shadow-root and same-origin iframe support.
3. **Selector caching** — same page + same instruction shouldn't require a fresh LLM call every run. Needs a page-fingerprint (DOM structure hash) based cache layer.
4. **Async support** — everything is currently built on Playwright's sync API. An async-native `BrowserAgent` would unblock a lot of real-world use (concurrent scraping, test suites).

## Pull requests

- One logical change per PR.
- Add/update tests in `tests/` for anything in `llm_browser_agent/`.
- Run `pytest tests/ -v` before opening — CI runs the same suite.
- Keep the resolver's JSON schema (in `resolver.py`) backward compatible unless the PR explicitly proposes a schema version bump.

## Reporting bugs

Include: target site (if not private), the instruction you passed to `.do()`, and — if possible — the DOM JSON snapshot that was sent to the LLM (log it with `logging.getLogger("llm_browser_agent").setLevel(logging.DEBUG)`).

## Code style

`ruff` is used for linting: `ruff check llm_browser_agent/`. No strict formatter enforced yet — keep it readable.
