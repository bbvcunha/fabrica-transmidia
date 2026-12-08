"""`Core_DAG_Orchestrator` — LangGraph 8 Macro-Estágios (`M1`–`M8`) + SQLite WAL + Idempotência."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import networkx as nx
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from src.domain.canon import CanonStateLedger
from src.domain.enums import (
    AutonomyStage,
    CoQCategory,
    ExceptionPriority,
    GateDecision,
    JobStatus,
    RiskType,
    ShotRecoveryAction,
)
from src.domain.governance import (
    AssumptionEntry,
    AssumptionLog,
    AutonomyPolicy,
    ConfigFingerprint,
    ExceptionTicket,
    GateDecisionRecord,
    RiskEntry,
    RiskRegister,
    TechnicalControlLog,
)
from src.domain.handover import CoverFrames, DistributionHandoverPack
from src.domain.retention import RetentionBlueprint
from src.finops.engine import MAX_FALLBACK_25D_PER_EPISODE, FinOpsEngine
from src.notifications.hitl import HITLApprovalRequest, InMemoryNotifier, NotificationChannel
from src.orchestrator.db import (
    IdempotencyStatus,
    OrchestratorDB,
    UnknownIdempotencyError,
    WIPLimitExceededError,
)
from src.orchestrator.state import (
    EpisodeInput,
    PipelineEnvelope,
    PipelineState,
    ShadowCriticRecord,
    ShotState,
    build_idempotency_key,
    envelope_to_state,
    state_to_envelope,
)
from src.providers.base import (
    ConversationalEditRequest,
    KeyframeRequest,
    MediaProviderAdapter,
    ProviderTimeoutError,
    VideoShotRequest,
)
from src.validators.g03_checks import (
    PacingGateInput,
    PacingShotInput,
    SocialAudioInput,
    VideoSafeZoneInput,
    validate_canon_referential_integrity,
    validate_pacing_g01_r2,
    validate_safe_zone_9x16,
    validate_social_audio,
    validate_visual_prompt,
)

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


def build_cpm_dag() -> nx.DiGraph:
    """Constroi o DAG lógico `M1`–`M8` no `networkx` para cálculo determinístico de CPM (`T-02`)."""
    dag = nx.DiGraph()
    weights = {"M1": 1, "M2": 2, "M3": 3, "M4": 5, "M5": 3, "M6": 3, "M7": 2, "M8": 1}
    for node, duration in weights.items():
        dag.add_node(node, duration=duration, tasks=MACRO_STAGE_TASK_MAP[node])
    dag.add_edges_from(
        [
            ("M1", "M2"),
            ("M2", "M3"),
            ("M3", "M4"),
            ("M4", "M5"),
            ("M2", "M6"),
            ("M5", "M7"),
            ("M6", "M7"),
            ("M7", "M8"),
        ]
    )
    return dag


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


class EditorialMasteringPort(Protocol):
    def master_episode(self, env: PipelineEnvelope) -> MasteringOutput: ...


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


@dataclass
class OrchestratorDependencies:
    """Conjunto injetável de motores, provedores e portas cognitivas do `Core_DAG_Orchestrator`."""

    db: OrchestratorDB
    finops: FinOpsEngine
    media_provider: MediaProviderAdapter
    screenwriter: ScreenwriterPort
    critic: ShowrunnerCriticPort
    visual_director: VisualDirectorPort
    qa_guardian: ContinuityQAPort
    audio_engine: AudioEnginePort
    mastering_engine: EditorialMasteringPort
    publisher: PublisherPort
    notifier: NotificationChannel = field(default_factory=InMemoryNotifier)
    graduation_tracker: GraduationMetricsTracker = field(
        default_factory=GraduationMetricsTracker
    )


# ---------------------------------------------------------------------------
# Core_DAG_Orchestrator
# ---------------------------------------------------------------------------


class CoreDAGOrchestrator:
    """Orquestrador determinístico LangGraph (8 Macro-Estágios + SQLite WAL + Idempotência)."""

    def __init__(self, deps: OrchestratorDependencies) -> None:
        self.deps = deps
        self.cpm_dag = build_cpm_dag()
        self.checkpointer = SqliteSaver(self.deps.db.open_checkpointer_connection())
        self.checkpointer.setup()
        self.graph = self._compile_graph()

    def critical_path(self) -> list[str]:
        """Calcula o caminho crítico CPM (`networkx`) entre `M1` e `M8`."""
        path: list[str] = nx.dag_longest_path(self.cpm_dag, weight="duration")
        return path

    def thread_config(self, episode_id: str) -> dict[str, Any]:
        """Retorna `RunnableConfig` do LangGraph vinculado ao `thread_id = episode_id`."""
        return {"configurable": {"thread_id": episode_id}}

    def start_episode(
        self,
        *,
        episode_input: EpisodeInput,
        config_fingerprint: ConfigFingerprint,
        autonomy_policy: AutonomyPolicy | None = None,
    ) -> PipelineEnvelope:
        """Inicia execução do episódio persistindo estado no SQLite WAL."""
        envelope = PipelineEnvelope(
            episode_input=episode_input,
            current_stage="M1",
            job_status=JobStatus.PENDING,
            config_fingerprint=config_fingerprint,
            autonomy_policy=autonomy_policy or AutonomyPolicy(),
        )
        raw = self.graph.invoke(
            envelope_to_state(envelope),
            config=self.thread_config(episode_input.episode_id),
        )
        return self._snapshot_or_parse(episode_input.episode_id, raw)

    def resume_episode(
        self,
        episode_id: str,
        resume_payload: dict[str, Any] | None = None,
    ) -> PipelineEnvelope:
        """Retoma um episódio pausado (`interrupt()`) via `Command(resume=...)`."""
        payload = resume_payload if resume_payload is not None else {"decision": "APROVADO"}
        raw = self.graph.invoke(
            Command(resume=payload),
            config=self.thread_config(episode_id),
        )
        return self._snapshot_or_parse(episode_id, raw)

    def get_state_envelope(self, episode_id: str) -> PipelineEnvelope:
        """Lê o último snapshot persistido no `SqliteSaver` para o `episode_id`."""
        snap = self.graph.get_state(self.thread_config(episode_id))
        return state_to_envelope(snap.values)

    def pending_interrupts(self, episode_id: str) -> list[Any]:
        """Retorna lista de payloads de `interrupt()` atualmente ativos para o episódio."""
        snap = self.graph.get_state(self.thread_config(episode_id))
        items: list[Any] = []
        for task in getattr(snap, "tasks", ()):
            for intr in getattr(task, "interrupts", ()):
                items.append(getattr(intr, "value", intr))
        return items

    def _snapshot_or_parse(
        self, episode_id: str, raw: dict[str, Any] | Any
    ) -> PipelineEnvelope:
        snap = self.graph.get_state(self.thread_config(episode_id))
        if snap and snap.values:
            env = state_to_envelope(snap.values)
            if self.pending_interrupts(episode_id) and env.job_status is JobStatus.RUNNING:
                db_ep = self.deps.db.get_episode(episode_id)
                if db_ep is not None:
                    env.job_status = JobStatus(str(db_ep["status"]))
            return env
        return state_to_envelope(raw)

    # ------------------------------------------------------------------
    # Graph Construction (`M1`..`M8`)
    # ------------------------------------------------------------------

    def _compile_graph(self) -> Any:
        builder: StateGraph[Any] = StateGraph(PipelineState)
        builder.add_node("M1", self._node_m1_initiation)
        builder.add_node("M2", self._node_m2_canon_retention)
        builder.add_node("M3", self._node_m3_storyboard_keyframes)
        builder.add_node("M4", self._node_m4_video_generation)
        builder.add_node("M5", self._node_m5_continuity_qa)
        builder.add_node("M5_HITL", self._node_m5_fallback_hitl_gate)
        builder.add_node("M6", self._node_m6_voice_audio_mix)
        builder.add_node("M7", self._node_m7_editorial_master)
        builder.add_node("M8", self._node_m8_publish_archive_aar)

        builder.add_edge(START, "M1")
        builder.add_conditional_edges("M1", self._route_or_halt("M2"), {"M2": "M2", END: END})
        builder.add_conditional_edges("M2", self._route_or_halt("M3"), {"M3": "M3", END: END})
        builder.add_conditional_edges("M3", self._route_or_halt("M4"), {"M4": "M4", END: END})
        builder.add_conditional_edges("M4", self._route_or_halt("M5"), {"M5": "M5", END: END})
        builder.add_conditional_edges(
            "M5",
            self._route_m5_to_hitl_or_m6,
            {"M5_HITL": "M5_HITL", "M6": "M6", END: END},
        )
        builder.add_conditional_edges("M5_HITL", self._route_or_halt("M6"), {"M6": "M6", END: END})
        builder.add_conditional_edges("M6", self._route_or_halt("M7"), {"M7": "M7", END: END})
        builder.add_conditional_edges("M7", self._route_or_halt("M8"), {"M8": "M8", END: END})
        builder.add_edge("M8", END)

        return builder.compile(checkpointer=self.checkpointer)

    @staticmethod
    def _route_m5_to_hitl_or_m6(state: PipelineState) -> str:
        terminal_statuses = {
            JobStatus.KILLED.value,
            JobStatus.FAILED.value,
            JobStatus.BLOCKED_FINOPS.value,
            JobStatus.PARKED.value,
        }
        if state.get("job_status") in terminal_statuses:
            return str(END)
        if int(state.get("fallback_25d_count", 0)) > MAX_FALLBACK_25D_PER_EPISODE:
            return "M5_HITL"
        return "M6"

    @staticmethod
    def _route_or_halt(next_stage: str) -> Any:
        terminal_statuses = {
            JobStatus.KILLED.value,
            JobStatus.FAILED.value,
            JobStatus.BLOCKED_FINOPS.value,
            JobStatus.PARKED.value,
        }

        def _router(state: PipelineState) -> str:
            if state.get("job_status") in terminal_statuses:
                return str(END)
            return next_stage

        return _router

    # ------------------------------------------------------------------
    # Helpers transversais: G-01 / HITL / Anti-Loop 3x / FinOps
    # ------------------------------------------------------------------

    def _apply_spend(
        self,
        env: PipelineEnvelope,
        *,
        cost_usd: float,
        coq_category: CoQCategory,
        provider: str,
        model_id: str,
        shot_id: str | None = None,
        progress_ratio: float = 0.5,
    ) -> bool:
        """Grava gasto se > 0; retorna `False` se bloqueado pelo Hard Stop `G-04` (90%)."""
        if cost_usd <= 0.0:
            totals_usd, totals_brl = self.deps.db.get_episode_spend_totals(
                env.episode_input.episode_id
            )
            env.total_spent_usd = totals_usd
            env.total_spent_brl = totals_brl
            return True

        report = self.deps.finops.record_spend(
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
            self.deps.notifier.send_alert(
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
            # Circuit Breaker: estouro 90% FinOps faz rollback para Estágio 1
            if env.autonomy_policy.current_stage is not AutonomyStage.STAGE_1_CALIBRATION_HITL:
                env.autonomy_policy = env.autonomy_policy.model_copy(
                    update={"current_stage": AutonomyStage.STAGE_1_CALIBRATION_HITL}
                )
            self.deps.db.update_episode_status(
                env.episode_input.episode_id,
                status=JobStatus.BLOCKED_FINOPS,
                current_stage=env.current_stage,
            )
            return False
        return True

    def _register_gate_rejection_and_check_breaker(
        self,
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
            self.deps.db.append_governance_record(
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
            self._pause_for_hitl(
                env,
                macro_stage=env.current_stage,
                gate_id=f"{gate_key}/G-04-CIRCUIT-BREAKER",
                summary=f"3 reprovações em {gate_key} ({ticket.ticket_id}): {reason}",
                shadow_verdict=GateDecision.REJEITADO,
                shadow_rationale=reason,
            )
        return count

    def _pause_for_hitl(
        self,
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
        tier = self.deps.finops.tier_for(env.episode_input.media_provider)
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
        payloads = self.deps.notifier.send_hitl_request(
            req,
            channels=env.autonomy_policy.hitl_notification_channels,
        )
        self.deps.db.update_episode_status(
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
            "review_url": req.review_url,
            "notification_payloads": {k.value: v for k, v in payloads.items()},
        }
        if extra_interrupt_data:
            interrupt_payload.update(extra_interrupt_data)

        resumed_raw = interrupt(interrupt_payload)
        self.deps.db.update_episode_status(
            env.episode_input.episode_id,
            status=JobStatus.RUNNING,
            current_stage=macro_stage,
        )
        if isinstance(resumed_raw, dict):
            return resumed_raw
        return {"decision": str(resumed_raw)}

    def _record_g01(
        self,
        env: PipelineEnvelope,
        *,
        gate_id: str,
        task_id: str,
        artifacts: list[str],
        decision: GateDecision,
        approvers: list[str],
        conditions: list[str] | None = None,
    ) -> None:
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
        self.deps.db.append_governance_record(
            episode_id=env.episode_input.episode_id,
            artifact_class="G-01",
            artifact_id=gate_id,
            payload=rec,
            config_fingerprint=env.config_fingerprint,
        )

    def _record_g03(self, env: PipelineEnvelope, log: TechnicalControlLog) -> None:
        env.g03_logs.append(log)
        self.deps.db.append_governance_record(
            episode_id=env.episode_input.episode_id,
            artifact_class="G-03",
            artifact_id=log.check_id,
            payload=log,
            config_fingerprint=env.config_fingerprint,
        )

    # ------------------------------------------------------------------
    # M1 — Iniciação, IP Clearance (`D-02`), Premissas (`D-01B`) & Riscos (`G-06`)
    # ------------------------------------------------------------------

    def _node_m1_initiation(self, state: PipelineState) -> PipelineState:
        env = state_to_envelope(state)
        env.current_stage = "M1"
        ep = env.episode_input

        # Verifica WIP <= 2 na tabela física SQLite
        self.deps.db.register_or_activate_episode(
            episode_id=ep.episode_id,
            program_id=ep.program_id,
            execution_profile=ep.execution_profile.value,
            media_provider=ep.media_provider,
            status=JobStatus.RUNNING,
            current_stage="M1",
        )
        env.job_status = JobStatus.RUNNING

        ip_res = self.deps.finops.check_ip_clearance(
            ep,
            config_fingerprint=env.config_fingerprint,
        )
        if not ip_res.approved:
            reason = " | ".join(ip_res.errors)
            env.job_status = JobStatus.KILLED
            env.termination_reason = f"Kill Imediato Fase 0 (D-02 IP Clearance): {reason}"
            self.deps.db.update_episode_status(
                ep.episode_id, status=JobStatus.KILLED, current_stage="M1"
            )
            return envelope_to_state(env)

        env.g05_records.extend(ip_res.records)
        env.ip_clearance_record = ip_res.records[0]

        if ip_res.requires_human_signoff:
            reply = self._pause_for_hitl(
                env,
                macro_stage="M1",
                gate_id="T-01/IP_ThirdParty_Signoff",
                summary="Obra de terceiros requer aprovação irredutível #03 em T-01.",
            )
            if str(reply.get("decision", "APROVADO")).upper() in {"REJEITADO", "ABORT"}:
                env.job_status = JobStatus.KILLED
                env.termination_reason = "T-01 IP de terceiros rejeitado por #03."
                self.deps.db.update_episode_status(
                    ep.episode_id, status=JobStatus.KILLED, current_stage="M1"
                )
                return envelope_to_state(env)

        tier = self.deps.finops.tier_for(ep.media_provider)
        assumption_log = AssumptionLog(
            program_id=ep.program_id,
            assumptions=[
                AssumptionEntry(
                    assumption_id="A-FINOPS-CAP",
                    category="finops",
                    statement=(
                        f"Modo {ep.media_provider.value} opera com Baseline US$ "
                        f"{tier.baseline_usd:.2f} e Teto Duro US$ {tier.hard_cap_usd:.2f}."
                    ),
                    validation_method="FinOps Ledger SQLite WAL (alertas 70% / trava 90%)",
                    owner="Core_Pipeline_FinOps",
                    validated=True,
                ),
                AssumptionEntry(
                    assumption_id="A-CPM-DAG",
                    category="schedule",
                    statement=f"Caminho crítico CPM calculado: {'->'.join(self.critical_path())}.",
                    validation_method="networkx.dag_longest_path",
                    owner="Core_DAG_Orchestrator",
                    validated=True,
                ),
            ],
        )
        risk_register = RiskRegister(
            program_id=ep.program_id,
            entries=[
                RiskEntry(
                    risk_id="R-01",
                    risk_type=RiskType.THREAT,
                    title="Deprecação ou reajuste de modelo de mídia",
                    trigger="HTTP 404 ou mudança de tarifa",
                    pre_approved_response="Trocar model_id no MediaProviderAdapter",
                    owner="Core_Pipeline_FinOps",
                ),
                RiskEntry(
                    risk_id="R-03",
                    risk_type=RiskType.THREAT,
                    title="Defeito físico em mãos ou alimentos",
                    trigger="QA VLM < 85% ou atributo crítico = 0",
                    pre_approved_response="Escada TRIM_TAIL -> EDIT -> REGENERATE -> FALLBACK_25D",
                    owner="Agent_Continuity_QA_Guardian",
                ),
                RiskEntry(
                    risk_id="R-06",
                    risk_type=RiskType.OPPORTUNITY,
                    title="Episódio viral em 24h",
                    trigger="3s_Hold_Rate > 75% em T-32B",
                    pre_approved_response="Priorizar next_ep_hook_seed em < 48h",
                    owner="Core_DAG_Orchestrator",
                ),
            ],
        )
        env.assumption_log = assumption_log
        env.risk_register = risk_register

        self.deps.db.append_governance_record(
            episode_id=ep.episode_id,
            artifact_class="D-01B",
            artifact_id=f"D-01B:{ep.episode_id}",
            payload=assumption_log,
            config_fingerprint=env.config_fingerprint,
        )
        self.deps.db.append_governance_record(
            episode_id=ep.episode_id,
            artifact_class="G-06",
            artifact_id=f"G-06:{ep.episode_id}",
            payload=risk_register,
            config_fingerprint=env.config_fingerprint,
        )
        self._record_g01(
            env,
            gate_id="T-01..T-03/Greenlight",
            task_id="T-03",
            artifacts=["D-02:v001", "D-01B:v001", "G-06:v001"],
            decision=GateDecision.APROVADO,
            approvers=["AUTO_SELF_OWNED_IP"] if ep.is_self_owned_ip else ["#03_EP"],
        )
        env.completed_stages.append("M1")
        return envelope_to_state(env)

    # ------------------------------------------------------------------
    # M2 — Cânone & Retenção (`T-04`, `D-09`, `D-53B`, `G-01-R1`, Kill Switch)
    # ------------------------------------------------------------------

    def _node_m2_canon_retention(self, state: PipelineState) -> PipelineState:
        env = state_to_envelope(state)
        env.current_stage = "M2"
        ep = env.episode_input
        self.deps.db.update_episode_status(
            ep.episode_id, status=JobStatus.RUNNING, current_stage="M2"
        )

        attempt = 1
        while True:
            out = self.deps.screenwriter.generate(env, attempt=attempt)
            coq = CoQCategory.FIRST_PASS if attempt == 1 else CoQCategory.REWORK
            if not self._apply_spend(
                env,
                cost_usd=out.cost_usd,
                coq_category=coq,
                provider="google_genai",
                model_id=env.config_fingerprint.llm_model_id,
                progress_ratio=0.20,
            ):
                return envelope_to_state(env)

            if not out.has_real_conflict or out.retention_blueprint is None:
                env.m2_no_conflict_failures += 1
                if env.m2_no_conflict_failures >= MAX_NO_CONFLICT_FAILURES_M2:
                    env.job_status = JobStatus.KILLED
                    env.termination_reason = (
                        f"Early Termination (Kill Switch Fase 1): T-04 reprovou "
                        f"{env.m2_no_conflict_failures}x consecutivas em G-01-R1 por ausência "
                        "de conflito real no trecho selecionado de D-00A."
                    )
                    self.deps.db.update_episode_status(
                        ep.episode_id, status=JobStatus.KILLED, current_stage="M2"
                    )
                    return envelope_to_state(env)
                attempt += 1
                continue

            canon_check = validate_canon_referential_integrity(
                out.retention_blueprint, out.canon_ledger
            )
            self._record_g03(env, canon_check)
            if not canon_check.pass_fail:
                self._register_gate_rejection_and_check_breaker(
                    env,
                    gate_key="T-04/G-01-R1",
                    origin_task="T-04",
                    reason="; ".join(canon_check.errors),
                )
                attempt += 1
                continue

            env.canon_ledger = out.canon_ledger
            env.retention_blueprint = out.retention_blueprint
            env.fountain_script = out.fountain_script

            critic_verdict = self.deps.critic.evaluate_gate(env, gate_id="T-04/G-01-R1")
            if not self._apply_spend(
                env,
                cost_usd=critic_verdict.cost_usd,
                coq_category=CoQCategory.APPRAISAL_QA,
                provider="google_genai",
                model_id=env.config_fingerprint.llm_model_id,
                progress_ratio=0.25,
            ):
                return envelope_to_state(env)

            if env.autonomy_policy.requires_human_approval("T-04/G-01-R1"):
                reply = self._pause_for_hitl(
                    env,
                    macro_stage="M2",
                    gate_id="T-04/G-01-R1",
                    summary=(
                        "Revisão de Roteiro + Retention Blueprint (D-53B) com Fechamento Duplo."
                    ),
                    shadow_verdict=critic_verdict.decision,
                    shadow_rationale=critic_verdict.rationale,
                )
                human_decision = self._parse_gate_decision(reply.get("decision", "APROVADO"))
                agreed = human_decision == critic_verdict.decision
                env.shadow_critic_records.append(
                    ShadowCriticRecord(
                        gate_id="T-04/G-01-R1",
                        shadow_decision=critic_verdict.decision,
                        human_decision=human_decision,
                        agreed=agreed,
                        rationale=critic_verdict.rationale,
                    )
                )
                self.deps.graduation_tracker.shadow_total_comparisons += 1
                if agreed:
                    self.deps.graduation_tracker.shadow_agreements += 1

                final_decision = human_decision
                approver = "#03_EP"
            else:
                final_decision = critic_verdict.decision
                approver = "Agent_Showrunner_Critic"
                env.shadow_critic_records.append(
                    ShadowCriticRecord(
                        gate_id="T-04/G-01-R1",
                        shadow_decision=critic_verdict.decision,
                        human_decision=None,
                        agreed=None,
                        rationale=critic_verdict.rationale,
                    )
                )

            if final_decision in {GateDecision.APROVADO, GateDecision.APROVADO_COM_CORTES}:
                conditions = (
                    ["Cortes aplicados"]
                    if final_decision is GateDecision.APROVADO_COM_CORTES
                    else []
                )
                self._record_g01(
                    env,
                    gate_id="T-04/G-01-R1",
                    task_id="T-04",
                    artifacts=["D-09:v001", "D-53B:v001", "D-08:v001"],
                    decision=final_decision,
                    approvers=[approver],
                    conditions=conditions,
                )
                break

            needs_human_m2 = env.autonomy_policy.requires_human_approval("T-04/G-01-R1")
            if str(final_decision) == GateDecision.REJEITADO.value and bool(
                reply.get("abort", False) if needs_human_m2 else False
            ):
                env.job_status = JobStatus.KILLED
                env.termination_reason = "Episódio abortado por #03 em T-04/G-01-R1."
                self.deps.db.update_episode_status(
                    ep.episode_id, status=JobStatus.KILLED, current_stage="M2"
                )
                return envelope_to_state(env)

            self._register_gate_rejection_and_check_breaker(
                env,
                gate_key="T-04/G-01-R1",
                origin_task="T-04",
                reason=f"Reprovação em T-04/G-01-R1 ({final_decision.value}).",
            )
            attempt += 1

        env.completed_stages.append("M2")
        return envelope_to_state(env)

    # ------------------------------------------------------------------
    # M3 — Storyboard, Keyframes, `G-01-R2` & Pre-Flight Cost Gate
    # ------------------------------------------------------------------

    def _node_m3_storyboard_keyframes(self, state: PipelineState) -> PipelineState:
        env = state_to_envelope(state)
        env.current_stage = "M3"
        ep = env.episode_input
        self.deps.db.update_episode_status(
            ep.episode_id, status=JobStatus.RUNNING, current_stage="M3"
        )

        attempt = 1
        while True:
            sb = self.deps.visual_director.plan_storyboard(env)
            if not self._apply_spend(
                env,
                cost_usd=sb.cost_usd,
                coq_category=CoQCategory.FIRST_PASS if attempt == 1 else CoQCategory.REWORK,
                provider="google_genai",
                model_id=env.config_fingerprint.llm_model_id,
                progress_ratio=0.35,
            ):
                return envelope_to_state(env)

            shots = [s.model_copy(deep=True) for s in sb.shots]

            # Validar prompts e gerar/ingerir keyframes antes de qualquer vídeo (Keyframe-First)
            while True:
                waiting_kf_shots: list[str] = []
                for idx, shot in enumerate(shots):
                    prompt_log = validate_visual_prompt(
                        shot.prompt,
                        is_video=True,
                        target_artifact=f"{ep.episode_id}:{shot.shot_id}:prompt",
                    )
                    self._record_g03(env, prompt_log)
                    if not prompt_log.pass_fail:
                        raise ValueError(
                            f"Prompt inválido em {shot.shot_id}: {' | '.join(prompt_log.errors)}"
                        )

                    if shot.keyframe_approved and shot.keyframe_uri:
                        continue

                    kf_key = build_idempotency_key(
                        ep.episode_id, shot.shot_id, "M3_KF", shot.attempt
                    )
                    cached = self.deps.db.begin_idempotent_call(
                        idempotency_key=kf_key,
                        episode_id=ep.episode_id,
                        shot_id=shot.shot_id,
                        stage="M3_KF",
                    )
                    if cached is not None and cached.result is not None:
                        shots[idx] = shot.model_copy(
                            update={
                                "keyframe_uri": cached.result.get("asset_path"),
                                "keyframe_sha256": cached.result.get("asset_sha256"),
                                "keyframe_approved": True,
                            }
                        )
                        continue

                    kf_res = self.deps.media_provider.generate_keyframe(
                        KeyframeRequest(
                            episode_id=ep.episode_id,
                            shot_id=shot.shot_id,
                            idempotency_key=kf_key,
                            prompt=shot.prompt,
                            reference_uris=shot.reference_uris,
                            seed=env.config_fingerprint.seed,
                        )
                    )
                    if kf_res.status is JobStatus.WAITING_DROPZONE:
                        waiting_kf_shots.append(shot.shot_id)
                        continue

                    self.deps.db.mark_idempotency_succeeded(
                        kf_key,
                        remote_job_id=kf_res.remote_job_id,
                        result={
                            "asset_path": kf_res.asset_path,
                            "asset_sha256": kf_res.asset_sha256,
                        },
                    )
                    if not self._apply_spend(
                        env,
                        cost_usd=kf_res.cost_usd,
                        coq_category=CoQCategory.FIRST_PASS,
                        provider=self.deps.media_provider.mode.value,
                        model_id=kf_res.model_id,
                        shot_id=shot.shot_id,
                        progress_ratio=0.40,
                    ):
                        return envelope_to_state(env)

                    shots[idx] = shot.model_copy(
                        update={
                            "keyframe_uri": kf_res.asset_path,
                            "keyframe_sha256": kf_res.asset_sha256,
                            "keyframe_approved": True,
                            "config_fingerprint": env.config_fingerprint,
                        }
                    )

                if not waiting_kf_shots:
                    break

                self._pause_for_hitl(
                    env,
                    macro_stage="M3",
                    gate_id="M3/FLOW_DROPZONE_KEYFRAMES",
                    summary=(
                        f"Aguardando keyframes em inbox_flow/ para planos: {waiting_kf_shots}"
                    ),
                    waiting_status=JobStatus.WAITING_DROPZONE,
                )

            # Gate determinístico G-01-R2 (Frame 0, janelas <= 4s, Mute-Test, 100% keyframes)
            pacing_log = validate_pacing_g01_r2(
                PacingGateInput(
                    target_artifact=f"{ep.episode_id}:D-11",
                    frame_zero_has_visible_action=sb.frame_zero_has_visible_action,
                    frame_zero_is_black_or_fade_in=sb.frame_zero_is_black_or_fade_in,
                    mute_test_first_5s_legible=sb.mute_test_first_5s_legible,
                    shots=[
                        PacingShotInput(
                            shot_id=s.shot_id,
                            duration_sec=s.duration_sec,
                            component=s.component,
                            pacing_mode=s.pacing_mode,
                            keyframe_approved=s.keyframe_approved,
                        )
                        for s in shots
                    ],
                )
            )
            self._record_g03(env, pacing_log)
            if not pacing_log.pass_fail:
                self._register_gate_rejection_and_check_breaker(
                    env,
                    gate_key="T-06/G-01-R2",
                    origin_task="T-06",
                    reason="; ".join(pacing_log.errors),
                )
                attempt += 1
                continue

            # Pre-Flight Cost Gate (Triângulo Invertido — comprime escopo antes de M4)
            preflight = self.deps.finops.run_preflight_cost_gate(
                episode_id=ep.episode_id,
                mode=ep.media_provider,
                shots=shots,
                config_fingerprint=env.config_fingerprint,
            )
            env.shots = preflight.compressed_shots
            env.fallback_25d_count = preflight.fallback_25d_count
            if preflight.g04_ticket is not None:
                env.g04_tickets.append(preflight.g04_ticket)

            if not preflight.passed:
                reply = self._pause_for_hitl(
                    env,
                    macro_stage="M3",
                    gate_id="T-13/PreFlightCostGate_G04",
                    summary=(
                        f"Pre-Flight Cost Gate excedeu trava G-04 (US$ "
                        f"{preflight.projected_total_usd:.2f} / "
                        f"teto US$ {preflight.hard_cap_usd:.2f})."
                    ),
                )
                if str(reply.get("decision", "REJEITADO")).upper() not in {
                    "APROVADO",
                    "APPROVE",
                    "OVERRIDE_RESERVE",
                }:
                    env.job_status = JobStatus.BLOCKED_FINOPS
                    env.termination_reason = "Pre-Flight Cost Gate bloqueado por #03."
                    self.deps.db.update_episode_status(
                        ep.episode_id, status=JobStatus.BLOCKED_FINOPS, current_stage="M3"
                    )
                    return envelope_to_state(env)

            # Shadow Critic + HITL G-01-R2
            critic_verdict = self.deps.critic.evaluate_gate(env, gate_id="T-06/G-01-R2")
            if not self._apply_spend(
                env,
                cost_usd=critic_verdict.cost_usd,
                coq_category=CoQCategory.APPRAISAL_QA,
                provider="google_genai",
                model_id=env.config_fingerprint.llm_model_id,
                progress_ratio=0.45,
            ):
                return envelope_to_state(env)

            if env.autonomy_policy.requires_human_approval("T-06/G-01-R2"):
                reply = self._pause_for_hitl(
                    env,
                    macro_stage="M3",
                    gate_id="T-06/G-01-R2",
                    summary="Revisão de Animatic/Keyframes + Pre-Flight Cost Gate.",
                    shadow_verdict=critic_verdict.decision,
                    shadow_rationale=critic_verdict.rationale,
                )
                human_decision = self._parse_gate_decision(reply.get("decision", "APROVADO"))
                agreed = human_decision == critic_verdict.decision
                env.shadow_critic_records.append(
                    ShadowCriticRecord(
                        gate_id="T-06/G-01-R2",
                        shadow_decision=critic_verdict.decision,
                        human_decision=human_decision,
                        agreed=agreed,
                        rationale=critic_verdict.rationale,
                    )
                )
                self.deps.graduation_tracker.shadow_total_comparisons += 1
                if agreed:
                    self.deps.graduation_tracker.shadow_agreements += 1
                final_decision = human_decision
                approver = "#03_EP"
            else:
                final_decision = critic_verdict.decision
                approver = "Agent_Showrunner_Critic"

            if final_decision in {GateDecision.APROVADO, GateDecision.APROVADO_COM_CORTES}:
                conditions = (
                    ["Cortes aplicados"]
                    if final_decision is GateDecision.APROVADO_COM_CORTES
                    else []
                )
                self._record_g01(
                    env,
                    gate_id="T-06/G-01-R2",
                    task_id="T-13",
                    artifacts=["D-11:v001", "D-13:v001"],
                    decision=final_decision,
                    approvers=[approver],
                    conditions=conditions,
                )
                break

            self._register_gate_rejection_and_check_breaker(
                env,
                gate_key="T-06/G-01-R2",
                origin_task="T-06",
                reason=f"Reprovação em T-06/G-01-R2 ({final_decision.value}).",
            )
            attempt += 1

        env.completed_stages.append("M3")
        return envelope_to_state(env)

    # ------------------------------------------------------------------
    # M4 — Geração de Vídeo Dual com Idempotência `UNKNOWN` & Dropzone Pause
    # ------------------------------------------------------------------

    def _node_m4_video_generation(self, state: PipelineState) -> PipelineState:
        env = state_to_envelope(state)
        env.current_stage = "M4"
        ep = env.episode_input
        self.deps.db.update_episode_status(
            ep.episode_id, status=JobStatus.RUNNING, current_stage="M4"
        )

        while True:
            waiting_dropzone_shots: list[str] = []
            unknown_shots: list[tuple[int, str, str | None]] = []

            for idx, shot in enumerate(env.shots):
                if shot.fallback_25d_used:
                    # Plano já convertido para 2.5D pelo Pre-Flight Cost Gate (US$ 0)
                    asset_uri = shot.keyframe_uri or f"jobs/{ep.episode_id}/25d_{shot.shot_id}.mp4"
                    sha = shot.keyframe_sha256 or hashlib.sha256(asset_uri.encode()).hexdigest()
                    env.shots[idx] = shot.model_copy(
                        update={
                            "status": JobStatus.COMPLETED,
                            "asset_path": asset_uri,
                            "asset_sha256": sha,
                            "config_fingerprint": env.config_fingerprint,
                        }
                    )
                    continue

                if shot.status is JobStatus.COMPLETED and shot.asset_path:
                    continue

                idem_key = build_idempotency_key(ep.episode_id, shot.shot_id, "M4", shot.attempt)
                shot = shot.model_copy(update={"idempotency_key": idem_key})
                env.shots[idx] = shot

                try:
                    cached = self.deps.db.begin_idempotent_call(
                        idempotency_key=idem_key,
                        episode_id=ep.episode_id,
                        shot_id=shot.shot_id,
                        stage="M4",
                        remote_job_id=shot.remote_job_id,
                    )
                except UnknownIdempotencyError:
                    rec = self.deps.db.get_idempotency_record(idem_key)
                    rem_id = rec.remote_job_id if rec is not None else shot.remote_job_id
                    unknown_shots.append((idx, idem_key, rem_id))
                    continue

                if cached is not None and cached.result is not None:
                    env.shots[idx] = shot.model_copy(
                        update={
                            "status": JobStatus.COMPLETED,
                            "asset_path": cached.result.get("asset_path"),
                            "asset_sha256": cached.result.get("asset_sha256"),
                            "remote_job_id": cached.remote_job_id,
                            "interaction_id": cached.result.get("interaction_id"),
                            "config_fingerprint": env.config_fingerprint,
                        }
                    )
                    continue

                try:
                    res = self.deps.media_provider.generate_video(
                        VideoShotRequest(
                            episode_id=ep.episode_id,
                            shot_id=shot.shot_id,
                            idempotency_key=idem_key,
                            prompt=shot.prompt,
                            duration_sec=shot.duration_sec,
                            keyframe_uri=shot.keyframe_uri,
                            reference_uris=shot.reference_uris,
                            seed=env.config_fingerprint.seed,
                        )
                    )
                except ProviderTimeoutError as exc:
                    # Regra Dura 5.2: Timeout NUNCA vira FAILED nem faz retry cego; marca UNKNOWN!
                    self.deps.db.mark_idempotency_unknown(
                        idem_key, remote_job_id=exc.remote_job_id
                    )
                    env.shots[idx] = shot.model_copy(
                        update={
                            "status": JobStatus.UNKNOWN,
                            "remote_job_id": exc.remote_job_id,
                        }
                    )
                    unknown_shots.append((idx, idem_key, exc.remote_job_id))
                    continue

                if res.status is JobStatus.WAITING_DROPZONE:
                    env.shots[idx] = shot.model_copy(
                        update={
                            "status": JobStatus.WAITING_DROPZONE,
                            "remote_job_id": res.remote_job_id,
                        }
                    )
                    waiting_dropzone_shots.append(shot.shot_id)
                    continue

                self.deps.db.mark_idempotency_succeeded(
                    idem_key,
                    remote_job_id=res.remote_job_id,
                    result={
                        "asset_path": res.asset_path,
                        "asset_sha256": res.asset_sha256,
                        "interaction_id": res.interaction_id,
                    },
                )
                if not self._apply_spend(
                    env,
                    cost_usd=res.cost_usd,
                    coq_category=CoQCategory.FIRST_PASS,
                    provider=self.deps.media_provider.mode.value,
                    model_id=res.model_id,
                    shot_id=shot.shot_id,
                    progress_ratio=0.60,
                ):
                    return envelope_to_state(env)

                env.shots[idx] = shot.model_copy(
                    update={
                        "status": JobStatus.COMPLETED,
                        "asset_path": res.asset_path,
                        "asset_sha256": res.asset_sha256,
                        "remote_job_id": res.remote_job_id,
                        "interaction_id": res.interaction_id,
                        "config_fingerprint": env.config_fingerprint,
                    }
                )

            if unknown_shots:
                self._pause_for_hitl(
                    env,
                    macro_stage="M4",
                    gate_id="M4/RECONCILE_UNKNOWN_TIMEOUT",
                    summary=(
                        "Timeout detectado em M4 — chaves marcadas como UNKNOWN. "
                        "Reconciliação obrigatória antes de qualquer reenvio."
                    ),
                    extra_interrupt_data={
                        "unknown_keys": [item[1] for item in unknown_shots]
                    },
                    waiting_status=JobStatus.UNKNOWN,
                )
                self._reconcile_m4_unknown_shots(env, unknown_shots)
                if env.job_status is JobStatus.BLOCKED_FINOPS:
                    return envelope_to_state(env)
                continue

            if waiting_dropzone_shots:
                self._pause_for_hitl(
                    env,
                    macro_stage="M4",
                    gate_id="M4/FLOW_DROPZONE_VIDEOS",
                    summary=(
                        f"outbox_flow/shot_manifest.json pronto. Aguardando MP4 em "
                        f"inbox_flow/ para: {waiting_dropzone_shots}"
                    ),
                    extra_interrupt_data={"waiting_shots": waiting_dropzone_shots},
                    waiting_status=JobStatus.WAITING_DROPZONE,
                )
                continue

            break

        env.completed_stages.append("M4")
        return envelope_to_state(env)

    def _reconcile_m4_unknown_shots(
        self,
        env: PipelineEnvelope,
        unknown_shots: list[tuple[int, str, str | None]],
    ) -> None:
        ep = env.episode_input
        for idx, idem_key, remote_job_id in unknown_shots:
            shot = env.shots[idx]
            reconciled = self.deps.media_provider.reconcile_job(
                episode_id=ep.episode_id,
                shot_id=shot.shot_id,
                idempotency_key=idem_key,
                remote_job_id=remote_job_id,
            )
            if reconciled.status is JobStatus.COMPLETED and reconciled.asset_path:
                self.deps.db.reconcile_unknown_call(
                    idem_key,
                    resolved_status=IdempotencyStatus.SUCCEEDED,
                    remote_job_id=reconciled.remote_job_id,
                    result={
                        "asset_path": reconciled.asset_path,
                        "asset_sha256": reconciled.asset_sha256,
                        "interaction_id": reconciled.interaction_id,
                    },
                )
                if not self._apply_spend(
                    env,
                    cost_usd=reconciled.cost_usd,
                    coq_category=CoQCategory.FIRST_PASS,
                    provider=self.deps.media_provider.mode.value,
                    model_id=reconciled.model_id,
                    shot_id=shot.shot_id,
                    progress_ratio=0.60,
                ):
                    return
                env.shots[idx] = shot.model_copy(
                    update={
                        "status": JobStatus.COMPLETED,
                        "asset_path": reconciled.asset_path,
                        "asset_sha256": reconciled.asset_sha256,
                        "remote_job_id": reconciled.remote_job_id,
                        "interaction_id": reconciled.interaction_id,
                        "config_fingerprint": env.config_fingerprint,
                    }
                )
            else:
                # Provedor confirmou não-execução -> libera próxima versão v{attempt+1}
                self.deps.db.reconcile_unknown_call(
                    idem_key,
                    resolved_status=IdempotencyStatus.FAILED,
                    remote_job_id=reconciled.remote_job_id,
                )
                next_attempt = shot.attempt + 1
                env.shots[idx] = shot.model_copy(
                    update={
                        "status": JobStatus.PENDING,
                        "attempt": next_attempt,
                        "idempotency_key": build_idempotency_key(
                            ep.episode_id, shot.shot_id, "M4", next_attempt
                        ),
                    }
                )

    # ------------------------------------------------------------------
    # M5 — QA de Continuidade & Escada `APPROVE -> TRIM_TAIL -> EDIT -> REGEN -> 2.5D`
    # ------------------------------------------------------------------

    def _node_m5_continuity_qa(self, state: PipelineState) -> PipelineState:
        env = state_to_envelope(state)
        env.current_stage = "M5"
        ep = env.episode_input
        self.deps.db.update_episode_status(
            ep.episode_id, status=JobStatus.RUNNING, current_stage="M5"
        )

        for idx in range(len(env.shots)):
            shot = env.shots[idx]
            if shot.fallback_25d_used:
                env.shots[idx] = shot.model_copy(
                    update={
                        "recovery_action": ShotRecoveryAction.FALLBACK_25D,
                        "qa_score": 1.0,
                    }
                )
                continue

            while True:
                shot = env.shots[idx]
                eval_res = self.deps.qa_guardian.evaluate_shot(shot, env)
                if not self._apply_spend(
                    env,
                    cost_usd=eval_res.cost_usd,
                    coq_category=CoQCategory.APPRAISAL_QA,
                    provider="google_genai",
                    model_id=env.config_fingerprint.llm_model_id,
                    shot_id=shot.shot_id,
                    progress_ratio=0.70,
                ):
                    return envelope_to_state(env)

                if eval_res.passed:
                    action = (
                        shot.recovery_action
                        if shot.recovery_action is not None
                        else ShotRecoveryAction.APPROVE
                    )
                    env.shots[idx] = shot.model_copy(
                        update={
                            "qa_score": eval_res.score,
                            "qa_critical_zero": False,
                            "recovery_action": action,
                        }
                    )
                    break

                # Degrau 1: TRIM_TAIL (US$ 0) se defeito só na cauda e duração restante >= 2.0s
                if (
                    eval_res.tail_only_defect
                    and not shot.trim_tail_applied
                    and (shot.duration_sec - 1.0) >= 2.0
                ):
                    env.shots[idx] = shot.model_copy(
                        update={
                            "duration_sec": round(shot.duration_sec - 1.0, 2),
                            "trim_tail_applied": True,
                            "recovery_action": ShotRecoveryAction.TRIM_TAIL,
                            "qa_error_code": eval_res.error_code,
                        }
                    )
                    continue

                # Degrau 2: CONVERSATIONAL_EDIT (1x, somente quando suportado ex.: gemini_api)
                if (
                    self.deps.media_provider.supports_conversational_edit
                    and not shot.conversational_edit_used
                    and shot.interaction_id
                ):
                    next_attempt = shot.attempt + 1
                    edit_key = build_idempotency_key(
                        ep.episode_id, shot.shot_id, "M5_EDIT", next_attempt
                    )
                    self.deps.db.begin_idempotent_call(
                        idempotency_key=edit_key,
                        episode_id=ep.episode_id,
                        shot_id=shot.shot_id,
                        stage="M5_EDIT",
                    )
                    edit_res = self.deps.media_provider.conversational_edit(
                        ConversationalEditRequest(
                            episode_id=ep.episode_id,
                            shot_id=shot.shot_id,
                            idempotency_key=edit_key,
                            previous_interaction_id=shot.interaction_id,
                            corrective_instruction=eval_res.corrective_instruction,
                        )
                    )
                    self.deps.db.mark_idempotency_succeeded(
                        edit_key,
                        remote_job_id=edit_res.remote_job_id,
                        result={
                            "asset_path": edit_res.asset_path,
                            "asset_sha256": edit_res.asset_sha256,
                            "interaction_id": edit_res.interaction_id,
                        },
                    )
                    if not self._apply_spend(
                        env,
                        cost_usd=edit_res.cost_usd,
                        coq_category=CoQCategory.REWORK,
                        provider=self.deps.media_provider.mode.value,
                        model_id=edit_res.model_id,
                        shot_id=shot.shot_id,
                        progress_ratio=0.72,
                    ):
                        return envelope_to_state(env)

                    env.shots[idx] = shot.model_copy(
                        update={
                            "attempt": next_attempt,
                            "idempotency_key": edit_key,
                            "conversational_edit_used": True,
                            "recovery_action": ShotRecoveryAction.CONVERSATIONAL_EDIT,
                            "asset_path": edit_res.asset_path or shot.asset_path,
                            "asset_sha256": edit_res.asset_sha256 or shot.asset_sha256,
                            "interaction_id": edit_res.interaction_id or shot.interaction_id,
                            "qa_error_code": eval_res.error_code,
                        }
                    )
                    continue

                # Degrau 3: REGENERATE dirigido (máx. 2x por plano)
                if shot.regenerate_attempts < MAX_REGENERATE_PER_SHOT:
                    next_attempt = shot.attempt + 1
                    regen_num = shot.regenerate_attempts + 1
                    regen_key = build_idempotency_key(
                        ep.episode_id, shot.shot_id, "M5_REGEN", next_attempt
                    )
                    updated_prompt = (
                        f"[FIX:{eval_res.error_code or 'QA_DEFECT'}] "
                        f"{eval_res.corrective_instruction} | {shot.prompt}"
                    )
                    self.deps.db.begin_idempotent_call(
                        idempotency_key=regen_key,
                        episode_id=ep.episode_id,
                        shot_id=shot.shot_id,
                        stage="M5_REGEN",
                    )
                    regen_res = self.deps.media_provider.generate_video(
                        VideoShotRequest(
                            episode_id=ep.episode_id,
                            shot_id=shot.shot_id,
                            idempotency_key=regen_key,
                            prompt=updated_prompt,
                            duration_sec=shot.duration_sec,
                            keyframe_uri=shot.keyframe_uri,
                            reference_uris=shot.reference_uris,
                            seed=env.config_fingerprint.seed,
                        )
                    )
                    if regen_res.status is JobStatus.WAITING_DROPZONE:
                        self._pause_for_hitl(
                            env,
                            macro_stage="M5",
                            gate_id=f"M5/DROPZONE_REGEN_{shot.shot_id}",
                            summary=f"Regeneração #{regen_num} solicitada para {shot.shot_id}.",
                            waiting_status=JobStatus.WAITING_DROPZONE,
                        )
                        regen_res = self.deps.media_provider.generate_video(
                            VideoShotRequest(
                                episode_id=ep.episode_id,
                                shot_id=shot.shot_id,
                                idempotency_key=regen_key,
                                prompt=updated_prompt,
                                duration_sec=shot.duration_sec,
                                keyframe_uri=shot.keyframe_uri,
                                reference_uris=shot.reference_uris,
                                seed=env.config_fingerprint.seed,
                            )
                        )

                    self.deps.db.mark_idempotency_succeeded(
                        regen_key,
                        remote_job_id=regen_res.remote_job_id,
                        result={
                            "asset_path": regen_res.asset_path,
                            "asset_sha256": regen_res.asset_sha256,
                            "interaction_id": regen_res.interaction_id,
                        },
                    )
                    if not self._apply_spend(
                        env,
                        cost_usd=regen_res.cost_usd,
                        coq_category=CoQCategory.REWORK,
                        provider=self.deps.media_provider.mode.value,
                        model_id=regen_res.model_id,
                        shot_id=shot.shot_id,
                        progress_ratio=0.74,
                    ):
                        return envelope_to_state(env)

                    env.shots[idx] = shot.model_copy(
                        update={
                            "attempt": next_attempt,
                            "regenerate_attempts": regen_num,
                            "idempotency_key": regen_key,
                            "prompt": updated_prompt,
                            "recovery_action": ShotRecoveryAction.REGENERATE,
                            "asset_path": regen_res.asset_path or shot.asset_path,
                            "asset_sha256": regen_res.asset_sha256 or shot.asset_sha256,
                            "interaction_id": regen_res.interaction_id or shot.interaction_id,
                            "qa_error_code": eval_res.error_code,
                        }
                    )
                    continue

                # Degrau 4: FALLBACK_25D (US$ 0 sobre o keyframe já aprovado)
                fallback_uri = shot.keyframe_uri or shot.asset_path or f"25d_{shot.shot_id}.mp4"
                fallback_sha = (
                    shot.keyframe_sha256
                    or shot.asset_sha256
                    or hashlib.sha256(fallback_uri.encode()).hexdigest()
                )
                env.shots[idx] = shot.model_copy(
                    update={
                        "fallback_25d_used": True,
                        "recovery_action": ShotRecoveryAction.FALLBACK_25D,
                        "asset_path": fallback_uri,
                        "asset_sha256": fallback_sha,
                        "qa_score": eval_res.score,
                        "qa_error_code": eval_res.error_code,
                    }
                )
                break

        env.fallback_25d_count = sum(1 for s in env.shots if s.fallback_25d_used)
        if env.fallback_25d_count > MAX_FALLBACK_25D_PER_EPISODE:
            ticket = ExceptionTicket(
                ticket_id=f"G04-25D-{uuid.uuid4().hex[:8].upper()}",
                priority=ExceptionPriority.P0,
                origin_task="T-25/VisualQCPass",
                impacted_tasks=["T-26", "T-31"],
                cost_schedule_impact=(
                    f"{env.fallback_25d_count} planos caíram em FALLBACK_25D "
                    f"(limite máximo por episódio: {MAX_FALLBACK_25D_PER_EPISODE})."
                ),
                cost_delta_usd=0.0,
                mitigation_plan=(
                    "Pausar episódio e deliberar com #03 (aceitar 2.5D extra ou regravar)."
                ),
            )
            env.g04_tickets.append(ticket)
            self.deps.db.append_governance_record(
                episode_id=ep.episode_id,
                artifact_class="G-04",
                artifact_id=ticket.ticket_id,
                payload=ticket,
                config_fingerprint=env.config_fingerprint,
            )
            return envelope_to_state(env)

        env.visual_qc_passed = True
        self._record_g01(
            env,
            gate_id="T-25/Visual_QC_Pass",
            task_id="T-25",
            artifacts=["D-41:v001"],
            decision=GateDecision.APROVADO,
            approvers=["Agent_Continuity_QA_Guardian"],
        )
        env.completed_stages.append("M5")
        return envelope_to_state(env)

    def _node_m5_fallback_hitl_gate(self, state: PipelineState) -> PipelineState:
        """Barreira HITL isolada pós-checkpoint de `M5` quando `> 2` planos caem em `2.5D`."""
        env = state_to_envelope(state)
        ep = env.episode_input
        reply = self._pause_for_hitl(
            env,
            macro_stage="M5",
            gate_id="T-25/G-04_MAX_FALLBACK_25D",
            summary=(
                f"{env.fallback_25d_count} planos em FALLBACK_25D "
                f"(> {MAX_FALLBACK_25D_PER_EPISODE})."
            ),
        )
        if str(reply.get("decision", "REJEITADO")).upper() in {"REJEITADO", "ABORT"}:
            env.job_status = JobStatus.FAILED
            env.termination_reason = "Excesso de FALLBACK_25D rejeitado por #03 em M5."
            self.deps.db.update_episode_status(
                ep.episode_id, status=JobStatus.FAILED, current_stage="M5"
            )
            return envelope_to_state(env)

        env.visual_qc_passed = True
        self._record_g01(
            env,
            gate_id="T-25/Visual_QC_Pass",
            task_id="T-25",
            artifacts=["D-41:v001"],
            decision=GateDecision.APROVADO,
            approvers=["#03_EP"],
        )
        if "M5" not in env.completed_stages:
            env.completed_stages.append("M5")
        return envelope_to_state(env)

    # ------------------------------------------------------------------
    # M6 — Voz PT-BR, Cama Musical & Mix (`T-10`, `T-11`, `T-28`–`T-30` / `G-03-R4`)
    # ------------------------------------------------------------------

    def _node_m6_voice_audio_mix(self, state: PipelineState) -> PipelineState:
        env = state_to_envelope(state)
        env.current_stage = "M6"
        ep = env.episode_input
        self.deps.db.update_episode_status(
            ep.episode_id, status=JobStatus.RUNNING, current_stage="M6"
        )

        attempt = 1
        while True:
            mix = self.deps.audio_engine.produce_and_mix(env)
            if not self._apply_spend(
                env,
                cost_usd=mix.cost_usd,
                coq_category=CoQCategory.FIRST_PASS if attempt == 1 else CoQCategory.REWORK,
                provider="audio_stack",
                model_id="tts-ptbr+ffmpeg-ebur128",
                progress_ratio=0.80,
            ):
                return envelope_to_state(env)

            audio_log = validate_social_audio(mix.audio_metrics)
            self._record_g03(env, audio_log)
            if audio_log.pass_fail:
                env.voice_track_uri = mix.voice_track_uri
                env.mixed_audio_uri = mix.mixed_audio_uri
                env.audio_qc_passed = True
                self._record_g01(
                    env,
                    gate_id="T-30/Audio_QC_Pass",
                    task_id="T-30",
                    artifacts=["D-23:v001", "D-44:v001", "D-47:v001"],
                    decision=GateDecision.APROVADO,
                    approvers=["Core_Editorial_Mastering_Engine"],
                )
                break

            self._register_gate_rejection_and_check_breaker(
                env,
                gate_key="T-30/G-03-R4",
                origin_task="T-30",
                reason="; ".join(audio_log.errors),
            )
            attempt += 1

        env.completed_stages.append("M6")
        return envelope_to_state(env)

    # ------------------------------------------------------------------
    # M7 — Edição, Legendas Cinéticas `D-43B` (`G-03-R3`), `D-48B` & `T-31` HITL
    # ------------------------------------------------------------------

    def _node_m7_editorial_master(self, state: PipelineState) -> PipelineState:
        env = state_to_envelope(state)
        env.current_stage = "M7"
        ep = env.episode_input

        if not (env.visual_qc_passed and env.audio_qc_passed):
            raise RuntimeError(
                "M7 exige sincronização verde de Visual_QC_Pass (M5) e Audio_QC_Pass (M6)."
            )

        self.deps.db.update_episode_status(
            ep.episode_id, status=JobStatus.RUNNING, current_stage="M7"
        )

        attempt = 1
        while True:
            master_out = self.deps.mastering_engine.master_episode(env)
            r3_log = validate_safe_zone_9x16(master_out.safe_zone_metrics)
            self._record_g03(env, r3_log)
            if not r3_log.pass_fail:
                self._register_gate_rejection_and_check_breaker(
                    env,
                    gate_key="T-31/G-03-R3",
                    origin_task="T-31",
                    reason="; ".join(r3_log.errors),
                )
                attempt += 1
                continue

            # Confirma trava is_ai_generated: True no D-48B
            assert master_out.handover_pack.ai_disclosure.is_ai_generated is True
            env.master_video_uri = master_out.master_video_uri
            env.master_video_sha256 = master_out.master_video_sha256
            env.handover_pack = master_out.handover_pack

            self.deps.db.append_governance_record(
                episode_id=ep.episode_id,
                artifact_class="D-48B",
                artifact_id=f"D-48B:{ep.episode_id}",
                payload=master_out.handover_pack,
                config_fingerprint=env.config_fingerprint,
            )

            if env.autonomy_policy.requires_human_approval("T-31/Master_Release"):
                reply = self._pause_for_hitl(
                    env,
                    macro_stage="M7",
                    gate_id="T-31/Master_Release",
                    summary="Aprovação final do Master MP4 1080x1920 (D-48) + Handover D-48B.",
                    shadow_verdict=GateDecision.APROVADO,
                    shadow_rationale="G-03-R3 e G-03-R4 100% verdes.",
                )
                decision = self._parse_gate_decision(reply.get("decision", "APROVADO"))
                approver = "#03_EP"
            else:
                decision = GateDecision.APROVADO
                approver = "AUTO_STAGE_3"

            if decision in {GateDecision.APROVADO, GateDecision.APROVADO_COM_CORTES}:
                conditions = (
                    ["Cortes aplicados"] if decision is GateDecision.APROVADO_COM_CORTES else []
                )
                self._record_g01(
                    env,
                    gate_id="T-31/Master_Release",
                    task_id="T-31",
                    artifacts=["D-48:v001", "D-48B:v001", "D-43B:v001"],
                    decision=decision,
                    approvers=[approver],
                    conditions=conditions,
                )
                break

            self._register_gate_rejection_and_check_breaker(
                env,
                gate_key="T-31/Master_Release",
                origin_task="T-31",
                reason=f"Master Release reprovado ({decision.value}).",
            )
            attempt += 1

        env.completed_stages.append("M7")
        return envelope_to_state(env)

    # ------------------------------------------------------------------
    # M8 — Publicação Idempotente (`UNKNOWN`), Archive `SHA-256`, `T-32B` & Graduação
    # ------------------------------------------------------------------

    def _node_m8_publish_archive_aar(self, state: PipelineState) -> PipelineState:
        env = state_to_envelope(state)
        env.current_stage = "M8"
        ep = env.episode_input
        assert env.handover_pack is not None

        self.deps.db.update_episode_status(
            ep.episode_id, status=JobStatus.RUNNING, current_stage="M8"
        )

        pub_attempt = 1
        while env.published_media_id is None:
            pub_key = build_idempotency_key(ep.episode_id, "MASTER", "M8_PUBLISH", pub_attempt)
            try:
                cached = self.deps.db.begin_idempotent_call(
                    idempotency_key=pub_key,
                    episode_id=ep.episode_id,
                    shot_id="MASTER",
                    stage="M8_PUBLISH",
                )
            except UnknownIdempotencyError:
                rec = self.deps.db.get_idempotency_record(pub_key)
                self._pause_for_hitl(
                    env,
                    macro_stage="M8",
                    gate_id="M8/RECONCILE_PUBLISH_UNKNOWN",
                    summary=(
                        f"Timeout em media_publish ({pub_key} em UNKNOWN). "
                        "Reconciliação obrigatória para evitar postagem duplicada."
                    ),
                    extra_interrupt_data={"unknown_key": pub_key},
                    waiting_status=JobStatus.UNKNOWN,
                )
                pub_rec = self.deps.publisher.reconcile_publish(
                    episode_id=ep.episode_id,
                    idempotency_key=pub_key,
                    remote_job_id=rec.remote_job_id if rec is not None else None,
                )
                if pub_rec is not None:
                    self.deps.db.reconcile_unknown_call(
                        pub_key,
                        resolved_status=IdempotencyStatus.SUCCEEDED,
                        remote_job_id=pub_rec.remote_job_id,
                        result={
                            "published_media_id": pub_rec.published_media_id,
                            "hold_rate_3s": pub_rec.post_publish_3s_hold_rate,
                        },
                    )
                    env.published_media_id = pub_rec.published_media_id
                    env.post_publish_3s_hold_rate = pub_rec.post_publish_3s_hold_rate
                else:
                    self.deps.db.reconcile_unknown_call(
                        pub_key,
                        resolved_status=IdempotencyStatus.FAILED,
                    )
                    pub_attempt += 1
                continue

            if cached is not None and cached.result is not None:
                env.published_media_id = str(cached.result["published_media_id"])
                env.post_publish_3s_hold_rate = float(cached.result.get("hold_rate_3s", 0.68))
                break

            try:
                pub_res = self.deps.publisher.publish_resumable(
                    episode_id=ep.episode_id,
                    idempotency_key=pub_key,
                    handover=env.handover_pack,
                )
            except ProviderTimeoutError as exc:
                self.deps.db.mark_idempotency_unknown(
                    pub_key, remote_job_id=exc.remote_job_id
                )
                continue

            self.deps.db.mark_idempotency_succeeded(
                pub_key,
                remote_job_id=pub_res.remote_job_id,
                result={
                    "published_media_id": pub_res.published_media_id,
                    "hold_rate_3s": pub_res.post_publish_3s_hold_rate,
                },
            )
            env.published_media_id = pub_res.published_media_id
            env.post_publish_3s_hold_rate = pub_res.post_publish_3s_hold_rate

        # Cold Archive SHA-256 (D-50)
        archive_seed = (
            f"{ep.episode_id}:{env.master_video_sha256}:{env.published_media_id}:"
            f"{env.config_fingerprint.git_commit}"
        )
        env.archive_bundle_sha256 = hashlib.sha256(archive_seed.encode("utf-8")).hexdigest()

        # Persiste encerramento e métrica T-32B no SQLite (libera slot de WIP)
        self.deps.db.update_episode_status(
            ep.episode_id,
            status=JobStatus.COMPLETED,
            current_stage="M8",
            hold_rate_3s=env.post_publish_3s_hold_rate,
        )

        # Avaliação de First-Pass Yield, Graduação HITL (1->2->3) e Circuit Breaker Rollback
        self._evaluate_autonomy_lifecycle(env)

        self._record_g01(
            env,
            gate_id="T-32/Project_Close",
            task_id="T-32B",
            artifacts=["D-50:v001", "D-51:v001", "D-52:v001", "D-67:v001"],
            decision=GateDecision.APROVADO,
            approvers=["Core_DAG_Orchestrator"],
        )
        env.job_status = JobStatus.COMPLETED
        env.completed_stages.append("M8")
        return envelope_to_state(env)

    def _evaluate_autonomy_lifecycle(self, env: PipelineEnvelope) -> None:
        ep = env.episode_input
        tracker = self.deps.graduation_tracker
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

        recent_holds = self.deps.db.get_recent_hold_rates(ep.program_id, limit=5)
        tier = self.deps.finops.tier_for(ep.media_provider)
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
            self.deps.notifier.send_alert(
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

    @staticmethod
    def _parse_gate_decision(raw: Any) -> GateDecision:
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


__all__ = [
    "AudioEnginePort",
    "AudioMixOutput",
    "ContinuityQAPort",
    "CoreDAGOrchestrator",
    "EditorialMasteringPort",
    "GraduationMetricsTracker",
    "MACRO_STAGE_TASK_MAP",
    "MAX_NO_CONFLICT_FAILURES_M2",
    "MAX_REGENERATE_PER_SHOT",
    "MasteringOutput",
    "OrchestratorDependencies",
    "PublishResult",
    "PublisherPort",
    "QAEvaluation",
    "ScreenwriterOutput",
    "ScreenwriterPort",
    "ShadowCriticVerdict",
    "ShowrunnerCriticPort",
    "StoryboardOutput",
    "VisualDirectorPort",
    "WIPLimitExceededError",
    "build_cpm_dag",
    "build_default_handover_pack",
]
