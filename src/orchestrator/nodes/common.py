"""Contratos de portas, helpers transversais (FinOps, HITL, G-01/G-03, Circuit Breaker) e rotas."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, Protocol

from langgraph.graph import END
from langgraph.types import interrupt

from src.domain.canon import CanonStateLedger
from src.domain.enums import (
    AutonomyStage,
    CoQCategory,
    ExceptionPriority,
    GateDecision,
    JobStatus,
)
from src.domain.governance import (
    ConfigFingerprint,
    ExceptionTicket,
    GateDecisionRecord,
    ReviewRevisionList,
    TechnicalControlLog,
)
from src.domain.handover import CoverFrames, DistributionHandoverPack
from src.domain.retention import RetentionBlueprint
from src.finops.engine import MAX_FALLBACK_25D_PER_EPISODE, FinOpsEngine
from src.notifications.hitl import HITLApprovalRequest, NotificationChannel
from src.orchestrator.db import OrchestratorDB
from src.orchestrator.state import PipelineEnvelope, PipelineState, ShadowCriticRecord, ShotState
from src.validators.g03_checks import SocialAudioInput, VideoSafeZoneInput

if TYPE_CHECKING:
    from src.providers.base import MediaProviderAdapter

MACRO_STAGE_TASK_MAP: dict[str, tuple[str, ...]] = {
    "M1": ("T-01", "T-02", "T-03"),
    "M2": ("T-04",),
    "M3": ("T-05", "T-06", "T-07", "T-08", "T-09", "T-12", "T-13"),
    "M4": ("T-14", "T-15", "T-16", "T-17", "T-18", "T-19", "T-20", "T-21"),
    "M5": ("T-22", "T-23", "T-24", "T-25"),
    "M6": ("T-10", "T-11", "T-28", "T-29", "T-30"),
    "M7": ("T-26", "T-27", "T-31"),
    "M8": ("T-32", "T-32B"),
}

MAX_REGENERATE_PER_SHOT = 2
MAX_NO_CONFLICT_FAILURES_M2 = 2

_TERMINAL_STATUSES: frozenset[str] = frozenset(
    {
        JobStatus.KILLED.value,
        JobStatus.FAILED.value,
        JobStatus.BLOCKED_FINOPS.value,
        JobStatus.PARKED.value,
    }
)


# ---------------------------------------------------------------------------
# Protocolos de Injeção de Dependência (100% testáveis offline sem API real)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ScreenwriterOutput:
    """Saída do `Agent_Canon_Screenwriter` em `M2` (`T-04`)."""

    canon_ledger: CanonStateLedger
    retention_blueprint: RetentionBlueprint | None
    fountain_script: str
    has_real_conflict: bool = True
    cost_usd: float = 0.05


class ScreenwriterPort(Protocol):
    def generate(self, env: PipelineEnvelope, *, attempt: int) -> ScreenwriterOutput: ...


@dataclass(frozen=True, slots=True)
class ShadowCriticVerdict:
    """Avaliação do `Agent_Showrunner_Critic` em *Shadow Mode* ou modo autônomo."""

    decision: GateDecision
    rationale: str
    cost_usd: float = 0.02


class ShowrunnerCriticPort(Protocol):
    def evaluate_gate(self, env: PipelineEnvelope, *, gate_id: str) -> ShadowCriticVerdict: ...


@dataclass(frozen=True, slots=True)
class StoryboardOutput:
    """Plano de shots e metadados de timeline gerados pelo `Agent_Visual_Director` em `M3`."""

    shots: list[ShotState]
    frame_zero_has_visible_action: bool = True
    frame_zero_is_black_or_fade_in: bool = False
    mute_test_first_5s_legible: bool = True
    cost_usd: float = 0.04


class VisualDirectorPort(Protocol):
    def plan_storyboard(self, env: PipelineEnvelope) -> StoryboardOutput: ...


@dataclass(frozen=True, slots=True)
class QAEvaluation:
    """Auditoria `DINOv2` + rubrica VLM do `Agent_Continuity_QA_Guardian` em `M5`."""

    score: float
    critical_zero: bool = False
    tail_only_defect: bool = False
    error_code: str | None = None
    corrective_instruction: str = "Corrigir continuidade preservando cânone 3D."
    cost_usd: float = 0.01

    @property
    def passed(self) -> bool:
        """Regra de aceite Doc 09 Seção 4: nenhum item crítico = 0 e pontuação >= 85%."""
        return not self.critical_zero and self.score >= 0.85


class ContinuityQAPort(Protocol):
    def evaluate_shot(self, shot: ShotState, env: PipelineEnvelope) -> QAEvaluation: ...


@dataclass(frozen=True, slots=True)
class AudioMixOutput:
    """Saída de `M6` (`T-10`, `T-11`, `T-28`–`T-30`)."""

    voice_track_uri: str
    mixed_audio_uri: str
    audio_metrics: SocialAudioInput
    cost_usd: float = 0.12


class AudioEnginePort(Protocol):
    def produce_and_mix(self, env: PipelineEnvelope) -> AudioMixOutput: ...


@dataclass(frozen=True, slots=True)
class MasteringOutput:
    """Saída de `M7` (`T-26`, `T-27`, `T-31`): MP4 `D-48`, métricas `G-03-R3` e `D-48B`."""

    master_video_uri: str
    master_video_sha256: str
    safe_zone_metrics: VideoSafeZoneInput
    handover_pack: DistributionHandoverPack
    cost_usd: float = 0.0


class EditorialMasteringPort(Protocol):
    def master_episode(self, env: PipelineEnvelope) -> MasteringOutput: ...


class PerceptualFilterPort(Protocol):
    """Porta do pré-filtro perceptual local (`DINOv2`/`CLIP` ou fallback determinístico)."""

    def evaluate_clip(
        self,
        clip_path: Any,
        reference_paths: Any,
        *,
        work_dir: Any,
        num_frames: int | None = None,
        threshold: float | None = None,
        min_frame_threshold: float | None = None,
    ) -> Any: ...


@dataclass(frozen=True, slots=True)
class PublishResult:
    """Resultado de publicação Instagram Resumable Upload (`T-32`) + telemetria `T-32B`."""

    published_media_id: str
    remote_job_id: str
    post_publish_3s_hold_rate: float = 0.68


class PublisherPort(Protocol):
    def publish_resumable(
        self,
        *,
        episode_id: str,
        idempotency_key: str,
        handover: DistributionHandoverPack,
    ) -> PublishResult: ...

    def reconcile_publish(
        self,
        *,
        episode_id: str,
        idempotency_key: str,
        remote_job_id: str | None,
    ) -> PublishResult | None: ...


@dataclass
class GraduationMetricsTracker:
    """Acumulador determinístico de métricas de graduação Estágio 1 -> 2 -> 3."""

    consecutive_first_pass_approvals: int = 0
    shadow_agreements: int = 0
    shadow_total_comparisons: int = 0
    consecutive_t31_first_pass_approvals: int = 0
    qc_escapes_count: int = 0

    @property
    def shadow_agreement_rate(self) -> float:
        if self.shadow_total_comparisons == 0:
            return 1.0
        return self.shadow_agreements / float(self.shadow_total_comparisons)


def _default_screenwriter() -> ScreenwriterPort:
    from src.agents.screenwriter import AgentCanonScreenwriter

    return AgentCanonScreenwriter()


def _default_critic() -> ShowrunnerCriticPort:
    from src.agents.showrunner_critic import AgentShowrunnerCritic

    return AgentShowrunnerCritic()


def _default_visual_director() -> VisualDirectorPort:
    from src.agents.visual_director import AgentVisualDirector

    return AgentVisualDirector()


def _default_qa_guardian() -> ContinuityQAPort:
    from src.agents.continuity_qa import AgentContinuityQAGuardian

    return AgentContinuityQAGuardian()


def _default_audio_engine() -> AudioEnginePort:
    from src.engines.pipeline_engines import LocalAudioMasteringEngine

    return LocalAudioMasteringEngine()


def _default_mastering_engine() -> EditorialMasteringPort:
    from src.engines.pipeline_engines import LocalEditorialMasteringEngine

    return LocalEditorialMasteringEngine()


def _default_publisher() -> PublisherPort:
    from src.engines.instagram_publisher import create_publisher_from_env

    return create_publisher_from_env()


def _default_notifier() -> NotificationChannel:
    from src.notifications import create_composite_notifier_from_env

    return create_composite_notifier_from_env()


@dataclass(kw_only=True)
class OrchestratorDependencies:
    """Conjunto injetável de motores, provedores e portas cognitivas do `Core_DAG_Orchestrator`.

    Os agentes cognitivos e motores locais reais (`screenwriter`, `critic`, `visual_director`,
    `qa_guardian`, `audio_engine`, `mastering_engine`, `publisher`, `notifier`) são instanciados
    como padrão quando não sobrescritos por fakes/mocks em testes.
    """

    db: OrchestratorDB
    finops: FinOpsEngine
    media_provider: MediaProviderAdapter
    publisher: PublisherPort = field(default_factory=_default_publisher)
    audio_engine: AudioEnginePort = field(default_factory=_default_audio_engine)
    mastering_engine: EditorialMasteringPort = field(default_factory=_default_mastering_engine)
    screenwriter: ScreenwriterPort = field(default_factory=_default_screenwriter)
    critic: ShowrunnerCriticPort = field(default_factory=_default_critic)
    visual_director: VisualDirectorPort = field(default_factory=_default_visual_director)
    qa_guardian: ContinuityQAPort = field(default_factory=_default_qa_guardian)
    perceptual_filter: PerceptualFilterPort | None = None
    notifier: NotificationChannel = field(default_factory=_default_notifier)
    graduation_tracker: GraduationMetricsTracker = field(
        default_factory=GraduationMetricsTracker
    )


# ---------------------------------------------------------------------------
# Roteamento condicional do StateGraph
# ---------------------------------------------------------------------------


def route_m5_to_hitl_or_m6(state: PipelineState) -> str:
    """Roteia pós-`M5` para `END`, `M5_HITL` (>2 planos 2.5D) ou `M6`."""
    if state.get("job_status") in _TERMINAL_STATUSES:
        return str(END)
    if int(state.get("fallback_25d_count", 0)) > MAX_FALLBACK_25D_PER_EPISODE:
        return "M5_HITL"
    return "M6"


def route_or_halt(next_stage: str) -> Callable[[PipelineState], str]:
    """Cria roteador condicional que interrompe o grafo em estados terminais."""

    def _router(state: PipelineState) -> str:
        if state.get("job_status") in _TERMINAL_STATUSES:
            return str(END)
        return next_stage

    return _router


# ---------------------------------------------------------------------------
# Helpers transversais: FinOps, Circuit Breaker, HITL, Shadow Critic & G-01/G-03
# ---------------------------------------------------------------------------


def apply_spend(
    deps: OrchestratorDependencies,
    env: PipelineEnvelope,
    *,
    cost_usd: float,
    coq_category: CoQCategory,
    provider: str,
    model_id: str,
    shot_id: str | None = None,
    progress_ratio: float = 0.5,
    already_recorded: bool = False,
) -> bool:
    """Grava gasto se > 0; retorna `False` se bloqueado pelo Hard Stop `G-04` (90%)."""
    if already_recorded:
        totals_usd, totals_brl = deps.db.get_episode_spend_totals(env.episode_input.episode_id)
        tier = deps.finops.tier_for(env.episode_input.media_provider)
        cap = tier.hard_cap_usd
        pct = round(totals_usd / cap, 4) if cap > 0 else 0.0
        earned_val = tier.baseline_usd * max(progress_ratio, 0.01)
        cpi = round(earned_val / totals_usd, 4) if totals_usd > 0.0 else 1.0
        env.total_spent_usd = totals_usd
        env.total_spent_brl = totals_brl
        env.cpi = cpi

        blocked_90 = pct >= deps.finops.hard_stop_threshold_pct
        alert_70 = pct >= deps.finops.alert_threshold_pct
        alert_msg: str | None = None
        if blocked_90:
            alert_msg = (
                f"FINOPS HARD STOP G-04 ({pct:.0%}): US$ {totals_usd:.2f} / US$ {cap:.2f} "
                f"(R$ {totals_brl:.2f}; CPI={cpi:.2f})."
            )
        elif alert_70:
            alert_msg = (
                f"FINOPS ALERTA 70% ({pct:.0%}): US$ {totals_usd:.2f} / US$ {cap:.2f} "
                f"(R$ {totals_brl:.2f}; CPI={cpi:.2f})."
            )
        if alert_msg and alert_msg not in env.finops_alerts:
            env.finops_alerts.append(alert_msg)
            deps.notifier.send_alert(
                episode_id=env.episode_input.episode_id,
                title="FINOPS_G04" if blocked_90 else "FINOPS_70",
                message=alert_msg,
                channels=env.autonomy_policy.hitl_notification_channels,
            )
        if blocked_90:
            env.job_status = JobStatus.BLOCKED_FINOPS
            env.termination_reason = alert_msg
            if env.autonomy_policy.current_stage is not AutonomyStage.STAGE_1_CALIBRATION_HITL:
                env.autonomy_policy = env.autonomy_policy.model_copy(
                    update={"current_stage": AutonomyStage.STAGE_1_CALIBRATION_HITL}
                )
            deps.db.update_episode_status(
                env.episode_input.episode_id,
                status=JobStatus.BLOCKED_FINOPS,
                current_stage=env.current_stage,
            )
            return False
        return True

    if cost_usd <= 0.0:
        totals_usd, totals_brl = deps.db.get_episode_spend_totals(env.episode_input.episode_id)
        env.total_spent_usd = totals_usd
        env.total_spent_brl = totals_brl
        return True

    report = deps.finops.record_spend(
        episode_id=env.episode_input.episode_id,
        mode=env.episode_input.media_provider,
        cost_usd=cost_usd,
        coq_category=coq_category,
        provider=provider,
        model_id=model_id,
        shot_id=shot_id,
        earned_progress_ratio=progress_ratio,
        config_fingerprint=env.config_fingerprint,
    )
    env.total_spent_usd = report.total_spent_usd
    env.total_spent_brl = report.total_spent_brl
    env.cpi = report.cpi

    if report.alert_message and report.alert_message not in env.finops_alerts:
        env.finops_alerts.append(report.alert_message)
        deps.notifier.send_alert(
            episode_id=env.episode_input.episode_id,
            title="FINOPS_G04" if report.blocked_90 else "FINOPS_70",
            message=report.alert_message,
            channels=env.autonomy_policy.hitl_notification_channels,
        )

    if report.g04_ticket is not None:
        env.g04_tickets.append(report.g04_ticket)

    if report.blocked_90:
        env.job_status = JobStatus.BLOCKED_FINOPS
        env.termination_reason = report.alert_message
        if env.autonomy_policy.current_stage is not AutonomyStage.STAGE_1_CALIBRATION_HITL:
            env.autonomy_policy = env.autonomy_policy.model_copy(
                update={"current_stage": AutonomyStage.STAGE_1_CALIBRATION_HITL}
            )
        deps.db.update_episode_status(
            env.episode_input.episode_id,
            status=JobStatus.BLOCKED_FINOPS,
            current_stage=env.current_stage,
        )
        return False
    return True


def pause_for_hitl(
    deps: OrchestratorDependencies,
    env: PipelineEnvelope,
    *,
    macro_stage: str,
    gate_id: str,
    summary: str,
    shadow_verdict: GateDecision | None = None,
    shadow_rationale: str | None = None,
    extra_interrupt_data: dict[str, Any] | None = None,
    waiting_status: JobStatus = JobStatus.WAITING_HITL,
) -> dict[str, Any]:
    """Notifica `#03` (Telegram/WhatsApp), persiste status no SQLite e chama `interrupt()`."""
    tier = deps.finops.tier_for(env.episode_input.media_provider)
    req = HITLApprovalRequest(
        episode_id=env.episode_input.episode_id,
        program_id=env.episode_input.program_id,
        macro_stage=macro_stage,
        gate_id=gate_id,
        shadow_critic_verdict=shadow_verdict,
        shadow_critic_rationale=shadow_rationale,
        spent_usd=env.total_spent_usd,
        spent_brl=env.total_spent_brl,
        budget_cap_usd=tier.hard_cap_usd,
        summary=summary,
    )
    payloads = deps.notifier.send_hitl_request(
        req,
        channels=env.autonomy_policy.hitl_notification_channels,
    )
    deps.db.update_episode_status(
        env.episode_input.episode_id,
        status=waiting_status,
        current_stage=macro_stage,
    )
    interrupt_payload: dict[str, Any] = {
        "episode_id": env.episode_input.episode_id,
        "macro_stage": macro_stage,
        "gate_id": gate_id,
        "waiting_status": waiting_status.value,
        "summary": summary,
        "shadow_verdict": shadow_verdict.value if shadow_verdict else None,
        "shadow_rationale": shadow_rationale,
        "review_url": req.review_url,
        "cpi": env.cpi,
        "master_video_uri": env.master_video_uri,
        "retention_blueprint": (
            env.retention_blueprint.model_dump(mode="json")
            if env.retention_blueprint is not None
            else None
        ),
        "shots": [s.model_dump(mode="json") for s in env.shots],
        "notification_payloads": {k.value: v for k, v in payloads.items()},
    }
    if extra_interrupt_data:
        interrupt_payload.update(extra_interrupt_data)

    resumed_raw = interrupt(interrupt_payload)
    deps.db.update_episode_status(
        env.episode_input.episode_id,
        status=JobStatus.RUNNING,
        current_stage=macro_stage,
    )
    resumed_dict: dict[str, Any] = (
        dict(resumed_raw) if isinstance(resumed_raw, dict) else {"decision": str(resumed_raw)}
    )
    raw_g02 = resumed_dict.get("g02_review")
    if isinstance(raw_g02, dict):
        g02_obj = ReviewRevisionList.model_validate(raw_g02)
        env.g02_records.append(g02_obj)
        if not bool(resumed_dict.get("g02_persisted_in_db", False)):
            deps.db.append_governance_record(
                episode_id=env.episode_input.episode_id,
                artifact_class="G-02",
                artifact_id=g02_obj.review_id,
                payload=g02_obj,
                config_fingerprint=env.config_fingerprint,
            )
    if waiting_status is JobStatus.WAITING_HITL and "decision" in resumed_dict:
        parsed_dec = parse_gate_decision(resumed_dict["decision"])
        if parsed_dec in {GateDecision.REVISAO_DIRECIONADA, GateDecision.REJEITADO}:
            approver_id = str(resumed_dict.get("approver") or "#03_EP")
            task_hint = gate_id.split("/")[0] if "/" in gate_id else macro_stage
            record_g01(
                deps,
                env,
                gate_id=gate_id,
                task_id=task_hint,
                artifacts=[f"{macro_stage}:rev"],
                decision=parsed_dec,
                approvers=[approver_id],
            )
    return resumed_dict


def register_gate_rejection_and_check_breaker(
    deps: OrchestratorDependencies,
    env: PipelineEnvelope,
    *,
    gate_key: str,
    origin_task: str,
    reason: str,
) -> int:
    """Incrementa contador de reprovações; na 3ª rodada abre `G-04` e interrompe para `#03`."""
    count = env.gate_rejections.get(gate_key, 0) + 1
    env.gate_rejections[gate_key] = count
    max_rounds = env.autonomy_policy.circuit_breaker.max_internal_rejection_rounds
    if count >= max_rounds:
        ticket = ExceptionTicket(
            ticket_id=f"G04-ANTILOOP-{uuid.uuid4().hex[:8].upper()}",
            priority=ExceptionPriority.P0,
            origin_task=origin_task,
            impacted_tasks=[origin_task, "T-31"],
            cost_schedule_impact=f"Trava anti-loop atingida ({count}x em {gate_key}): {reason}",
            cost_delta_usd=0.0,
            mitigation_plan="Escalar imediatamente para #03 (simplificação ou override).",
        )
        env.g04_tickets.append(ticket)
        deps.db.append_governance_record(
            episode_id=env.episode_input.episode_id,
            artifact_class="G-04",
            artifact_id=ticket.ticket_id,
            payload=ticket,
            config_fingerprint=env.config_fingerprint,
        )
        if env.autonomy_policy.current_stage is not AutonomyStage.STAGE_1_CALIBRATION_HITL:
            env.autonomy_policy = env.autonomy_policy.model_copy(
                update={"current_stage": AutonomyStage.STAGE_1_CALIBRATION_HITL}
            )
        pause_for_hitl(
            deps,
            env,
            macro_stage=env.current_stage,
            gate_id=f"{gate_key}/G-04-CIRCUIT-BREAKER",
            summary=f"3 reprovações em {gate_key} ({ticket.ticket_id}): {reason}",
            shadow_verdict=GateDecision.REJEITADO,
            shadow_rationale=reason,
        )
    return count


def record_g01(
    deps: OrchestratorDependencies,
    env: PipelineEnvelope,
    *,
    gate_id: str,
    task_id: str,
    artifacts: list[str],
    decision: GateDecision,
    approvers: list[str],
    conditions: list[str] | None = None,
) -> None:
    """Registra decisão `G-01` no envelope e no `governance_log` SQLite."""
    rec = GateDecisionRecord(
        gate_id=gate_id,
        task_id=task_id,
        artifact_versions=artifacts,
        decision=decision,
        approvers=approvers,
        conditions=conditions or [],
        config_fingerprint=env.config_fingerprint,
    )
    env.g01_records.append(rec)
    deps.db.append_governance_record(
        episode_id=env.episode_input.episode_id,
        artifact_class="G-01",
        artifact_id=gate_id,
        payload=rec,
        config_fingerprint=env.config_fingerprint,
    )


def record_g03(
    deps: OrchestratorDependencies,
    env: PipelineEnvelope,
    log: TechnicalControlLog,
) -> None:
    """Registra validação determinística `G-03` no envelope e no `governance_log` SQLite."""
    env.g03_logs.append(log)
    deps.db.append_governance_record(
        episode_id=env.episode_input.episode_id,
        artifact_class="G-03",
        artifact_id=log.check_id,
        payload=log,
        config_fingerprint=env.config_fingerprint,
    )


def parse_gate_decision(raw: Any) -> GateDecision:
    """Normaliza resposta humana ou simbólica de gate para `GateDecision`."""
    if isinstance(raw, GateDecision):
        return raw
    norm = str(raw).strip().upper()
    mapping: dict[str, GateDecision] = {
        "APROVADO": GateDecision.APROVADO,
        "APPROVE": GateDecision.APROVADO,
        "APROVADO_COM_CORTES": GateDecision.APROVADO_COM_CORTES,
        "REVISAO_DIRECIONADA": GateDecision.REVISAO_DIRECIONADA,
        "REVISE": GateDecision.REVISAO_DIRECIONADA,
        "REJEITADO": GateDecision.REJEITADO,
        "REJECT": GateDecision.REJEITADO,
        "ABORT": GateDecision.REJEITADO,
    }
    return mapping.get(norm, GateDecision.REJEITADO)


def record_shadow_critic_decision(
    deps: OrchestratorDependencies,
    env: PipelineEnvelope,
    *,
    gate_id: str,
    critic_verdict: ShadowCriticVerdict,
    human_decision: GateDecision | None,
) -> None:
    """Registra comparação do *Shadow Critic* e atualiza métricas de concordância."""
    agreed = (human_decision == critic_verdict.decision) if human_decision is not None else None
    env.shadow_critic_records.append(
        ShadowCriticRecord(
            gate_id=gate_id,
            shadow_decision=critic_verdict.decision,
            human_decision=human_decision,
            agreed=agreed,
            rationale=critic_verdict.rationale,
        )
    )
    if human_decision is not None:
        deps.graduation_tracker.shadow_total_comparisons += 1
        if agreed:
            deps.graduation_tracker.shadow_agreements += 1


def evaluate_autonomy_lifecycle(
    deps: OrchestratorDependencies,
    env: PipelineEnvelope,
) -> None:
    """Avalia First-Pass Yield, Graduação HITL (1 -> 2 -> 3) e rollback por Circuit Breaker."""
    ep = env.episode_input
    tracker = deps.graduation_tracker
    first_pass = sum(env.gate_rejections.values()) == 0 and all(
        s.regenerate_attempts == 0 for s in env.shots
    )
    if env.autonomy_policy.current_stage is AutonomyStage.STAGE_1_CALIBRATION_HITL:
        if first_pass:
            tracker.consecutive_first_pass_approvals += 1
        else:
            tracker.consecutive_first_pass_approvals = 0
    elif env.autonomy_policy.current_stage is AutonomyStage.STAGE_2_SEMI_AUTO:
        if first_pass and env.gate_rejections.get("T-31/Master_Release", 0) == 0:
            tracker.consecutive_t31_first_pass_approvals += 1
        else:
            tracker.consecutive_t31_first_pass_approvals = 0

    recent_holds = deps.db.get_recent_hold_rates(ep.program_id, limit=5)
    tier = deps.finops.tier_for(ep.media_provider)
    finops_pct = env.total_spent_usd / tier.hard_cap_usd if tier.hard_cap_usd > 0 else 0.0
    max_rej = max(env.gate_rejections.values(), default=0)

    breaker_reasons = env.autonomy_policy.evaluate_circuit_breaker(
        recent_3s_hold_rates=recent_holds,
        finops_consumption_pct=finops_pct,
        internal_rejection_rounds=max_rej,
    )
    if breaker_reasons:
        tracker.consecutive_first_pass_approvals = 0
        tracker.consecutive_t31_first_pass_approvals = 0
        if env.autonomy_policy.current_stage is not AutonomyStage.STAGE_1_CALIBRATION_HITL:
            env.autonomy_policy = env.autonomy_policy.model_copy(
                update={"current_stage": AutonomyStage.STAGE_1_CALIBRATION_HITL}
            )
        deps.notifier.send_alert(
            episode_id=ep.episode_id,
            title="CIRCUIT_BREAKER_ROLLBACK",
            message=" | ".join(breaker_reasons),
            channels=env.autonomy_policy.hitl_notification_channels,
        )
        return

    avg_hold = sum(recent_holds) / len(recent_holds) if recent_holds else 0.0
    if env.autonomy_policy.can_graduate_to_stage_2(
        consecutive_first_pass_approvals=tracker.consecutive_first_pass_approvals,
        shadow_critic_agreement_rate=tracker.shadow_agreement_rate,
        post_publish_3s_hold_rate_avg=avg_hold,
    ):
        tracker.consecutive_t31_first_pass_approvals = 0
        env.autonomy_policy = env.autonomy_policy.model_copy(
            update={"current_stage": AutonomyStage.STAGE_2_SEMI_AUTO}
        )
    elif env.autonomy_policy.can_graduate_to_stage_3(
        consecutive_t31_first_pass_approvals=tracker.consecutive_t31_first_pass_approvals,
        qc_escapes_count=tracker.qc_escapes_count,
    ):
        env.autonomy_policy = env.autonomy_policy.model_copy(
            update={"current_stage": AutonomyStage.STAGE_3_FULL_AUTO}
        )


def build_default_handover_pack(
    *,
    episode_id: str,
    master_video_uri: str,
    master_sha256: str,
    audio_license_ref: str,
    config_fingerprint: ConfigFingerprint,
    disclosure_policy: Literal["ALWAYS_DECLARE_NATIVELY"] = "ALWAYS_DECLARE_NATIVELY",
) -> DistributionHandoverPack:
    """Helper determinístico para montar `D-48B` válido com `is_ai_generated=True`."""
    del disclosure_policy
    return DistributionHandoverPack(
        episode_id=episode_id,
        master_video_uri=master_video_uri,
        master_sha256=master_sha256,
        title_hook=f"Episódio {episode_id} — Segredo na cozinha",
        cover_frames=CoverFrames(
            frame_9x16_uri=f"jobs/{episode_id}/cover_9x16.png",
            crop_4x5_uri=f"jobs/{episode_id}/cover_4x5.png",
        ),
        caption_copy="Fechamento duplo entregue! Continua no próximo episódio.",
        hashtags=["#culinaria", "#reels916", "#transmidia"],
        episode_chain_ref=f"D-09#episode_chain/{episode_id}",
        audio_license_ref=audio_license_ref,
        config_fingerprint=config_fingerprint,
    )
