import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from llm_browser_agent.dom_compressor import DOMCompressor


def make_raw_node(index, tag, parent_index=None, **kwargs):
    base = {
        "index": index,
        "parent_index": parent_index,
        "tag": tag,
        "role": None,
        "text": None,
        "name": None,
        "id": None,
        "data_testid": None,
        "input_type": None,
        "visible": True,
        "bbox": {"x": 0, "y": 0, "width": 100, "height": 20},
    }
    base.update(kwargs)
    return base


def test_compress_drops_invisible_nodes():
    raw = [
        make_raw_node(0, "div"),
        make_raw_node(1, "button", parent_index=0, text="Submit", visible=False, bbox=None),
    ]
    compressor = DOMCompressor()
    tree, ref_map = compressor.compress(raw)
    # invisible button should not appear anywhere in ref_map
    texts = [v.get("text") for v in ref_map.values()]
    assert "Submit" not in texts


def test_compress_assigns_stable_refs():
    raw = [
        make_raw_node(0, "div"),
        make_raw_node(1, "button", parent_index=0, text="Add to cart",
                       data_testid="add-cart-btn"),
    ]
    compressor = DOMCompressor()
    tree, ref_map = compressor.compress(raw)
    assert len(ref_map) == 2
    strategies = [v["strategy"] for v in ref_map.values()]
    assert any(s["type"] == "testid" and s["value"] == "add-cart-btn" for s in strategies)


def test_strategy_priority_prefers_testid_over_text():
    raw = [
        make_raw_node(0, "button", text="Click me", data_testid="cta", id="submit-id"),
    ]
    compressor = DOMCompressor()
    _, ref_map = compressor.compress(raw)
    strategy = list(ref_map.values())[0]["strategy"]
    assert strategy["type"] == "testid"


def test_prunes_to_max_nodes():
    raw = [make_raw_node(0, "div")]
    for i in range(1, 600):
        raw.append(make_raw_node(i, "span", parent_index=0, text=f"item {i}"))
    compressor = DOMCompressor(max_nodes=50)
    tree, ref_map = compressor.compress(raw)
    assert len(ref_map) <= 50


def test_text_truncation():
    long_text = "a" * 200
    raw = [make_raw_node(0, "p", text=long_text)]
    compressor = DOMCompressor()
    tree, ref_map = compressor.compress(raw)
    node_text = list(ref_map.values())[0]["text"]
    assert len(node_text) <= 61  # MAX_TEXT_LEN + ellipsis
