"""`Agent_Continuity_QA_Guardian` (`#34` — `M5`/`T-25`): rubrica 7 atributos + tie-breaker."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.agents.llm_factory import AgentRole, LLMProvider, LLMSettings
from src.agents.prompts import continuity_qa as qa_prompts
from src.agents.runtime import StructuredAgentRuntime, StructuredRunResult, TokenPricing
from src.domain.enums import CoQCategory, ShotRecoveryAction
from src.finops.engine import FinOpsEngine
from src.orchestrator.nodes.common import MAX_REGENERATE_PER_SHOT, QAEvaluation
from src.orchestrator.state import PipelineEnvelope, ShotState

QA_PASS_THRESHOLD = 0.85
QA_TIEBREAKER_CONFIDENCE_THRESHOLD = 0.75
MAX_RUBRIC_POINTS = 14


class AttributeRubricScores(BaseModel):
    """Rubrica estruturada 0/1/2 dos 7 atributos críticos de `Docs/09` Seção 4."""

    model_config = ConfigDict(extra="forbid")

    facial_identity_hair: Literal[0, 1, 2]
    wardrobe_buttons: Literal[0, 1, 2]
    height_proportion_dupla: Literal[0, 1, 2]
    stove_kitchen_set_plates: Literal[0, 1, 2]
    prop_kit_hero_dish: Literal[0, 1, 2]
    hands_fingers_utensil: Literal[0, 1, 2]
    no_text_no_photorealism_drift: Literal[0, 1, 2]

    @property
    def total_points(self) -> int:
        return (
            self.facial_identity_hair
            + self.wardrobe_buttons
            + self.height_proportion_dupla
            + self.stove_kitchen_set_plates
            + self.prop_kit_hero_dish
            + self.hands_fingers_utensil
            + self.no_text_no_photorealism_drift
        )

    @property
    def normalized_score(self) -> float:
        return round(self.total_points / float(MAX_RUBRIC_POINTS), 4)

    @property
    def has_critical_zero(self) -> bool:
        return 0 in (
            self.facial_identity_hair,
            self.wardrobe_buttons,
            self.height_proportion_dupla,
            self.stove_kitchen_set_plates,
            self.prop_kit_hero_dish,
            self.hands_fingers_utensil,
            self.no_text_no_photorealism_drift,
        )

    @property
    def passed(self) -> bool:
        """Regra de aceite: nenhum atributo crítico = 0 e pontuação total >= 85%."""
        return not self.has_critical_zero and self.normalized_score >= QA_PASS_THRESHOLD


class ContinuityQALLMResponse(BaseModel):
    """Resposta estruturada do VLM de QA (primário ou tie-breaker)."""

    model_config = ConfigDict(extra="forbid")

    rubric: AttributeRubricScores
    confidence: float = Field(ge=0.0, le=1.0)
    tail_only_defect: bool = False
    error_code: str | None = None
    corrective_instruction: str = Field(
        default="Corrigir continuidade preservando cânone 3D.",
        min_length=5,
    )
    recommended_action: ShotRecoveryAction = ShotRecoveryAction.APPROVE


@dataclass(frozen=True, slots=True)
class QADetailedResult:
    """Resultado completo do QA incluindo rubrica, confiança e uso de `QA_TIEBREAKER`."""

    evaluation: QAEvaluation
    rubric: AttributeRubricScores
    confidence: float
    tiebreaker_used: bool
    recommended_action: ShotRecoveryAction


def decide_recovery_action(
    *,
    rubric: AttributeRubricScores,
    shot: ShotState,
    tail_only_defect: bool,
    supports_conversational_edit: bool = False,
) -> ShotRecoveryAction:
    """Decide deterministicamente o degrau da escada de recuperação de `Docs/09` Seção 4."""
    if rubric.passed:
        return ShotRecoveryAction.APPROVE
    if tail_only_defect and not shot.trim_tail_applied and (shot.duration_sec - 1.0) >= 2.0:
        return ShotRecoveryAction.TRIM_TAIL
    if (
        supports_conversational_edit
        and not shot.conversational_edit_used
        and bool(shot.interaction_id)
    ):
        return ShotRecoveryAction.CONVERSATIONAL_EDIT
    if shot.regenerate_attempts < MAX_REGENERATE_PER_SHOT:
        return ShotRecoveryAction.REGENERATE
    return ShotRecoveryAction.FALLBACK_25D


class AgentContinuityQAGuardian:
    """Implementação real do `Agent_Continuity_QA_Guardian` (`#34` isolado) para `M5`."""

    prompt_version: str = qa_prompts.PROMPT_VERSION

    def __init__(
        self,
        *,
        settings: LLMSettings | None = None,
        model: Any | None = None,
        tiebreaker_model: Any | None = None,
        enable_tiebreaker: bool = True,
        supports_conversational_edit: bool = False,
        pricing_table: dict[str, TokenPricing] | None = None,
        finops: FinOpsEngine | None = None,
        max_repair_retries: int = 2,
    ) -> None:
        self.runtime = StructuredAgentRuntime(
            AgentRole.CONTINUITY_QA_GUARDIAN,
            settings=settings,
            model=model,
            pricing_table=pricing_table,
            max_repair_retries=max_repair_retries,
        )
        self.settings = settings
        self._tiebreaker_model = tiebreaker_model
        self.enable_tiebreaker = enable_tiebreaker
        self.supports_conversational_edit = supports_conversational_edit
        self.pricing_table = pricing_table
        self.finops = finops
        self.max_repair_retries = max_repair_retries
        self.last_primary_run: StructuredRunResult[ContinuityQALLMResponse] | None = None
        self.last_tiebreaker_run: StructuredRunResult[ContinuityQALLMResponse] | None = None
        self.last_detailed: QADetailedResult | None = None

    @classmethod
    def prompt_fingerprint(cls) -> str:
        """Hash SHA-256 curto do prompt versionado para `ConfigFingerprint`."""
        return qa_prompts.prompt_fingerprint()

    def _build_tiebreaker_runtime(self) -> StructuredAgentRuntime | None:
        if not self.enable_tiebreaker:
            return None
        if self._tiebreaker_model is not None:
            return StructuredAgentRuntime(
                AgentRole.QA_TIEBREAKER,
                settings=self.settings,
                model=self._tiebreaker_model,
                provider_override=LLMProvider.ANTHROPIC,
                pricing_table=self.pricing_table,
                max_repair_retries=self.max_repair_retries,
            )
        # Só instancia tie-breaker live se ANTHROPIC_API_KEY estiver configurada
        cfg = self.settings if self.settings is not None else LLMSettings()
        if cfg.anthropic_api_key is None or not cfg.anthropic_api_key.get_secret_value().strip():
            return None
        return StructuredAgentRuntime(
            AgentRole.QA_TIEBREAKER,
            settings=cfg,
            provider_override=LLMProvider.ANTHROPIC,
            pricing_table=self.pricing_table,
            max_repair_retries=self.max_repair_retries,
        )

    def _collect_visual_evidence_paths(
        self,
        shot: ShotState,
        env: PipelineEnvelope,
        *,
        frames_metadata: list[dict[str, Any]] | None = None,
        frame_image_paths: Sequence[str | Path] | None = None,
    ) -> list[str]:
        """Reúne caminhos de frames do plano e folhas canônicas (`D-09`) para envio multimodal."""
        candidates: list[str] = []
        if frame_image_paths:
            candidates.extend(str(p) for p in frame_image_paths if p)
        if frames_metadata:
            for meta in frames_metadata:
                for key in ("path", "frame_path", "uri", "image_path"):
                    val = meta.get(key)
                    if isinstance(val, str) and val.strip():
                        candidates.append(val.strip())
        if shot.keyframe_uri:
            candidates.append(shot.keyframe_uri)
        if shot.asset_path:
            candidates.append(shot.asset_path)
        candidates.extend(ref for ref in shot.reference_uris if ref)

        if env.canon_ledger is not None:
            ledger = env.canon_ledger
            candidates.append(ledger.dupla_height_sheet.reference_image_uri)
            candidates.append(ledger.prop_kit.sheet_uri)
            candidates.extend(plate.empty_plate_uri for plate in ledger.set_plates)
            candidates.extend(dish.anchor_image_uri for dish in ledger.hero_dishes)
            candidates.extend(hand.reference_image_uri for hand in ledger.hands_sheets)
            candidates.extend(item.reference_uri for item in ledger.prop_kit.items)
        return candidates

    def evaluate_shot_detailed(
        self,
        shot: ShotState,
        env: PipelineEnvelope,
        *,
        frames_metadata: list[dict[str, Any]] | None = None,
        frame_image_paths: Sequence[str | Path] | None = None,
    ) -> QADetailedResult:
        """Avalia o plano na rubrica 0/1/2, anexa imagens reais base64 e aciona tie-breaker."""
        ep = env.episode_input
        canon_json = (
            env.canon_ledger.model_dump_json(indent=2) if env.canon_ledger is not None else "{}"
        )
        visual_paths = self._collect_visual_evidence_paths(
            shot,
            env,
            frames_metadata=frames_metadata,
            frame_image_paths=frame_image_paths,
        )
        user_prompt = qa_prompts.USER_TEMPLATE.format(
            episode_id=ep.episode_id,
            shot_id=shot.shot_id,
            duration_sec=shot.duration_sec,
            attempt=shot.attempt,
            regenerate_attempts=shot.regenerate_attempts,
            supports_conversational_edit=self.supports_conversational_edit,
            asset_path=shot.asset_path or "",
            keyframe_uri=shot.keyframe_uri or "",
            frames_metadata_json=json.dumps(frames_metadata or [], ensure_ascii=False),
            shot_prompt=shot.prompt,
            canon_json=canon_json,
        )

        primary_run = self.runtime.invoke_structured(
            ContinuityQALLMResponse,
            system_prompt=qa_prompts.SYSTEM_PROMPT,
            user_prompt=user_prompt,
            image_paths=visual_paths,
            finops=self.finops,
            episode_id=ep.episode_id,
            media_provider_mode=ep.media_provider,
            shot_id=shot.shot_id,
            base_coq_category=CoQCategory.APPRAISAL_QA,
            config_fingerprint=env.config_fingerprint,
            earned_progress_ratio=0.70,
        )
        self.last_primary_run = primary_run
        self.last_tiebreaker_run = None

        chosen = primary_run.parsed
        total_unrecorded_cost = (
            0.0 if primary_run.recorded_in_finops else primary_run.total_cost_usd
        )
        tiebreaker_used = False

        if primary_run.parsed.confidence < QA_TIEBREAKER_CONFIDENCE_THRESHOLD:
            tb_runtime = self._build_tiebreaker_runtime()
            if tb_runtime is not None:
                tb_prompt = (
                    f"{user_prompt}\n\n"
                    "=== DESEMPATE QA_TIEBREAKER (Baixa Confiança Primária) ===\n"
                    f"Avaliação primária (confidence={primary_run.parsed.confidence:.2f}):\n"
                    f"{primary_run.parsed.model_dump_json(indent=2)}\n"
                    "Reavalie independentemente os 7 atributos e emita o veredicto final."
                )
                tb_run = tb_runtime.invoke_structured(
                    ContinuityQALLMResponse,
                    system_prompt=qa_prompts.SYSTEM_PROMPT,
                    user_prompt=tb_prompt,
                    image_paths=visual_paths,
                    finops=self.finops,
                    episode_id=ep.episode_id,
                    media_provider_mode=ep.media_provider,
                    shot_id=shot.shot_id,
                    base_coq_category=CoQCategory.APPRAISAL_QA,
                    config_fingerprint=env.config_fingerprint,
                    earned_progress_ratio=0.71,
                )
                self.last_tiebreaker_run = tb_run
                chosen = tb_run.parsed
                tiebreaker_used = True
                if not tb_run.recorded_in_finops:
                    total_unrecorded_cost = round(
                        total_unrecorded_cost + tb_run.total_cost_usd, 6
                    )

        action = decide_recovery_action(
            rubric=chosen.rubric,
            shot=shot,
            tail_only_defect=chosen.tail_only_defect,
            supports_conversational_edit=self.supports_conversational_edit,
        )
        evaluation = QAEvaluation(
            score=chosen.rubric.normalized_score,
            critical_zero=chosen.rubric.has_critical_zero,
            tail_only_defect=chosen.tail_only_defect,
            error_code=chosen.error_code,
            corrective_instruction=chosen.corrective_instruction,
            cost_usd=total_unrecorded_cost,
        )
        detailed = QADetailedResult(
            evaluation=evaluation,
            rubric=chosen.rubric,
            confidence=chosen.confidence,
            tiebreaker_used=tiebreaker_used,
            recommended_action=action,
        )
        self.last_detailed = detailed
        return detailed

    def evaluate_shot(self, shot: ShotState, env: PipelineEnvelope) -> QAEvaluation:
        """Compatível com `ContinuityQAPort` do `Core_DAG_Orchestrator`."""
        return self.evaluate_shot_detailed(shot, env).evaluation
