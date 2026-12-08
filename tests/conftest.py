"""Fixtures compartilhadas da suite pytest."""

from __future__ import annotations

from pathlib import Path

import pytest

_LLM_ENV_KEYS = (
    "LLM_BACKEND",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GOOGLE_CLOUD_PROJECT",
    "GOOGLE_CLOUD_LOCATION",
    "LLM_MODEL_FLASH",
    "LLM_MODEL_PRO",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_MODEL_QA_TIEBREAKER",
    "LLM_OVERRIDE_SHOWRUNNER_CRITIC",
    "LLM_OVERRIDE_CANON_SCREENWRITER",
    "LLM_OVERRIDE_VISUAL_DIRECTOR",
    "LLM_OVERRIDE_TECH_ARCHITECT_3D",
    "LLM_OVERRIDE_COMP_COLOR_DIRECTOR",
    "LLM_OVERRIDE_AUDIO_DIRECTOR",
    "LLM_OVERRIDE_CONTINUITY_QA_GUARDIAN",
    "LLM_OVERRIDE_QA_TIEBREAKER",
)


@pytest.fixture
def repo_root() -> Path:
    """Retorna o diretório raiz do repositório."""
    return Path(__file__).resolve().parent.parent


@pytest.fixture
def clean_llm_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove variáveis de ambiente de LLM para garantir determinismo nos testes."""
    for key in _LLM_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
