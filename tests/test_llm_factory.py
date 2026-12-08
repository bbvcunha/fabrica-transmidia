"""Testes unitários da factory tipada de LLMs (`src/agents/llm_factory.py`)."""

from __future__ import annotations

import builtins
import sys
from types import SimpleNamespace
from typing import Any

import pytest
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import SecretStr

from src.agents.llm_factory import (
    AgentRole,
    GoogleBackend,
    LLMProvider,
    LLMSettings,
    create_chat_model,
    create_genai_client,
    resolve_role_spec,
)


@pytest.mark.unit
def test_default_tier_routing_flash_vs_pro(clean_llm_env: None) -> None:
    """Roteiro/crítica/direção visual usam Pro; JSON/orquestração/QA primário usam Flash."""
    settings = LLMSettings(_env_file=None)  # type: ignore[call-arg]

    pro_roles = (
        AgentRole.SHOWRUNNER_CRITIC,
        AgentRole.CANON_SCREENWRITER,
        AgentRole.VISUAL_DIRECTOR,
        AgentRole.QA_TIEBREAKER,
    )
    flash_roles = (
        AgentRole.TECH_ARCHITECT_3D,
        AgentRole.COMP_COLOR_DIRECTOR,
        AgentRole.AUDIO_DIRECTOR,
        AgentRole.CONTINUITY_QA_GUARDIAN,
    )

    for role in pro_roles:
        spec = resolve_role_spec(role, settings)
        assert spec.provider is LLMProvider.GOOGLE_GENAI
        assert spec.backend is GoogleBackend.GEMINI_API
        assert spec.model_id == settings.llm_model_pro

    for role in flash_roles:
        spec = resolve_role_spec(role, settings)
        assert spec.provider is LLMProvider.GOOGLE_GENAI
        assert spec.backend is GoogleBackend.GEMINI_API
        assert spec.model_id == settings.llm_model_flash


@pytest.mark.unit
def test_role_override_from_env_google_and_anthropic(
    clean_llm_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Overrides por papel via `.env` devem suportar modelo Google puro e prefixo `anthropic:`."""
    monkeypatch.setenv("LLM_OVERRIDE_CANON_SCREENWRITER", "gemini-2.5-pro-exp")
    monkeypatch.setenv("LLM_OVERRIDE_QA_TIEBREAKER", "anthropic:claude-sonnet-4-20250514")
    settings = LLMSettings(_env_file=None)  # type: ignore[call-arg]

    writer_spec = resolve_role_spec(AgentRole.CANON_SCREENWRITER, settings)
    assert writer_spec.provider is LLMProvider.GOOGLE_GENAI
    assert writer_spec.model_id == "gemini-2.5-pro-exp"
    assert writer_spec.backend is GoogleBackend.GEMINI_API

    qa_spec = resolve_role_spec(AgentRole.QA_TIEBREAKER, settings)
    assert qa_spec.provider is LLMProvider.ANTHROPIC
    assert qa_spec.model_id == "claude-sonnet-4-20250514"
    assert qa_spec.backend is None


@pytest.mark.unit
def test_invalid_override_prefix_raises_value_error(clean_llm_env: None) -> None:
    """Prefixos desconhecidos em overrides de modelo devem falhar explicitamente."""
    settings = LLMSettings(
        _env_file=None,  # type: ignore[call-arg]
        llm_override_qa_tiebreaker="litellm:gpt-4o",
    )
    with pytest.raises(ValueError, match="Prefixo de provedor não suportado"):
        resolve_role_spec(AgentRole.QA_TIEBREAKER, settings)


@pytest.mark.unit
def test_create_chat_model_gemini_api_requires_key(clean_llm_env: None) -> None:
    """No backend `gemini_api`, ausência de `GEMINI_API_KEY` deve levantar `ValueError`."""
    settings = LLMSettings(_env_file=None, llm_backend=GoogleBackend.GEMINI_API)  # type: ignore[call-arg]
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        create_chat_model(AgentRole.CONTINUITY_QA_GUARDIAN, settings)


@pytest.mark.unit
def test_create_chat_model_gemini_api_instantiates_native_class(clean_llm_env: None) -> None:
    """Instancia `ChatGoogleGenerativeAI` com chave e parâmetros corretos no modo `gemini_api`."""
    settings = LLMSettings(
        _env_file=None,  # type: ignore[call-arg]
        llm_backend=GoogleBackend.GEMINI_API,
        gemini_api_key=SecretStr("test-gemini-key"),
    )
    model = create_chat_model(AgentRole.CONTINUITY_QA_GUARDIAN, settings)
    assert isinstance(model, ChatGoogleGenerativeAI)
    assert model.model == settings.llm_model_flash
    assert model.temperature == 0.0


@pytest.mark.unit
def test_create_chat_model_vertex_ai_validates_project_and_passes_flags(
    clean_llm_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Backend `vertex_ai` exige `GOOGLE_CLOUD_PROJECT` e passa `vertexai=True` ao construtor."""
    settings_missing = LLMSettings(
        _env_file=None,  # type: ignore[call-arg]
        llm_backend=GoogleBackend.VERTEX_AI,
    )
    with pytest.raises(ValueError, match="GOOGLE_CLOUD_PROJECT"):
        create_chat_model(AgentRole.CANON_SCREENWRITER, settings_missing)

    captured: dict[str, Any] = {}

    class _DummyGoogleChat:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)

    monkeypatch.setattr("src.agents.llm_factory.ChatGoogleGenerativeAI", _DummyGoogleChat)
    settings_ok = LLMSettings(
        _env_file=None,  # type: ignore[call-arg]
        llm_backend=GoogleBackend.VERTEX_AI,
        google_cloud_project="meu-projeto-gcp",
        google_cloud_location="southamerica-east1",
    )
    create_chat_model(AgentRole.CANON_SCREENWRITER, settings_ok)

    assert captured["vertexai"] is True
    assert captured["project"] == "meu-projeto-gcp"
    assert captured["location"] == "southamerica-east1"
    assert captured["model"] == settings_ok.llm_model_pro
    assert "api_key" not in captured


@pytest.mark.unit
def test_create_chat_model_anthropic_missing_extra_gives_clear_error(
    clean_llm_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sem o extra `[anthropic]`, orienta a instalação via `uv sync --extra anthropic`."""
    settings = LLMSettings(
        _env_file=None,  # type: ignore[call-arg]
        anthropic_api_key=SecretStr("test-anthropic-key"),
    )
    real_import = builtins.__import__

    def _block_anthropic(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "langchain_anthropic":
            raise ImportError("No module named 'langchain_anthropic'")
        return real_import(name, *args, **kwargs)

    monkeypatch.delitem(sys.modules, "langchain_anthropic", raising=False)
    monkeypatch.setattr(builtins, "__import__", _block_anthropic)

    with pytest.raises(ImportError, match="uv sync --extra anthropic"):
        create_chat_model(
            AgentRole.QA_TIEBREAKER,
            settings,
            provider_override=LLMProvider.ANTHROPIC,
        )


@pytest.mark.unit
def test_create_chat_model_anthropic_uses_optional_sdk_when_available(
    clean_llm_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Com `langchain_anthropic` disponível, instancia `ChatAnthropic` com modelo e chave."""
    captured: dict[str, Any] = {}

    class _DummyChatAnthropic:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)

    monkeypatch.setitem(
        sys.modules,
        "langchain_anthropic",
        SimpleNamespace(ChatAnthropic=_DummyChatAnthropic),
    )
    settings = LLMSettings(
        _env_file=None,  # type: ignore[call-arg]
        anthropic_api_key=SecretStr("test-anthropic-key"),
        anthropic_model_qa_tiebreaker="claude-sonnet-4-20250514",
    )

    instance = create_chat_model(
        AgentRole.QA_TIEBREAKER,
        settings,
        provider_override=LLMProvider.ANTHROPIC,
    )
    assert isinstance(instance, _DummyChatAnthropic)
    assert captured["model"] == "claude-sonnet-4-20250514"
    assert captured["temperature"] == 0.0
    assert captured["api_key"].get_secret_value() == "test-anthropic-key"


@pytest.mark.unit
def test_create_genai_client_supports_both_backends(
    clean_llm_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`create_genai_client` configura `google.genai.Client` para Gemini API e Vertex AI."""
    calls: list[dict[str, Any]] = []

    def _fake_client(**kwargs: Any) -> SimpleNamespace:
        calls.append(kwargs)
        return SimpleNamespace(**kwargs)

    monkeypatch.setattr("src.agents.llm_factory.genai.Client", _fake_client)

    api_settings = LLMSettings(
        _env_file=None,  # type: ignore[call-arg]
        llm_backend=GoogleBackend.GEMINI_API,
        gemini_api_key=SecretStr("test-key"),
    )
    create_genai_client(api_settings)

    vertex_settings = LLMSettings(
        _env_file=None,  # type: ignore[call-arg]
        llm_backend=GoogleBackend.VERTEX_AI,
        google_cloud_project="proj-123",
        google_cloud_location="us-central1",
    )
    create_genai_client(vertex_settings)

    assert calls == [
        {"api_key": "test-key"},
        {"vertexai": True, "project": "proj-123", "location": "us-central1"},
    ]
