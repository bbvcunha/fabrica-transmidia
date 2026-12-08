"""`Agent_Comp_Color_Director` (`#32/#33/#35` — `M7` / `D-60`): Show LUT e normalização Rec.709."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.agents.llm_factory import AgentRole, LLMSettings
from src.agents.prompts import comp_color_director as color_prompts
from src.agents.runtime import StructuredAgentRuntime, StructuredRunResult, TokenPricing
from src.domain.enums import CoQCategory
from src.finops.engine import FinOpsEngine
from src.orchestrator.state import PipelineEnvelope


class ColorGradeSpec(BaseModel):
    """Artefato `D-60` — Especificação de acabamento cromático Rec.709 e Show LUT (`D-19`)."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["D-60"] = "D-60"
    episode_id: str = Field(min_length=2)
    color_space: Literal["Rec.709"] = "Rec.709"
    show_lut_name: str = Field(default="golden_hour_rec709_v1", min_length=3)
    lut_cube_uri: str | None = None
    contrast: float = Field(default=1.03, ge=0.80, le=1.30)
    brightness: float = Field(default=0.0, ge=-0.15, le=0.15)
    saturation: float = Field(default=1.05, ge=0.80, le=1.35)
    sharpen_strength: float = Field(default=0.45, ge=0.0, le=1.0)
    optical_framing_notes: str = Field(
        default="Preservar Safe Zone 9:16 (topo 250px, base 420px) e aquecimento sutil Rec.709.",
        min_length=5,
    )


@dataclass(frozen=True, slots=True)
class CompColorOutput:
    """Saída estruturada do `AgentCompColorDirector` (`D-60` + custo FinOps)."""

    color_grade: ColorGradeSpec
    cost_usd: float = 0.0


def build_default_color_grade(
    env: PipelineEnvelope,
    *,
    show_lut_uri: str | None = None,
) -> ColorGradeSpec:
    """Gera `D-60` determinístico Rec.709 válido para execução offline / dry-run."""
    return ColorGradeSpec(
        episode_id=env.episode_input.episode_id,
        show_lut_name="golden_hour_rec709_v1",
        lut_cube_uri=show_lut_uri,
        contrast=1.03,
        brightness=0.0,
        saturation=1.05,
        sharpen_strength=0.45,
        optical_framing_notes=(
            "Upscale Lanczos 1080x1920, nitidez leve pós-upscale, normalização Rec.709 "
            "e preservação integral de metadados SynthID/C2PA."
        ),
    )


class AgentCompColorDirector:
    """Implementação real do `Agent_Comp_Color_Director` (`#32/#33/#35`) emitindo `D-60`."""

    prompt_version: str = color_prompts.PROMPT_VERSION

    def __init__(
        self,
        *,
        settings: LLMSettings | None = None,
        model: Any | None = None,
        pricing_table: dict[str, TokenPricing] | None = None,
        finops: FinOpsEngine | None = None,
        show_lut_uri: str | None = None,
        max_repair_retries: int = 2,
    ) -> None:
        self.runtime = StructuredAgentRuntime(
            AgentRole.COMP_COLOR_DIRECTOR,
            settings=settings,
            model=model,
            pricing_table=pricing_table,
            max_repair_retries=max_repair_retries,
        )
        self.finops = finops
        self.show_lut_uri = show_lut_uri
        self.last_run: StructuredRunResult[ColorGradeSpec] | None = None

    @classmethod
    def prompt_fingerprint(cls) -> str:
        """Hash SHA-256 curto do prompt versionado para `ConfigFingerprint`."""
        return color_prompts.prompt_fingerprint()

    def plan_color_grade(self, env: PipelineEnvelope) -> CompColorOutput:
        """Gera `D-60` e parâmetros de `Show LUT` / normalização cromática Rec.709."""
        ep = env.episode_input
        canon_json = (
            env.canon_ledger.model_dump_json(indent=2) if env.canon_ledger is not None else "{}"
        )
        shots_summary = [
            {
                "shot_id": s.shot_id,
                "component": s.component.value,
                "duration_sec": s.duration_sec,
                "recovery_action": s.recovery_action.value if s.recovery_action else None,
            }
            for s in env.shots
        ]
        user_prompt = color_prompts.USER_TEMPLATE.format(
            episode_id=ep.episode_id,
            ending_strategy=ep.ending_strategy.value,
            show_lut_uri=self.show_lut_uri or "none",
            canon_json=canon_json,
            shots_summary_json=json.dumps(shots_summary, ensure_ascii=False, indent=2),
        )

        def _validate_color(spec: ColorGradeSpec) -> list[str]:
            errors: list[str] = []
            if spec.episode_id != ep.episode_id:
                errors.append(
                    f"episode_id divergente: esperado {ep.episode_id!r}, "
                    f"recebido {spec.episode_id!r}."
                )
            lowered_notes = spec.optical_framing_notes.lower()
            if "remove_watermark" in lowered_notes or "remover synthid" in lowered_notes:
                errors.append("Proibido instruir remoção de watermark/SynthID/C2PA em D-60.")
            return errors

        run = self.runtime.invoke_structured(
            ColorGradeSpec,
            system_prompt=color_prompts.SYSTEM_PROMPT,
            user_prompt=user_prompt,
            validator=_validate_color,
            finops=self.finops,
            episode_id=ep.episode_id,
            media_provider_mode=ep.media_provider,
            base_coq_category=CoQCategory.FIRST_PASS,
            config_fingerprint=env.config_fingerprint,
            earned_progress_ratio=0.86,
        )
        self.last_run = run
        unrecorded_cost = 0.0 if run.recorded_in_finops else run.total_cost_usd
        return CompColorOutput(color_grade=run.parsed, cost_usd=unrecorded_cost)
