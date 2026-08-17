"""
DOM Compressor
--------------
The single hardest problem in this project: turn a full-page DOM (which can
be 500KB-5MB of HTML) into a compact, structured representation that:

  1. Fits comfortably inside an LLM context window (target: <8k tokens
     for a typical page).
  2. Preserves enough structural + semantic signal (tag, role, visible
     text, aria-labels, name/id/data-testid, position) for the model to
     correctly identify the target element.
  3. Assigns every interactive/visible element a short, stable reference
     ID (e.g. "e42") that maps back to a real Playwright locator.

Strategy:
  - Walk the accessibility tree (preferred) or DOM as fallback.
  - Drop invisible / zero-size / script / style / svg-path-noise nodes.
  - Collapse deeply nested wrapper divs with no direct text/role into
    their nearest meaningful ancestor.
  - Cap text length per node; cap total node count with a relevance-based
    priority queue (interactive elements > text-bearing elements > pure
    layout elements).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional

INTERACTIVE_TAGS = {
    "a", "button", "input", "select", "textarea", "option",
    "label", "summary",
}
INTERACTIVE_ROLES = {
    "button", "link", "checkbox", "radio", "combobox", "textbox",
    "menuitem", "tab", "switch", "slider", "option",
}
NOISE_TAGS = {"script", "style", "svg", "path", "noscript", "meta", "link"}

MAX_TEXT_LEN = 60
MAX_NODES = 400  # hard cap before we start pruning by priority


@dataclass
class DomNode:
    ref: str                     # short stable id, e.g. "e17"
    tag: str
    role: Optional[str] = None
    text: Optional[str] = None
    name: Optional[str] = None   # aria-label / name attr / placeholder
    attrs: dict = field(default_factory=dict)  # id, data-testid, type
    children: list["DomNode"] = field(default_factory=list)
    interactive: bool = False
    bbox: Optional[tuple] = None  # (x, y, w, h) for disambiguation

    def to_compact_dict(self) -> dict:
        d = {"ref": self.ref, "tag": self.tag}
        if self.role:
            d["role"] = self.role
        if self.text:
            d["text"] = self.text
        if self.name:
            d["name"] = self.name
        if self.attrs:
            d["attrs"] = self.attrs
        if self.children:
            d["children"] = [c.to_compact_dict() for c in self.children]
        return d


class DOMCompressor:
    """
    Consumes a raw snapshot (from Playwright's accessibility.snapshot()
    or a serialized DOM walk) and produces:
      - a compact JSON tree suitable for LLM input
      - a ref -> Playwright locator strategy map for execution
    """

    def __init__(self, max_nodes: int = MAX_NODES):
        self.max_nodes = max_nodes
        self._ref_counter = 0
        self._ref_map: dict[str, dict] = {}

    def _next_ref(self) -> str:
        self._ref_counter += 1
        return f"e{self._ref_counter}"

    def _is_noise(self, node_tag: str, visible: bool, bbox: dict | None) -> bool:
        if node_tag in NOISE_TAGS:
            return True
        if not visible:
            return True
        if bbox and (bbox.get("width", 0) <= 0 or bbox.get("height", 0) <= 0):
            return True
        return False

    def _truncate(self, text: Optional[str]) -> Optional[str]:
        if not text:
            return None
        text = " ".join(text.split())
        if len(text) > MAX_TEXT_LEN:
            return text[:MAX_TEXT_LEN].rstrip() + "…"
        return text or None

    def compress(self, raw_nodes: list[dict]) -> tuple[dict, dict]:
        """
        raw_nodes: flat list of dicts pulled from the page via an injected
        JS walker (see js/dom_walker.js), each shaped like:
            {
              "tag": "button", "role": "button", "text": "...",
              "name": "...", "id": "...", "data_testid": "...",
              "visible": true, "bbox": {...}, "parent_index": int,
              "index": int
            }

        Returns (compact_tree_dict, ref_map) where ref_map lets the
        executor resolve "e42" back to a concrete Playwright locator
        strategy (prefer data-testid > id > role+name > text > bbox
        fallback).
        """
        nodes_by_index: dict[int, DomNode] = {}
        priority: list[tuple[int, int]] = []  # (priority_score, index)

        for raw in raw_nodes:
            if self._is_noise(raw.get("tag", ""), raw.get("visible", False),
                               raw.get("bbox")):
                continue

            tag = raw.get("tag", "div")
            role = raw.get("role")
            is_interactive = tag in INTERACTIVE_TAGS or role in INTERACTIVE_ROLES

            ref = self._next_ref()
            node = DomNode(
                ref=ref,
                tag=tag,
                role=role,
                text=self._truncate(raw.get("text")),
                name=self._truncate(raw.get("name")),
                interactive=is_interactive,
                bbox=tuple(raw["bbox"].values()) if raw.get("bbox") else None,
            )

            attrs = {}
            if raw.get("data_testid"):
                attrs["data-testid"] = raw["data_testid"]
            if raw.get("id"):
                attrs["id"] = raw["id"]
            if raw.get("input_type"):
                attrs["type"] = raw["input_type"]
            node.attrs = attrs

            # skip pure layout noise: no text, no name, not interactive,
            # no useful attrs -> only keep if it has children later
            has_signal = bool(node.text or node.name or is_interactive or attrs)

            score = (
                100 if is_interactive else
                50 if node.text or node.name else
                10
            )

            nodes_by_index[raw["index"]] = node
            priority.append((score, raw["index"], ref, raw, attrs))

        # Prune to max_nodes by priority score, always keeping top N
        priority.sort(key=lambda x: -x[0])
        kept = priority[: self.max_nodes]
        keep_indices = {idx for _, idx, *_ in kept}

        # Only nodes that survive pruning get a ref_map entry — refs for
        # pruned-out nodes are intentionally not resolvable.
        for _, idx, ref, raw, attrs in kept:
            self._ref_map[ref] = {
                "strategy": self._pick_strategy(raw, attrs),
                "tag": nodes_by_index[idx].tag,
                "text": nodes_by_index[idx].text,
            }

        pruned = {i: n for i, n in nodes_by_index.items() if i in keep_indices}

        # Rebuild parent-child relationships from raw_nodes' parent_index
        index_lookup = {raw["index"]: raw for raw in raw_nodes}
        roots = []
        for idx, node in pruned.items():
            parent_idx = index_lookup[idx].get("parent_index")
            if parent_idx in pruned:
                pruned[parent_idx].children.append(node)
            else:
                roots.append(node)

        tree = {"tag": "root", "children": [r.to_compact_dict() for r in roots]}
        return tree, self._ref_map

    def _pick_strategy(self, raw: dict, attrs: dict) -> dict:
        """
        Resolution priority (most stable -> least stable):
          1. data-testid
          2. id
          3. role + accessible name
          4. exact visible text
          5. bounding-box coordinate click (last resort, most brittle)
        """
        if attrs.get("data-testid"):
            return {"type": "testid", "value": attrs["data-testid"]}
        if attrs.get("id"):
            return {"type": "id", "value": attrs["id"]}
        if raw.get("role") and raw.get("name"):
            return {"type": "role", "role": raw["role"], "name": raw["name"]}
        if raw.get("text"):
            return {"type": "text", "value": raw["text"][:80]}
        if raw.get("bbox"):
            return {"type": "bbox", "value": raw["bbox"]}
        return {"type": "unresolvable"}

    def to_llm_prompt_fragment(self, tree: dict) -> str:
        """Serialize compact tree to a token-efficient pseudo-JSON string."""
        return json.dumps(tree, separators=(",", ":"), ensure_ascii=False)
