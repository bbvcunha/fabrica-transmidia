"""Testes de integridade do scaffold da Sprint 1 e guardrails de dependências."""

from __future__ import annotations

import importlib
import tomllib
from pathlib import Path

import pytest

EXPECTED_SRC_PACKAGES = [
    "src",
    "src.domain",
    "src.orchestrator",
    "src.finops",
    "src.agents",
    "src.agents.llm_factory",
    "src.providers",
    "src.engines",
    "src.validators",
    "src.notifications",
    "src.api",
]

FORBIDDEN_DEPENDENCIES = {
    "litellm",
    "n8n",
    "playwright",
    "insightface",
    "arcface",
    "mcp-for-blender",
}


@pytest.mark.smoke
@pytest.mark.parametrize("module_name", EXPECTED_SRC_PACKAGES)
def test_all_scaffold_packages_are_importable(module_name: str) -> None:
    """Todos os pacotes planejados no Doc 09 devem importar sem erro."""
    module = importlib.import_module(module_name)
    assert module is not None


@pytest.mark.smoke
def test_required_root_files_exist(repo_root: Path) -> None:
    """Arquivos obrigatórios da Sprint 1 devem existir na raiz do repositório."""
    for filename in ("AGENTS.md", "pyproject.toml", ".env.example", "README.md", ".gitignore"):
        assert (repo_root / filename).is_file(), f"Arquivo ausente: {filename}"


@pytest.mark.unit
def test_pyproject_respects_stack_and_guardrails(repo_root: Path) -> None:
    """Valida Python >=3.11,<3.13, SDKs nativos de LLM, extra anthropic e ausência de proibidos."""
    data = tomllib.loads((repo_root / "pyproject.toml").read_text(encoding="utf-8"))
    project = data["project"]

    assert project["requires-python"] == ">=3.11,<3.13"

    core_deps = [dep.lower() for dep in project["dependencies"]]
    assert any(dep.startswith("fastapi") for dep in core_deps)
    assert any(dep.startswith("pydantic>=") or dep == "pydantic" for dep in core_deps)
    assert any(dep.startswith("langgraph") for dep in core_deps)
    assert any(dep.startswith("networkx") for dep in core_deps)
    assert any(dep.startswith("google-genai") for dep in core_deps)
    assert any(dep.startswith("langchain-google-genai") for dep in core_deps)

    optional = project["optional-dependencies"]
    assert "anthropic" in optional
    assert any(dep.lower().startswith("langchain-anthropic") for dep in optional["anthropic"])

    all_deps_joined = "\n".join(
        core_deps
        + [dep.lower() for group in optional.values() for dep in group]
    )
    for forbidden in FORBIDDEN_DEPENDENCIES:
        assert forbidden not in all_deps_joined, f"Dependência proibida encontrada: {forbidden}"


@pytest.mark.unit
def test_env_example_contains_required_keys(repo_root: Path) -> None:
    """`.env.example` deve expor chaves de LLM, MediaProviderAdapter, FinOps e HITL."""
    content = (repo_root / ".env.example").read_text(encoding="utf-8")
    required_keys = (
        "LLM_BACKEND=",
        "GEMINI_API_KEY=",
        "GOOGLE_CLOUD_PROJECT=",
        "LLM_MODEL_FLASH=",
        "LLM_MODEL_PRO=",
        "ANTHROPIC_API_KEY=",
        "DEFAULT_MEDIA_PROVIDER=flow_dropzone",
        "FINOPS_BUDGET_CAP_FLOW_DROPZONE_USD=",
        "FINOPS_BUDGET_CAP_GEMINI_API_USD=",
        "TELEGRAM_BOT_TOKEN=",
        "INSTAGRAM_IG_USER_ID=",
    )
    for key in required_keys:
        assert key in content, f"Chave ausente em .env.example: {key}"
