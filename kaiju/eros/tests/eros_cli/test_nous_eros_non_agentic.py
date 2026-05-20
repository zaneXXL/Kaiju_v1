"""Tests for the Nous-Eros-3/4 non-agentic warning detector.

Prior to this check, the warning fired on any model whose name contained
``"eros"`` anywhere (case-insensitive). That false-positived on unrelated
local Modelfiles such as ``eros-brain:qwen3-14b-ctx16k`` — a tool-capable
Qwen3 wrapper that happens to live under the "eros" tag namespace.

``is_nous_eros_non_agentic`` should only match the actual Nous Research
Eros-3 / Eros-4 chat family.
"""

from __future__ import annotations

import pytest

from eros_cli.model_switch import (
    _EROS_MODEL_WARNING,
    _check_eros_model_warning,
    is_nous_eros_non_agentic,
)


@pytest.mark.parametrize(
    "model_name",
    [
        "NousResearch/Eros-3-Llama-3.1-70B",
        "NousResearch/Eros-3-Llama-3.1-405B",
        "eros-3",
        "Eros-3",
        "eros-4",
        "eros-4-405b",
        "eros_4_70b",
        "openrouter/eros3:70b",
        "openrouter/nousresearch/eros-4-405b",
        "NousResearch/Eros3",
        "eros-3.1",
    ],
)
def test_matches_real_nous_eros_chat_models(model_name: str) -> None:
    assert is_nous_eros_non_agentic(model_name), (
        f"expected {model_name!r} to be flagged as Nous Eros 3/4"
    )
    assert _check_eros_model_warning(model_name) == _EROS_MODEL_WARNING


@pytest.mark.parametrize(
    "model_name",
    [
        # Kyle's local Modelfile — qwen3:14b under a custom tag
        "eros-brain:qwen3-14b-ctx16k",
        "eros-brain:qwen3-14b-ctx32k",
        "eros-honcho:qwen3-8b-ctx8k",
        # Plain unrelated models
        "qwen3:14b",
        "qwen3-coder:30b",
        "qwen2.5:14b",
        "claude-opus-4-6",
        "anthropic/claude-sonnet-4.5",
        "gpt-5",
        "openai/gpt-4o",
        "google/gemini-2.5-flash",
        "deepseek-chat",
        # Non-chat Eros models we don't warn about
        "eros-llm-2",
        "eros2-pro",
        "nous-eros-2-mistral",
        # Edge cases
        "",
        "eros",  # bare "eros" isn't the 3/4 family
        "eros-brain",
        "brain-eros-3-impostor",  # "3" not preceded by /: boundary
    ],
)
def test_does_not_match_unrelated_models(model_name: str) -> None:
    assert not is_nous_eros_non_agentic(model_name), (
        f"expected {model_name!r} NOT to be flagged as Nous Eros 3/4"
    )
    assert _check_eros_model_warning(model_name) == ""


def test_none_like_inputs_are_safe() -> None:
    assert is_nous_eros_non_agentic("") is False
    # Defensive: the helper shouldn't crash on None-ish falsy input either.
    assert _check_eros_model_warning("") == ""
