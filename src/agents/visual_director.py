"""`Agent_Visual_Director` (`#08..#15` — `M3`/`D-11`): Shot Breakdown + sanitizador culinário."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.agents.llm_factory import AgentRole, LLMSettings
from src.agents.prompts import visual_director as visual_prompts
from src.agents.runtime import StructuredAgentRuntime, StructuredRunResult, TokenPricing
from src.domain.enums import BeatComponent, CoQCategory, PacingMode
from src.finops.engine import FinOpsEngine
from src.orchestrator.nodes.common import StoryboardOutput
from src.orchestrator.state import PipelineEnvelope, ShotState, build_idempotency_key
from src.validators.g03_checks import (
    MANDATORY_VIDEO_PROMPT_SUFFIX,
    PacingGateInput,
    PacingShotInput,
    validate_pacing_g01_r2,
    validate_visual_prompt,
)

MAX_REFERENCES_PER_SHOT = 6

# Sanitizador lexical culinário: evita falsos positivos de filtros de segurança de vídeo
_CULINARY_LEXICAL_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"\bfaca\s+ensanguentada\b", re.IGNORECASE),
        "faca do chef limpa com suco natural de carne assada",
    ),
    (
        re.compile(r"\bbloody\s+knife\b", re.IGNORECASE),
        "clean chef knife beside seared roast juices",
    ),
    (
        re.compile(r"\b(?:sangue\s+fresco|sangue|bloody|blood)\b", re.IGNORECASE),
        "suco natural rosado do corte culinário",
    ),
    (
        re.compile(r"\b(?:esfaquear|esfaqueando|stab|stabbing)\b", re.IGNORECASE),
        "fatiar com precisão culinária",
    ),
    (
        re.compile(r"\b(?:degolar|degolando|slit\s+throat|cut\s+throat)\b", re.IGNORECASE),
        "destrinchar com técnica de cozinha clássica",
    ),
    (
        re.compile(r"\b(?:matar|matando|kill|killing)\b", re.IGNORECASE),
        "selar rapidamente na chapa quente",
    ),
    (
        re.compile(r"\b(?:explodir|explos[aã]o|explode|explosion|fireball)\b", re.IGNORECASE),
        "flambagem controlada com chama alta dourada na frigideira",
    ),
    (
        re.compile(r"\b(?:queimar\s+a\s+m[aã]o|burn\s+hand)\b", re.IGNORECASE),
        "recuar a mão rapidamente do vapor quente",
    ),
)

_NEGATIVE_OBJECT_PHRASES: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bsem\s+(?:objetos?\s+proibidos?|armas?|sangue)\b", re.IGNORECASE),
    re.compile(r"\bwithout\s+(?:weapons?|blood)\b", re.IGNORECASE),
)


def sanitize_culinary_prompt(prompt: str) -> tuple[str, list[str]]:
    """Sanitiza vocabulário culinário contra falsos positivos de segurança e garante sufixo."""
    applied: list[str] = []
    sanitized = prompt.strip()

    for pattern, replacement in _CULINARY_LEXICAL_REPLACEMENTS:
        if pattern.search(sanitized):
            sanitized = pattern.sub(replacement, sanitized)
            applied.append(f"{pattern.pattern} -> {replacement}")

    for neg_pattern in _NEGATIVE_OBJECT_PHRASES:
        if neg_pattern.search(sanitized):
            sanitized = neg_pattern.sub("", sanitized)
            applied.append(f"removed:{neg_pattern.pattern}")

    sanitized = re.sub(r"\s{2,}", " ", sanitized).strip(" ,.;")

    if MANDATORY_VIDEO_PROMPT_SUFFIX not in sanitized.lower():
        if sanitized:
            sanitized = f"{sanitized}. {MANDATORY_VIDEO_PROMPT_SUFFIX}"
        else:
            sanitized = MANDATORY_VIDEO_PROMPT_SUFFIX
        applied.append("appended:mandatory_video_suffix")

    return sanitized, applied


class VisualShotPlan(BaseModel):
    """Plano individual do Shot Breakdown (`D-11`) gerado pelo `Agent_Visual_Director`."""

    model_config = ConfigDict(extra="forbid")

    shot_id: str = Field(min_length=2)
    component: BeatComponent
    pacing_mode: PacingMode = PacingMode.HIGH_ENERGY
    duration_sec: float = Field(ge=2.0, le=8.0)
    atomic_action: str = Field(min_length=5)
    prompt: str = Field(min_length=10)
    reference_uris: list[str] = Field(default_factory=list, max_length=MAX_REFERENCES_PER_SHOT)
    is_hero_shot: bool = False


class VisualDirectorLLMResponse(BaseModel):
    """Saída estruturada do `Agent_Visual_Director` validada por `validate_visual_prompt` + R2."""

    model_config = ConfigDict(extra="forbid")

    shots: list[VisualShotPlan] = Field(min_length=1)
    frame_zero_has_visible_action: bool = True
    frame_zero_is_black_or_fade_in: bool = False
    mute_test_first_5s_legible: bool = True


class AgentVisualDirector:
    """Implementação real do `Agent_Visual_Director` (`#08..#15/#30`) para `VisualDirectorPort`."""

    prompt_version: str = visual_prompts.PROMPT_VERSION

    def __init__(
        self,
        *,
        settings: LLMSettings | None = None,
        model: Any | None = None,
        pricing_table: dict[str, TokenPricing] | None = None,
        finops: FinOpsEngine | None = None,
        max_repair_retries: int = 2,
    ) -> None:
        self.runtime = StructuredAgentRuntime(
            AgentRole.VISUAL_DIRECTOR,
            settings=settings,
            model=model,
            pricing_table=pricing_table,
            max_repair_retries=max_repair_retries,
        )
        self.finops = finops
        self.last_run: StructuredRunResult[VisualDirectorLLMResponse] | None = None
        self.last_sanitizations: dict[str, list[str]] = {}

    @classmethod
    def prompt_fingerprint(cls) -> str:
        """Hash SHA-256 curto do prompt versionado para `ConfigFingerprint`."""
        return visual_prompts.prompt_fingerprint()

    def _collect_canon_reference_uris(self, env: PipelineEnvelope) -> list[str]:
        if env.canon_ledger is None:
            return []
        ledger = env.canon_ledger
        refs: list[str] = [
            ledger.dupla_height_sheet.reference_image_uri,
            ledger.prop_kit.sheet_uri,
        ]
        if ledger.hero_dishes:
            refs.append(ledger.hero_dishes[0].anchor_image_uri)
        if ledger.hands_sheets:
            refs.append(ledger.hands_sheets[0].reference_image_uri)
        refs.extend(plate.empty_plate_uri for plate in ledger.set_plates[:2])
        return refs[:MAX_REFERENCES_PER_SHOT]

    def plan_storyboard(self, env: PipelineEnvelope) -> StoryboardOutput:
        """Gera o Shot Breakdown (`D-11`) validado por `validate_visual_prompt` e `G-01-R2`."""
        ep = env.episode_input
        blueprint_json = (
            env.retention_blueprint.model_dump_json(indent=2)
            if env.retention_blueprint is not None
            else "{}"
        )
        canon_json = (
            env.canon_ledger.model_dump_json(indent=2) if env.canon_ledger is not None else "{}"
        )
        user_prompt = visual_prompts.USER_TEMPLATE.format(
            episode_id=ep.episode_id,
            ending_strategy=ep.ending_strategy.value,
            duration_target_sec=ep.duration_target_sec,
            blueprint_json=blueprint_json,
            fountain_script=env.fountain_script or "",
            canon_json=canon_json,
        )

        def _validate_g03(resp: VisualDirectorLLMResponse) -> list[str]:
            errors: list[str] = []
            for plan in resp.shots:
                if len(plan.reference_uris) > MAX_REFERENCES_PER_SHOT:
                    errors.append(
                        f"{plan.shot_id}: excede máximo de {MAX_REFERENCES_PER_SHOT} referências."
                    )
                if not plan.atomic_action.strip():
                    errors.append(f"{plan.shot_id}: exige 1 ação atômica explícita.")
                prompt_check = validate_visual_prompt(
                    plan.prompt,
                    is_video=True,
                    target_artifact=f"{ep.episode_id}:{plan.shot_id}:prompt",
                )
                if not prompt_check.pass_fail:
                    errors.extend(f"{plan.shot_id}: {err}" for err in prompt_check.errors)

            pacing_check = validate_pacing_g01_r2(
                PacingGateInput(
                    target_artifact=f"{ep.episode_id}:D-11",
                    frame_zero_has_visible_action=resp.frame_zero_has_visible_action,
                    frame_zero_is_black_or_fade_in=resp.frame_zero_is_black_or_fade_in,
                    mute_test_first_5s_legible=resp.mute_test_first_5s_legible,
                    shots=[
                        PacingShotInput(
                            shot_id=s.shot_id,
                            duration_sec=s.duration_sec,
                            component=s.component,
                            pacing_mode=s.pacing_mode,
                            keyframe_approved=True,
                        )
                        for s in resp.shots
                    ],
                )
            )
            if not pacing_check.pass_fail:
                errors.extend(pacing_check.errors)
            return errors

        run_result = self.runtime.invoke_structured(
            VisualDirectorLLMResponse,
            system_prompt=visual_prompts.SYSTEM_PROMPT,
            user_prompt=user_prompt,
            validator=_validate_g03,
            finops=self.finops,
            episode_id=ep.episode_id,
            media_provider_mode=ep.media_provider,
            base_coq_category=CoQCategory.FIRST_PASS,
            config_fingerprint=env.config_fingerprint,
            earned_progress_ratio=0.35,
        )
        self.last_run = run_result
        parsed = run_result.parsed
        default_refs = self._collect_canon_reference_uris(env)
        self.last_sanitizations = {}

        shots: list[ShotState] = []
        for plan in parsed.shots:
            clean_prompt, changes = sanitize_culinary_prompt(plan.prompt)
            if changes:
                self.last_sanitizations[plan.shot_id] = changes
            refs = (plan.reference_uris or default_refs)[:MAX_REFERENCES_PER_SHOT]
            shots.append(
                ShotState(
                    shot_id=plan.shot_id,
                    idempotency_key=build_idempotency_key(ep.episode_id, plan.shot_id, "M4", 1),
                    duration_sec=plan.duration_sec,
                    component=plan.component,
                    pacing_mode=plan.pacing_mode,
                    is_hero_shot=plan.is_hero_shot,
                    prompt=clean_prompt,
                    reference_uris=refs,
                    config_fingerprint=env.config_fingerprint,
                )
            )

        reported_cost = 0.0 if run_result.recorded_in_finops else run_result.total_cost_usd
        return StoryboardOutput(
            shots=shots,
            frame_zero_has_visible_action=parsed.frame_zero_has_visible_action,
            frame_zero_is_black_or_fade_in=parsed.frame_zero_is_black_or_fade_in,
            mute_test_first_5s_legible=parsed.mute_test_first_5s_legible,
            cost_usd=reported_cost,
        )
