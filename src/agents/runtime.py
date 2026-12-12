"""Runtime base dos agentes cognitivos: structured output, self-repair (máx. 2x) e FinOps."""

from __future__ import annotations

import base64
import mimetypes
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Generic, TypeVar

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from src.agents.llm_factory import (
    AgentRole,
    LLMProvider,
    LLMSettings,
    RoleModelSpec,
    create_chat_model,
    resolve_role_spec,
)
from src.domain.enums import CoQCategory, MediaProviderMode
from src.domain.governance import ConfigFingerprint
from src.finops.engine import FinOpsEngine

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True, slots=True)
class TokenPricing:
    """Tarifas por 1 milhão de tokens (USD) — tabela configurável 2026/2027."""

    input_per_1m_usd: float
    output_per_1m_usd: float


DEFAULT_LLM_PRICING_USD_PER_1M: dict[str, TokenPricing] = {
    "gemini-3.5-flash-lite": TokenPricing(input_per_1m_usd=0.10, output_per_1m_usd=0.40),
    "gemini-3.8-flash": TokenPricing(input_per_1m_usd=0.35, output_per_1m_usd=2.80),
    "gemini-4-hydrogen": TokenPricing(input_per_1m_usd=1.50, output_per_1m_usd=7.50),
    "gemini-4-neon": TokenPricing(input_per_1m_usd=2.50, output_per_1m_usd=12.50),
    "gemini-4-carbon": TokenPricing(input_per_1m_usd=3.50, output_per_1m_usd=17.50),
    "gemini-2.5-flash": TokenPricing(input_per_1m_usd=0.30, output_per_1m_usd=2.50),
    "gemini-2.5-pro": TokenPricing(input_per_1m_usd=1.25, output_per_1m_usd=10.00),
    "claude-sonnet-4-20250514": TokenPricing(input_per_1m_usd=3.00, output_per_1m_usd=15.00),
    "claude-3-7-sonnet-latest": TokenPricing(input_per_1m_usd=3.00, output_per_1m_usd=15.00),
}

_FALLBACK_PRICING = TokenPricing(input_per_1m_usd=1.00, output_per_1m_usd=5.00)


def resolve_token_pricing(
    model_id: str,
    pricing_table: dict[str, TokenPricing] | None = None,
) -> TokenPricing:
    """Resolve tarifas por `model_id` (match exato ou por prefixo de família)."""
    table = pricing_table if pricing_table is not None else DEFAULT_LLM_PRICING_USD_PER_1M
    norm = model_id.strip().lower()
    if norm in table:
        return table[norm]
    for key, price in table.items():
        if norm.startswith(key.lower()) or key.lower() in norm:
            return price
    return _FALLBACK_PRICING


def estimate_llm_cost_usd(
    model_id: str,
    input_tokens: int,
    output_tokens: int,
    *,
    pricing_table: dict[str, TokenPricing] | None = None,
) -> float:
    """Calcula custo estimado em USD a partir de `input_tokens` e `output_tokens`."""
    price = resolve_token_pricing(model_id, pricing_table)
    in_tok = max(0, int(input_tokens))
    out_tok = max(0, int(output_tokens))
    cost = (in_tok / 1_000_000.0) * price.input_per_1m_usd + (
        out_tok / 1_000_000.0
    ) * price.output_per_1m_usd
    return round(cost, 6)


def extract_token_usage(raw_message: Any) -> tuple[int, int]:
    """Extrai `(input_tokens, output_tokens)` de `usage_metadata` ou `response_metadata`."""
    if raw_message is None:
        return 0, 0

    usage: Any = None
    if isinstance(raw_message, dict):
        usage = raw_message.get("usage_metadata") or raw_message.get("token_usage")
    else:
        usage = getattr(raw_message, "usage_metadata", None)
        if usage is None:
            resp_meta = getattr(raw_message, "response_metadata", None)
            if isinstance(resp_meta, dict):
                usage = resp_meta.get("usage_metadata") or resp_meta.get("token_usage")

    if not isinstance(usage, dict):
        return 0, 0

    in_tokens = int(
        usage.get("input_tokens")
        or usage.get("prompt_tokens")
        or usage.get("prompt_token_count")
        or 0
    )
    out_tokens = int(
        usage.get("output_tokens")
        or usage.get("completion_tokens")
        or usage.get("candidates_token_count")
        or 0
    )
    return max(0, in_tokens), max(0, out_tokens)


_SUPPORTED_IMAGE_MIME_TYPES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def build_multimodal_image_blocks(
    image_paths: Sequence[str | Path] | None,
) -> list[dict[str, Any]]:
    """Converte arquivos de imagem existentes em disco em blocos `image_url` data URI base64."""
    if not image_paths:
        return []
    blocks: list[dict[str, Any]] = []
    seen: set[Path] = set()
    for raw_path in image_paths:
        if not raw_path:
            continue
        candidate = Path(raw_path)
        if not candidate.is_file():
            continue
        suffix = candidate.suffix.lower()
        mime = _SUPPORTED_IMAGE_MIME_TYPES.get(suffix)
        if mime is None:
            guessed, _ = mimetypes.guess_type(str(candidate))
            if not guessed or not guessed.startswith("image/"):
                continue
            mime = guessed
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        encoded = base64.b64encode(resolved.read_bytes()).decode("ascii")
        blocks.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{encoded}"},
            }
        )
    return blocks


class AgentValidationError(RuntimeError):
    """Disparada quando o agente esgota todos os retries de self-repair sem saída válida."""

    def __init__(
        self,
        role: AgentRole,
        attempts: int,
        errors_history: list[list[str]],
    ) -> None:
        self.role = role
        self.attempts = attempts
        self.errors_history = errors_history
        last = "; ".join(errors_history[-1]) if errors_history else "erro desconhecido"
        super().__init__(
            f"Agente {role.value} falhou após {attempts} tentativas de self-repair: {last}"
        )


@dataclass(frozen=True, slots=True)
class StructuredRunResult(Generic[T]):
    """Resultado completo de uma execução estruturada com telemetria de tokens e FinOps."""

    parsed: T
    attempts: int
    total_input_tokens: int
    total_output_tokens: int
    total_cost_usd: float
    first_pass_cost_usd: float
    rework_cost_usd: float
    model_id: str
    provider: str
    repair_errors_history: list[list[str]] = field(default_factory=list)
    recorded_in_finops: bool = False


class StructuredAgentRuntime:
    """Executor padronizado de agentes cognitivos sobre `llm_factory` + self-repair + FinOps."""

    def __init__(
        self,
        role: AgentRole,
        *,
        settings: LLMSettings | None = None,
        model: Any | None = None,
        provider_override: LLMProvider | None = None,
        model_override: str | None = None,
        pricing_table: dict[str, TokenPricing] | None = None,
        max_repair_retries: int = 2,
    ) -> None:
        if max_repair_retries < 0 or max_repair_retries > 2:
            raise ValueError("max_repair_retries deve estar entre 0 e 2 (limite duro v2.0).")
        self.role = role
        self.settings = settings
        self._explicit_model = model
        self._provider_override = provider_override
        self._model_override = model_override
        self.pricing_table = pricing_table
        self.max_repair_retries = max_repair_retries
        self._spec: RoleModelSpec = resolve_role_spec(
            role,
            settings,
            provider_override=provider_override,
            model_override=model_override,
        )

    @property
    def spec(self) -> RoleModelSpec:
        """Especificação de modelo resolvida para este papel."""
        return self._spec

    def _get_model(self) -> Any:
        if self._explicit_model is not None:
            return self._explicit_model
        return create_chat_model(
            self.role,
            self.settings,
            provider_override=self._provider_override,
            model_override=self._model_override,
        )

    def _build_structured_runnable(self, model: Any, schema: type[T]) -> Any:
        try:
            return model.with_structured_output(schema, include_raw=True)
        except TypeError:
            return model.with_structured_output(schema)

    def _unpack_structured_response(
        self,
        response: Any,
        schema: type[T],
    ) -> tuple[T | None, Any, list[str]]:
        """Normaliza retorno de `with_structured_output` (com ou sem `include_raw=True`)."""
        if isinstance(response, dict) and {"raw", "parsed", "parsing_error"}.issubset(
            response.keys()
        ):
            raw_msg = response["raw"]
            parsing_error = response["parsing_error"]
            parsed_obj = response["parsed"]
            if parsing_error is not None:
                return None, raw_msg, [f"Erro de parsing/Pydantic: {parsing_error}"]
            if parsed_obj is None:
                return None, raw_msg, ["Resposta estruturada retornou parsed=None."]
            if isinstance(parsed_obj, schema):
                return parsed_obj, raw_msg, []
            try:
                return schema.model_validate(parsed_obj), raw_msg, []
            except ValidationError as exc:
                return None, raw_msg, _format_validation_errors(exc)

        if isinstance(response, schema):
            return response, response, []

        if isinstance(response, dict):
            try:
                return schema.model_validate(response), response, []
            except ValidationError as exc:
                return None, response, _format_validation_errors(exc)

        return None, response, [f"Tipo de retorno inesperado do modelo: {type(response).__name__}"]

    def invoke_structured(
        self,
        schema: type[T],
        *,
        system_prompt: str,
        user_prompt: str,
        image_paths: Sequence[str | Path] | None = None,
        validator: Callable[[T], list[str]] | None = None,
        finops: FinOpsEngine | None = None,
        episode_id: str | None = None,
        media_provider_mode: MediaProviderMode = MediaProviderMode.FLOW_DROPZONE,
        shot_id: str | None = None,
        base_coq_category: CoQCategory = CoQCategory.FIRST_PASS,
        config_fingerprint: ConfigFingerprint | None = None,
        earned_progress_ratio: float = 0.25,
    ) -> StructuredRunResult[T]:
        """Executa LLM com structured output, self-repair dirigido (máx. 2 retries) e FinOps."""
        model = self._get_model()
        runnable = self._build_structured_runnable(model, schema)
        image_blocks = build_multimodal_image_blocks(image_paths)

        total_in = 0
        total_out = 0
        first_pass_cost = 0.0
        rework_cost = 0.0
        errors_history: list[list[str]] = []
        recorded_any = False

        current_user_prompt = user_prompt
        max_attempts = 1 + self.max_repair_retries

        for attempt in range(1, max_attempts + 1):
            human_content: str | list[str | dict[Any, Any]] = (
                [{"type": "text", "text": current_user_prompt}, *image_blocks]
                if image_blocks
                else current_user_prompt
            )
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=human_content),
            ]
            raw_msg: Any = None
            parsed: T | None = None
            attempt_errors: list[str] = []

            try:
                raw_response = runnable.invoke(messages)
                parsed, raw_msg, attempt_errors = self._unpack_structured_response(
                    raw_response, schema
                )
            except ValidationError as exc:
                attempt_errors = _format_validation_errors(exc)

            in_tok, out_tok = extract_token_usage(raw_msg)
            total_in += in_tok
            total_out += out_tok
            attempt_cost = estimate_llm_cost_usd(
                self._spec.model_id,
                in_tok,
                out_tok,
                pricing_table=self.pricing_table,
            )

            coq_cat = base_coq_category if attempt == 1 else CoQCategory.REWORK
            if attempt == 1:
                first_pass_cost = round(first_pass_cost + attempt_cost, 6)
            else:
                rework_cost = round(rework_cost + attempt_cost, 6)

            if finops is not None and episode_id is not None and attempt_cost > 0.0:
                finops.record_spend(
                    episode_id=episode_id,
                    mode=media_provider_mode,
                    cost_usd=attempt_cost,
                    coq_category=coq_cat,
                    provider=self._spec.provider.value,
                    model_id=self._spec.model_id,
                    shot_id=shot_id,
                    earned_progress_ratio=earned_progress_ratio,
                    config_fingerprint=config_fingerprint,
                )
                recorded_any = True

            if parsed is not None and not attempt_errors and validator is not None:
                attempt_errors = [err for err in validator(parsed) if err.strip()]

            if parsed is not None and not attempt_errors:
                return StructuredRunResult(
                    parsed=parsed,
                    attempts=attempt,
                    total_input_tokens=total_in,
                    total_output_tokens=total_out,
                    total_cost_usd=round(first_pass_cost + rework_cost, 6),
                    first_pass_cost_usd=first_pass_cost,
                    rework_cost_usd=rework_cost,
                    model_id=self._spec.model_id,
                    provider=self._spec.provider.value,
                    repair_errors_history=errors_history,
                    recorded_in_finops=recorded_any,
                )

            errors_history.append(attempt_errors)
            error_bullets = "\n".join(f"- {err}" for err in attempt_errors)
            current_user_prompt = (
                f"{user_prompt}\n\n"
                f"=== CORREÇÃO DIRIGIDA OBRIGATÓRIA (Tentativa {attempt + 1}/{max_attempts}) ===\n"
                "Sua resposta anterior falhou na validação Pydantic / G-03 com os erros exatos:\n"
                f"{error_bullets}\n"
                "Corrija TODOS os pontos acima e retorne o JSON válido no schema exato."
            )

        raise AgentValidationError(self.role, max_attempts, errors_history)


def _format_validation_errors(exc: ValidationError) -> list[str]:
    formatted: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", ()))
        msg = str(err.get("msg", "erro de validação"))
        formatted.append(f"{loc}: {msg}" if loc else msg)
    return formatted or [str(exc)]
