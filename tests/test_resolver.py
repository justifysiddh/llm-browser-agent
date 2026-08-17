import sys
import os
import json
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from llm_browser_agent.resolver import ElementResolver, ResolverParseError


def mock_llm_good(system, user):
    return json.dumps({
        "ref": "e2",
        "action": "click",
        "value": None,
        "confidence": 0.92,
        "rationale": "Button labeled 'Add to cart' matches instruction.",
        "destructive": False,
    })


def mock_llm_markdown_wrapped(system, user):
    return "```json\n" + json.dumps({
        "ref": "e5",
        "action": "type",
        "value": "hello@example.com",
        "confidence": 0.8,
        "rationale": "Email input field.",
        "destructive": False,
    }) + "\n```"


def mock_llm_garbage(system, user):
    return "sure, here's the element: e2 probably"


def test_resolver_parses_clean_json():
    resolver = ElementResolver(mock_llm_good)
    result = resolver.resolve("{}", "click add to cart")
    assert result.ref == "e2"
    assert result.is_confident


def test_resolver_strips_markdown_fences():
    resolver = ElementResolver(mock_llm_markdown_wrapped)
    result = resolver.resolve("{}", "type email")
    assert result.ref == "e5"
    assert result.value == "hello@example.com"


def test_resolver_raises_on_garbage():
    resolver = ElementResolver(mock_llm_garbage)
    with pytest.raises(ResolverParseError):
        resolver.resolve("{}", "click something")


def test_low_confidence_not_confident():
    def mock_low_conf(system, user):
        return json.dumps({
            "ref": "e9", "action": "click", "value": None,
            "confidence": 0.3, "rationale": "unsure", "destructive": False,
        })
    resolver = ElementResolver(mock_low_conf)
    result = resolver.resolve("{}", "click the thing")
    assert not result.is_confident


def test_null_ref_not_confident():
    def mock_no_match(system, user):
        return json.dumps({
            "ref": None, "action": "click", "value": None,
            "confidence": 0.0, "rationale": "no matching element", "destructive": False,
        })
    resolver = ElementResolver(mock_no_match)
    result = resolver.resolve("{}", "click nonexistent button")
    assert not result.is_confident
