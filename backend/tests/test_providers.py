"""Multi-provider LLM architecture tests.

Infra-free: asserts the provider registry, config-driven selection, model
resolution, and that Anthropic stays intact alongside the new Gemini provider.
No network — providers are constructed but not called.
"""
from __future__ import annotations

import pytest

from llm.anthropic_provider import AnthropicProvider
from llm.base import ProviderUnavailable
from llm.manager import LLMManager
from llm.providers import create_provider, registered_providers
from llm.providers.gemini import GeminiProvider
from llm.providers.groq import GroqProvider
from shared.config import Settings


def _settings(**over) -> Settings:
    base = dict(llm_provider="gemini", llm_api_key="", llm_model_default="", llm_base_url="")
    base.update(over)
    return Settings(**base)  # type: ignore[arg-type]


def test_registry_has_anthropic_and_gemini():
    names = registered_providers()
    assert "anthropic" in names
    assert "gemini" in names


def test_registry_auto_discovers_groq():
    # Groq self-registers by import alone — no manager/registry edits required.
    assert "groq" in registered_providers()


def test_create_each_provider():
    assert isinstance(create_provider("anthropic", _settings(llm_provider="anthropic")), AnthropicProvider)
    assert isinstance(create_provider("gemini", _settings()), GeminiProvider)
    assert isinstance(create_provider("groq", _settings(llm_provider="groq")), GroqProvider)


def test_unknown_provider_raises():
    # An intentionally-deferred provider is still unknown to the registry.
    with pytest.raises(ProviderUnavailable):
        create_provider("openrouter", _settings(llm_provider="openrouter"))


def test_config_selects_groq_with_default_model():
    m = LLMManager(_settings(llm_provider="groq"))
    assert m.provider.name == "groq"
    assert m.default_model == "llama-3.3-70b-versatile"


def test_groq_is_openai_compatible_and_key_gated():
    # Groq reuses the OpenAI-compat base (plug-in proof) and gates on the key.
    assert LLMManager(_settings(llm_provider="groq", llm_api_key="")).available is False
    assert LLMManager(_settings(llm_provider="groq", llm_api_key="k")).available is True


def test_config_selects_active_provider():
    assert LLMManager(_settings(llm_provider="gemini")).provider.name == "gemini"
    assert LLMManager(_settings(llm_provider="anthropic")).provider.name == "anthropic"


def test_gemini_is_default_for_development():
    # The shipped default (no override) is a free provider, not anthropic.
    assert Settings().llm_provider == "gemini"


def test_default_model_falls_back_to_provider_default():
    m = LLMManager(_settings(llm_provider="gemini", llm_model_default=""))
    assert m.default_model == "gemini-2.0-flash"


def test_model_resolution_adapts_to_active_provider():
    m = LLMManager(_settings(llm_provider="gemini"))
    # A Claude model stored on an agent resolves to the active (Gemini) default.
    assert m._resolve_model("claude-opus-4-8") == "gemini-2.0-flash"
    assert m._resolve_model("gemini-2.0-flash") == "gemini-2.0-flash"
    # Under Anthropic the Claude model is kept.
    assert LLMManager(_settings(llm_provider="anthropic"))._resolve_model("claude-opus-4-8") == "claude-opus-4-8"


def test_cross_provider_configured_default_is_ignored():
    # A stale Claude default while Gemini is active must not leak through.
    m = LLMManager(_settings(llm_provider="gemini", llm_model_default="claude-opus-4-8"))
    assert m.default_model == "gemini-2.0-flash"


def test_availability_gated_on_api_key():
    assert LLMManager(_settings(llm_provider="gemini", llm_api_key="")).available is False
    assert LLMManager(_settings(llm_provider="gemini", llm_api_key="k")).available is True
