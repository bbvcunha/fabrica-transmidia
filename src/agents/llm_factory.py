"""Factory tipada de LLMs por papel de agente sobre SDKs nativos (`google-genai` / `LangGraph`).

Suporta:
- Google Gemini API (`LLM_BACKEND=gemini_api`) e Vertex AI (`LLM_BACKEND=vertex_ai`) via
  `langchain-google-genai` e `google-genai`.
- Roteamento padrão por tier: Gemini Flash para JSON/orquestração/QA primário e Gemini Pro
  para roteiro, direção criativa e crítica.
- Desempate opcional via Anthropic (`uv sync --extra anthropic`) para QA (`M5`) ou testes
  comparativos de roteiro, sem acoplamento a proxies terceiros.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from importlib import import_module
from typing import Any

from google import genai
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class AgentRole(StrEnum):
    """Papéis cognitivos da Camada 2 (Doc 09) + desempate opcional de QA (`M5`)."""

    SHOWRUNNER_CRITIC = "showrunner_critic"
    CANON_SCREENWRITER = "canon_screenwriter"
    VISUAL_DIRECTOR = "visual_director"
    TECH_ARCHITECT_3D = "tech_architect_3d"
    COMP_COLOR_DIRECTOR = "comp_color_director"
    AUDIO_DIRECTOR = "audio_director"
    CONTINUITY_QA_GUARDIAN = "continuity_qa_guardian"
    QA_TIEBREAKER = "qa_tiebreaker"


class LLMProvider(StrEnum):
    """Provedores suportados nativamente pela factory."""

    GOOGLE_GENAI = "google_genai"
    ANTHROPIC = "anthropic"


class GoogleBackend(StrEnum):
    """Backend de execução dos modelos Google Gemini."""

    GEMINI_API = "gemini_api"
    VERTEX_AI = "vertex_ai"


class ModelTier(StrEnum):
    """Tier padrão de capacidade/custo por papel de agente."""

    FLASH = "flash"
    PRO = "pro"


@dataclass(frozen=True, slots=True)
class _RoleDefaults:
    tier: ModelTier
    temperature: float
    max_output_tokens: int


_ROLE_DEFAULTS: dict[AgentRole, _RoleDefaults] = {
    AgentRole.SHOWRUNNER_CRITIC: _RoleDefaults(
        tier=ModelTier.PRO, temperature=0.2, max_output_tokens=4096
    ),
    AgentRole.CANON_SCREENWRITER: _RoleDefaults(
        tier=ModelTier.PRO, temperature=0.6, max_output_tokens=8192
    ),
    AgentRole.VISUAL_DIRECTOR: _RoleDefaults(
        tier=ModelTier.PRO, temperature=0.4, max_output_tokens=8192
    ),
    AgentRole.TECH_ARCHITECT_3D: _RoleDefaults(
        tier=ModelTier.FLASH, temperature=0.1, max_output_tokens=4096
    ),
    AgentRole.COMP_COLOR_DIRECTOR: _RoleDefaults(
        tier=ModelTier.FLASH, temperature=0.1, max_output_tokens=4096
    ),
    AgentRole.AUDIO_DIRECTOR: _RoleDefaults(
        tier=ModelTier.FLASH, temperature=0.2, max_output_tokens=4096
    ),
    AgentRole.CONTINUITY_QA_GUARDIAN: _RoleDefaults(
        tier=ModelTier.FLASH, temperature=0.0, max_output_tokens=4096
    ),
    AgentRole.QA_TIEBREAKER: _RoleDefaults(
        tier=ModelTier.PRO, temperature=0.0, max_output_tokens=4096
    ),
}


class LLMSettings(BaseSettings):
    """Configuração tipada de LLMs carregada de variáveis de ambiente / `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    llm_backend: GoogleBackend = Field(default=GoogleBackend.GEMINI_API)
    gemini_api_key: SecretStr | None = Field(default=None)
    google_cloud_project: str | None = Field(default=None)
    google_cloud_location: str = Field(default="us-central1")

    llm_model_flash: str = Field(default="gemini-3.5-flash-lite")
    llm_model_pro: str = Field(default="gemini-4-hydrogen")

    anthropic_api_key: SecretStr | None = Field(default=None)
    anthropic_model_qa_tiebreaker: str = Field(default="claude-sonnet-4-20250514")

    llm_override_showrunner_critic: str | None = Field(default=None)
    llm_override_canon_screenwriter: str | None = Field(default=None)
    llm_override_visual_director: str | None = Field(default=None)
    llm_override_tech_architect_3d: str | None = Field(default=None)
    llm_override_comp_color_director: str | None = Field(default=None)
    llm_override_audio_director: str | None = Field(default=None)
    llm_override_continuity_qa_guardian: str | None = Field(default=None)
    llm_override_qa_tiebreaker: str | None = Field(default=None)

    def role_override(self, role: AgentRole) -> str | None:
        """Retorna override explícito do `.env` para o papel informado, se definido."""
        raw: str | None = getattr(self, f"llm_override_{role.value}", None)
        if raw is None:
            return None
        cleaned = raw.strip()
        return cleaned or None


@dataclass(frozen=True, slots=True)
class RoleModelSpec:
    """Especificação resolvida de modelo para instanciação e registro em `config_fingerprint`."""

    role: AgentRole
    provider: LLMProvider
    model_id: str
    backend: GoogleBackend | None
    temperature: float
    max_output_tokens: int
    max_retries: int = 2


def _parse_model_override(raw: str) -> tuple[LLMProvider | None, str]:
    """Interpreta override no formato `<modelo>`, `google:<modelo>` ou `anthropic:<modelo>`."""
    if ":" not in raw:
        return None, raw
    prefix, model_name = raw.split(":", 1)
    normalized_prefix = prefix.strip().lower()
    cleaned_model = model_name.strip()
    if not cleaned_model:
        raise ValueError(f"Override de modelo inválido (nome vazio): {raw!r}")
    if normalized_prefix in {"google", "google_genai", "gemini"}:
        return LLMProvider.GOOGLE_GENAI, cleaned_model
    if normalized_prefix in {"anthropic", "claude"}:
        return LLMProvider.ANTHROPIC, cleaned_model
    raise ValueError(
        f"Prefixo de provedor não suportado em override {raw!r}. "
        "Use 'google:<modelo>' ou 'anthropic:<modelo>'."
    )


def resolve_role_spec(
    role: AgentRole,
    settings: LLMSettings | None = None,
    *,
    provider_override: LLMProvider | None = None,
    model_override: str | None = None,
    temperature: float | None = None,
    max_output_tokens: int | None = None,
    max_retries: int = 2,
) -> RoleModelSpec:
    """Resolve provedor, backend, modelo e hiperparâmetros para um papel de agente."""
    cfg = settings if settings is not None else LLMSettings()
    defaults = _ROLE_DEFAULTS[role]

    resolved_provider = LLMProvider.GOOGLE_GENAI
    resolved_model = (
        cfg.llm_model_flash if defaults.tier is ModelTier.FLASH else cfg.llm_model_pro
    )

    env_override = cfg.role_override(role)
    if env_override is not None:
        parsed_provider, parsed_model = _parse_model_override(env_override)
        if parsed_provider is not None:
            resolved_provider = parsed_provider
        resolved_model = parsed_model

    if provider_override is not None:
        resolved_provider = provider_override
        env_is_anthropic = env_override is not None and env_override.lower().startswith(
            ("anthropic:", "claude:")
        )
        if (
            provider_override is LLMProvider.ANTHROPIC
            and model_override is None
            and not env_is_anthropic
        ):
            resolved_model = cfg.anthropic_model_qa_tiebreaker

    if model_override is not None:
        parsed_provider, parsed_model = _parse_model_override(model_override.strip())
        if parsed_provider is not None and provider_override is None:
            resolved_provider = parsed_provider
        resolved_model = parsed_model

    resolved_backend: GoogleBackend | None = (
        cfg.llm_backend if resolved_provider is LLMProvider.GOOGLE_GENAI else None
    )

    return RoleModelSpec(
        role=role,
        provider=resolved_provider,
        model_id=resolved_model,
        backend=resolved_backend,
        temperature=defaults.temperature if temperature is None else temperature,
        max_output_tokens=(
            defaults.max_output_tokens if max_output_tokens is None else max_output_tokens
        ),
        max_retries=max_retries,
    )


def _validate_google_credentials(cfg: LLMSettings) -> None:
    if cfg.llm_backend is GoogleBackend.GEMINI_API:
        if cfg.gemini_api_key is None or not cfg.gemini_api_key.get_secret_value().strip():
            raise ValueError(
                "GEMINI_API_KEY é obrigatória quando LLM_BACKEND=gemini_api."
            )
    elif cfg.llm_backend is GoogleBackend.VERTEX_AI and (
        not cfg.google_cloud_project or not cfg.google_cloud_project.strip()
    ):
        raise ValueError(
            "GOOGLE_CLOUD_PROJECT é obrigatório quando LLM_BACKEND=vertex_ai."
        )


def create_chat_model(
    role: AgentRole,
    settings: LLMSettings | None = None,
    *,
    provider_override: LLMProvider | None = None,
    model_override: str | None = None,
    temperature: float | None = None,
    max_output_tokens: int | None = None,
    max_retries: int = 2,
    timeout: float | None = 60.0,
) -> BaseChatModel:
    """Instancia `BaseChatModel` compatível com LangGraph para o papel de agente informado."""
    cfg = settings if settings is not None else LLMSettings()
    spec = resolve_role_spec(
        role,
        cfg,
        provider_override=provider_override,
        model_override=model_override,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        max_retries=max_retries,
    )

    if spec.provider is LLMProvider.GOOGLE_GENAI:
        _validate_google_credentials(cfg)
        kwargs: dict[str, Any] = {
            "model": spec.model_id,
            "temperature": spec.temperature,
            "max_output_tokens": spec.max_output_tokens,
            "max_retries": spec.max_retries,
            "timeout": timeout,
        }
        if cfg.llm_backend is GoogleBackend.GEMINI_API:
            assert cfg.gemini_api_key is not None
            kwargs["api_key"] = cfg.gemini_api_key
        else:
            kwargs["vertexai"] = True
            kwargs["project"] = cfg.google_cloud_project
            kwargs["location"] = cfg.google_cloud_location
        return ChatGoogleGenerativeAI(**kwargs)

    if spec.provider is LLMProvider.ANTHROPIC:
        if cfg.anthropic_api_key is None or not cfg.anthropic_api_key.get_secret_value().strip():
            raise ValueError(
                "ANTHROPIC_API_KEY é obrigatória para instanciar modelos Anthropic."
            )
        try:
            anthropic_mod = import_module("langchain_anthropic")
        except ImportError as exc:
            raise ImportError(
                "Dependência opcional 'langchain-anthropic' não instalada. "
                "Instale com: uv sync --extra anthropic"
            ) from exc

        chat_anthropic_cls = anthropic_mod.ChatAnthropic
        model: BaseChatModel = chat_anthropic_cls(
            model=spec.model_id,
            api_key=cfg.anthropic_api_key,
            temperature=spec.temperature,
            max_tokens=spec.max_output_tokens,
            max_retries=spec.max_retries,
            timeout=timeout,
        )
        return model

    raise ValueError(f"Provedor de LLM não suportado: {spec.provider!r}")


def create_genai_client(
    settings: LLMSettings | None = None,
    *,
    api_version: str | None = None,
    http_timeout_ms: int | None = None,
) -> genai.Client:
    """Instancia cliente nativo `google.genai.Client` alinhado a `LLM_BACKEND`."""
    cfg = settings if settings is not None else LLMSettings()
    _validate_google_credentials(cfg)

    http_options: dict[str, Any] = {}
    if api_version:
        http_options["api_version"] = api_version
    if http_timeout_ms is not None:
        if http_timeout_ms <= 0:
            raise ValueError(f"http_timeout_ms deve ser > 0 (recebido {http_timeout_ms}).")
        http_options["timeout"] = http_timeout_ms

    extra_kwargs: dict[str, Any] = {"http_options": http_options} if http_options else {}

    if cfg.llm_backend is GoogleBackend.GEMINI_API:
        assert cfg.gemini_api_key is not None
        return genai.Client(api_key=cfg.gemini_api_key.get_secret_value(), **extra_kwargs)

    return genai.Client(
        vertexai=True,
        project=cfg.google_cloud_project,
        location=cfg.google_cloud_location,
        **extra_kwargs,
    )
