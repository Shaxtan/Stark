"""Anthropic provider registration (premium tier).

The implementation lives in :mod:`llm.anthropic_provider` and is left completely
intact; this module only wires it into the provider registry. Anthropic remains
fully available — it is simply no longer the development default.
"""
from __future__ import annotations

from llm.anthropic_provider import AnthropicProvider
from llm.base import LLMProvider
from llm.providers import register_provider
from shared.config import Settings

_DEFAULT_MODEL = "claude-opus-4-8"


def _build(settings: Settings) -> LLMProvider:
    return AnthropicProvider(
        api_key=settings.llm_api_key,
        default_model=settings.llm_model_default or _DEFAULT_MODEL,
    )


register_provider("anthropic", factory=_build, default_model=_DEFAULT_MODEL)
