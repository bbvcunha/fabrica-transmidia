"""`Agent_Showrunner_Critic` (`#01/#02` — `G-01-R1` e `G-01-R2`): auditoria criativa isolada."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.agents.llm_factory import AgentRole, LLMSettings
from src.agents.prompts import showrunner_critic as critic_prompts
from src.agents.runtime import StructuredAgentRuntime, StructuredRunResult, TokenPricing
from src.domain.enums import CoQCategory, GateDecision, ReviewSeverity
from src.domain.governance import ReviewRevisionItem, ReviewRevisionList
from src.finops.engine import FinOpsEngine
from src.orchestrator.nodes.common import ShadowCriticVerdict
from src.orchestrator.state import PipelineEnvelope, ShadowCriticRecord


class CriticRevisionItemSpec(BaseModel):
    """Pendência individual apontada pelo `Agent_Showrunner_Critic` para compor `G-02`."""

    model_config = ConfigDict(extra="forbid")

    shot_or_asset_id: str = Field(default="D-53B", min_length=1)
    timecode_or_frame: str = Field(default="00:00:00", min_length=1)
    severity: ReviewSeverity = ReviewSeverity.MEDIA
    note: str = Field(min_length=5)


class ShowrunnerCriticLLMResponse(BaseModel):
    """Parecer estruturado do `Agent_Showrunner_Critic` (nunca gera mídia bruta)."""

    model_config = ConfigDict(extra="forbid")

    decision: GateDecision
    rationale: str = Field(min_length=5)
    hook_score_0_10: float = Field(ge=0.0, le=10.0)
    tension_score_0_10: float = Field(ge=0.0, le=10.0)
    double_closure_ok: bool = True
    clickbait_detected: bool = False
    mute_test_ok: bool = True
    revision_items: list[CriticRevisionItemSpec] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class CriticDetailedResult:
    """Retorno completo do crítico contendo veredicto, `G-02` e `ShadowCriticRecord`."""

    verdict: ShadowCriticVerdict
    revision_list: ReviewRevisionList | None
    shadow_record: ShadowCriticRecord
    response: ShowrunnerCriticLLMResponse


class AgentShowrunnerCritic:
    """Implementação real do `Agent_Showrunner_Critic` (`#01/#02`) — nunca gera mídia bruta."""

    prompt_version: str = critic_prompts.PROMPT_VERSION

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
            AgentRole.SHOWRUNNER_CRITIC,
            settings=settings,
            model=model,
            pricing_table=pricing_table,
            max_repair_retries=max_repair_retries,
        )
        self.finops = finops
        self.last_run: StructuredRunResult[ShowrunnerCriticLLMResponse] | None = None
        self.last_detailed: CriticDetailedResult | None = None

    @classmethod
    def prompt_fingerprint(cls) -> str:
        """Hash SHA-256 curto do prompt versionado para `ConfigFingerprint`."""
        return critic_prompts.prompt_fingerprint()

    def evaluate_gate_detailed(
        self,
        env: PipelineEnvelope,
        *,
        gate_id: str,
    ) -> CriticDetailedResult:
        """Avalia `G-01-R1` ou `G-01-R2`, gerando veredicto + `ReviewRevisionList` (`G-02`)."""
        ep = env.episode_input
        blueprint_json = (
            env.retention_blueprint.model_dump_json(indent=2)
            if env.retention_blueprint is not None
            else "{}"
        )
        shots_json = json.dumps(
            [
                {
                    "shot_id": s.shot_id,
                    "component": s.component.value,
                    "pacing_mode": s.pacing_mode.value,
                    "duration_sec": s.duration_sec,
                    "is_hero_shot": s.is_hero_shot,
                    "prompt": s.prompt,
                }
                for s in env.shots
            ],
            ensure_ascii=False,
            indent=2,
        )
        user_prompt = critic_prompts.USER_TEMPLATE.format(
            gate_id=gate_id,
            episode_id=ep.episode_id,
            ending_strategy=ep.ending_strategy.value,
            blueprint_json=blueprint_json,
            fountain_script=env.fountain_script or "",
            shots_json=shots_json,
        )

        def _validate_critic(resp: ShowrunnerCriticLLMResponse) -> list[str]:
            errors: list[str] = []
            if resp.clickbait_detected and resp.decision is GateDecision.APROVADO:
                errors.append(
                    "clickbait_detected=True é incompatível com decision=APROVADO; "
                    "reprove ou solicite REVISAO_DIRECIONADA."
                )
            if (
                resp.decision in {GateDecision.REVISAO_DIRECIONADA, GateDecision.REJEITADO}
                and not resp.revision_items
            ):
                errors.append(
                    "Decisões REVISAO_DIRECIONADA/REJEITADO exigem ao menos 1 item em "
                    "revision_items para gerar ReviewRevisionList (G-02)."
                )
            return errors

        run_result = self.runtime.invoke_structured(
            ShowrunnerCriticLLMResponse,
            system_prompt=critic_prompts.SYSTEM_PROMPT,
            user_prompt=user_prompt,
            validator=_validate_critic,
            finops=self.finops,
            episode_id=ep.episode_id,
            media_provider_mode=ep.media_provider,
            base_coq_category=CoQCategory.APPRAISAL_QA,
            config_fingerprint=env.config_fingerprint,
            earned_progress_ratio=0.30,
        )
        self.last_run = run_result
        parsed = run_result.parsed

        revision_list: ReviewRevisionList | None = None
        if parsed.revision_items:
            task_id = gate_id.split("/", 1)[0] if "/" in gate_id else gate_id
            revision_list = ReviewRevisionList(
                review_id=f"G02-{uuid.uuid4().hex[:8].upper()}",
                task_id=task_id,
                round_number=env.gate_rejections.get(gate_id, 0) + 1,
                items=[
                    ReviewRevisionItem(
                        shot_or_asset_id=item.shot_or_asset_id,
                        timecode_or_frame=item.timecode_or_frame,
                        severity=item.severity,
                        note=item.note,
                    )
                    for item in parsed.revision_items
                ],
            )

        reported_cost = 0.0 if run_result.recorded_in_finops else run_result.total_cost_usd
        verdict = ShadowCriticVerdict(
            decision=parsed.decision,
            rationale=parsed.rationale,
            cost_usd=reported_cost,
        )
        shadow_record = ShadowCriticRecord(
            gate_id=gate_id,
            shadow_decision=parsed.decision,
            human_decision=None,
            agreed=None,
            rationale=parsed.rationale,
        )
        detailed = CriticDetailedResult(
            verdict=verdict,
            revision_list=revision_list,
            shadow_record=shadow_record,
            response=parsed,
        )
        self.last_detailed = detailed
        return detailed

    def evaluate_gate(self, env: PipelineEnvelope, *, gate_id: str) -> ShadowCriticVerdict:
        """Compatível com `ShowrunnerCriticPort` do `Core_DAG_Orchestrator`."""
        return self.evaluate_gate_detailed(env, gate_id=gate_id).verdict
