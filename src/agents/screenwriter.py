"""`Agent_Canon_Screenwriter` (`#07` — `M2`/`T-04`): gera `D-53B`, `.fountain` (`D-08`) e `D-09`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.agents.llm_factory import AgentRole, LLMSettings
from src.agents.prompts import screenwriter as screenwriter_prompts
from src.agents.runtime import StructuredAgentRuntime, StructuredRunResult, TokenPricing
from src.domain.canon import CanonStateLedger, EpisodeChainEntry
from src.domain.enums import CoQCategory, EndingStrategy
from src.domain.retention import RetentionBlueprint
from src.finops.engine import FinOpsEngine
from src.orchestrator.nodes.common import ScreenwriterOutput
from src.orchestrator.state import PipelineEnvelope
from src.validators.g03_checks import validate_canon_referential_integrity


class RetentionLessonEntry(BaseModel):
    """Lição estruturada do `RetentionLessonsLedger` (`D-67`) retroalimentada em `M2`."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=2)
    lesson: str = Field(min_length=5)
    observed_3s_hold_rate: float | None = Field(default=None, ge=0.0, le=1.0)


class RetentionLessonsLedger(BaseModel):
    """Ledger `D-67` de lições de retenção pós-publicação (`T-32B`)."""

    model_config = ConfigDict(extra="forbid")

    program_id: str = Field(min_length=2)
    entries: list[RetentionLessonEntry] = Field(default_factory=list)


class ScreenwriterLLMResponse(BaseModel):
    """Saída estruturada do `Agent_Canon_Screenwriter` validada por Pydantic v2 + `G-03`."""

    model_config = ConfigDict(extra="forbid")

    has_real_conflict: bool = True
    conflict_rationale: str = Field(min_length=5)
    retention_blueprint: RetentionBlueprint | None = None
    fountain_script: str = Field(default="")
    proposed_episode_chain_entry: EpisodeChainEntry | None = None


class AgentCanonScreenwriter:
    """Implementação real do `Agent_Canon_Screenwriter` (`#07`) para `ScreenwriterPort`."""

    prompt_version: str = screenwriter_prompts.PROMPT_VERSION

    def __init__(
        self,
        *,
        settings: LLMSettings | None = None,
        model: Any | None = None,
        pricing_table: dict[str, TokenPricing] | None = None,
        finops: FinOpsEngine | None = None,
        default_canon_ledger: CanonStateLedger | None = None,
        lessons_ledger: RetentionLessonsLedger | None = None,
        max_repair_retries: int = 2,
    ) -> None:
        self.runtime = StructuredAgentRuntime(
            AgentRole.CANON_SCREENWRITER,
            settings=settings,
            model=model,
            pricing_table=pricing_table,
            max_repair_retries=max_repair_retries,
        )
        self.finops = finops
        self.default_canon_ledger = default_canon_ledger
        self.lessons_ledger = lessons_ledger
        self.last_run: StructuredRunResult[ScreenwriterLLMResponse] | None = None

    @classmethod
    def prompt_fingerprint(cls) -> str:
        """Hash SHA-256 curto do prompt versionado para `ConfigFingerprint`."""
        return screenwriter_prompts.prompt_fingerprint()

    def _load_source_text(self, env: PipelineEnvelope) -> str:
        raw_path = env.episode_input.source_text_path
        candidate = Path(raw_path)
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")
        return raw_path

    def _resolve_canon(self, env: PipelineEnvelope) -> CanonStateLedger:
        if env.canon_ledger is not None:
            return env.canon_ledger
        if self.default_canon_ledger is not None:
            return self.default_canon_ledger
        raise ValueError(
            "AgentCanonScreenwriter exige `env.canon_ledger` ou `default_canon_ledger` (D-09)."
        )

    def generate(self, env: PipelineEnvelope, *, attempt: int) -> ScreenwriterOutput:
        """Gera `D-53B`, `.fountain` (`D-08`) e atualização proposta para `episode_chain[]`."""
        ep = env.episode_input
        canon = self._resolve_canon(env)
        source_text = self._load_source_text(env)
        lessons_json = (
            self.lessons_ledger.model_dump_json(indent=2)
            if self.lessons_ledger is not None
            else json.dumps({"program_id": ep.program_id, "entries": []})
        )

        user_prompt = screenwriter_prompts.USER_TEMPLATE.format(
            episode_id=ep.episode_id,
            program_id=ep.program_id,
            execution_profile=ep.execution_profile.value,
            ending_strategy=ep.ending_strategy.value,
            duration_target_sec=ep.duration_target_sec,
            attempt=attempt,
            source_text=source_text,
            canon_json=canon.model_dump_json(indent=2),
            lessons_json=lessons_json,
        )

        def _validate_g03(resp: ScreenwriterLLMResponse) -> list[str]:
            if not resp.has_real_conflict:
                return []
            errors: list[str] = []
            if resp.retention_blueprint is None:
                errors.append(
                    "has_real_conflict=True exige retention_blueprint (D-53B) preenchido."
                )
                return errors
            bp = resp.retention_blueprint
            if bp.ending_strategy is not ep.ending_strategy:
                errors.append(
                    f"ending_strategy divergente: esperado {ep.ending_strategy.value}, "
                    f"recebido {bp.ending_strategy.value}."
                )
            if ep.ending_strategy is EndingStrategy.SERIAL_CLIFFHANGER and (
                not bp.micro_promise_closed_in_payoff or not bp.macro_cliffhanger_opened
            ):
                errors.append(
                    "SERIAL_CLIFFHANGER exige Fechamento Duplo "
                    "(micro_promise_closed_in_payoff e macro_cliffhanger_opened)."
                )
            if not resp.fountain_script.strip():
                errors.append("fountain_script (D-08) não pode ser vazio.")
            ref_log = validate_canon_referential_integrity(bp, canon)
            if not ref_log.pass_fail:
                errors.extend(ref_log.errors)
            return errors

        run_result = self.runtime.invoke_structured(
            ScreenwriterLLMResponse,
            system_prompt=screenwriter_prompts.SYSTEM_PROMPT,
            user_prompt=user_prompt,
            validator=_validate_g03,
            finops=self.finops,
            episode_id=ep.episode_id,
            media_provider_mode=ep.media_provider,
            base_coq_category=CoQCategory.FIRST_PASS if attempt == 1 else CoQCategory.REWORK,
            config_fingerprint=env.config_fingerprint,
            earned_progress_ratio=0.20,
        )
        self.last_run = run_result
        parsed = run_result.parsed

        updated_canon = canon.model_copy(deep=True)
        if parsed.proposed_episode_chain_entry is not None:
            existing_ids = {entry.ep_id for entry in updated_canon.episode_chain}
            if parsed.proposed_episode_chain_entry.ep_id not in existing_ids:
                updated_canon.episode_chain.append(parsed.proposed_episode_chain_entry)

        # Se FinOps já recebeu as transações diretamente no runtime, evita dupla cobrança no nó M2
        reported_cost = 0.0 if run_result.recorded_in_finops else run_result.total_cost_usd
        return ScreenwriterOutput(
            canon_ledger=updated_canon,
            retention_blueprint=parsed.retention_blueprint if parsed.has_real_conflict else None,
            fountain_script=parsed.fountain_script,
            has_real_conflict=parsed.has_real_conflict,
            cost_usd=reported_cost,
        )
