"""Schemas PMBOK® 8 (`G-01`..`G-06`, `D-01B`), `ConfigFingerprint` e `AutonomyPolicy`."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.domain.enums import (
    AutonomyStage,
    ExceptionPriority,
    GateDecision,
    HITLChannel,
    LegalAccessStatus,
    MediaProviderMode,
    ReviewSeverity,
    ReviewStatus,
    RiskStatus,
    RiskType,
)


def _utc_now() -> datetime:
    return datetime.now(tz=UTC)


class ConfigFingerprint(BaseModel):
    """Impressão digital de configuração obrigatória em artefatos `D-XX` (Doc 09 Seção 5.4)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    git_commit: str = Field(min_length=7, max_length=64)
    prompt_template_version: str = Field(min_length=1)
    llm_model_id: str = Field(min_length=1)
    media_provider_mode: MediaProviderMode
    media_model_id: str = Field(min_length=1)
    seed: int | None = Field(default=None, ge=0)
    ffmpeg_version: str = Field(min_length=1)


class GateDecisionRecord(BaseModel):
    """`G-01` — Registro Oficial de Portão / Aprovação que desbloqueia o DAG."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["G-01"] = "G-01"
    gate_id: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    artifact_versions: list[str] = Field(min_length=1)
    decision: GateDecision
    approvers: list[str] = Field(min_length=1)
    timestamp: datetime = Field(default_factory=_utc_now)
    conditions: list[str] = Field(default_factory=list)
    config_fingerprint: ConfigFingerprint | None = None

    @model_validator(mode="after")
    def _validate_non_empty_entries(self) -> GateDecisionRecord:
        if any(not v.strip() for v in self.artifact_versions):
            raise ValueError("artifact_versions não pode conter entradas vazias.")
        if any(not a.strip() for a in self.approvers):
            raise ValueError("approvers não pode conter entradas vazias.")
        if self.decision is GateDecision.APROVADO_COM_CORTES and not self.conditions:
            raise ValueError(
                "Decisão APROVADO_COM_CORTES exige pelo menos uma condição registrada."
            )
        return self


class ReviewRevisionItem(BaseModel):
    """Item acionável de revisão dentro de uma lista `G-02`."""

    model_config = ConfigDict(extra="forbid")

    shot_or_asset_id: str = Field(min_length=1)
    timecode_or_frame: str = Field(min_length=1)
    severity: ReviewSeverity
    note: str = Field(min_length=3)
    drawover_ref: str | None = None
    status: ReviewStatus = ReviewStatus.ABERTA


class ReviewRevisionList(BaseModel):
    """`G-02` — Atas de Revisão, Dailies e Listas de Alteração."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["G-02"] = "G-02"
    review_id: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    round_number: int = Field(default=1, ge=1)
    items: list[ReviewRevisionItem] = Field(min_length=1)
    timestamp: datetime = Field(default_factory=_utc_now)

    @property
    def open_critical_count(self) -> int:
        """Retorna quantidade de itens abertos de severidade CRITICA."""
        return sum(
            1
            for item in self.items
            if item.status is ReviewStatus.ABERTA and item.severity is ReviewSeverity.CRITICA
        )


class TechnicalControlLog(BaseModel):
    """`G-03` — Log determinístico zero-LLM de Sanity Check, Calibração e QC."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["G-03"] = "G-03"
    check_id: str = Field(min_length=1)
    validator_tool: str = Field(min_length=1)
    target_artifact: str = Field(min_length=1)
    pass_fail: bool
    metrics: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=_utc_now)

    @model_validator(mode="after")
    def _validate_pass_fail_consistency(self) -> TechnicalControlLog:
        if not self.pass_fail and not self.errors:
            raise ValueError("TechnicalControlLog com pass_fail=False exige ao menos um erro.")
        if self.pass_fail and self.errors:
            raise ValueError("TechnicalControlLog com pass_fail=True não pode conter errors.")
        return self


class ExceptionTicket(BaseModel):
    """`G-04` — Tíquete de Exceção, Change Request, Bloqueio FinOps (90%) ou Re-Baseline."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["G-04"] = "G-04"
    ticket_id: str = Field(min_length=1)
    priority: ExceptionPriority
    origin_task: str = Field(min_length=1)
    impacted_tasks: list[str] = Field(min_length=1)
    cost_schedule_impact: str = Field(min_length=3)
    cost_delta_usd: float = Field(default=0.0, ge=0.0)
    mitigation_plan: str = Field(min_length=3)
    approval_ref: str | None = None
    timestamp: datetime = Field(default_factory=_utc_now)


class LegalAccessRecord(BaseModel):
    """`G-05` — Registro Contratual, Licenças Comerciais (IP/Voz/Música) e Controle de Acesso."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["G-05"] = "G-05"
    record_id: str = Field(min_length=1)
    entity_or_asset: str = Field(min_length=1)
    rights_scope: str = Field(min_length=3)
    commercial_use_allowed: bool = True
    expiration_date: date | None = None
    access_status: LegalAccessStatus = LegalAccessStatus.ATIVO
    license_proof_uri: str | None = None
    timestamp: datetime = Field(default_factory=_utc_now)


class RiskEntry(BaseModel):
    """Entrada individual do `Risk_Register` (`G-06` — ameaça ou oportunidade)."""

    model_config = ConfigDict(extra="forbid")

    risk_id: str = Field(min_length=2)
    risk_type: RiskType
    title: str = Field(min_length=3)
    trigger: str = Field(min_length=3)
    pre_approved_response: str = Field(min_length=3)
    owner: str = Field(min_length=1)
    status: RiskStatus = RiskStatus.OPEN


class RiskRegister(BaseModel):
    """`G-06` — Registro contínuo de riscos e oportunidades (Doc 09 Seção 5.3)."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["G-06"] = "G-06"
    program_id: str = Field(min_length=1)
    entries: list[RiskEntry] = Field(min_length=1)
    updated_at: datetime = Field(default_factory=_utc_now)

    @model_validator(mode="after")
    def _validate_unique_risk_ids(self) -> RiskRegister:
        ids = [entry.risk_id for entry in self.entries]
        if len(ids) != len(set(ids)):
            raise ValueError("RiskRegister não pode conter risk_id duplicados.")
        return self


class AssumptionEntry(BaseModel):
    """Premissa operacional/financeira registrada na abertura (`T-01`)."""

    model_config = ConfigDict(extra="forbid")

    assumption_id: str = Field(min_length=2)
    category: str = Field(min_length=2)
    statement: str = Field(min_length=5)
    validation_method: str = Field(min_length=3)
    owner: str = Field(min_length=1)
    validated: bool = False


class AssumptionLog(BaseModel):
    """`D-01B` — Registro de Premissas de custo, taxas, cotas e hardware (Doc 09 Seção 5.3)."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["D-01B"] = "D-01B"
    program_id: str = Field(min_length=1)
    assumptions: list[AssumptionEntry] = Field(min_length=1)
    created_at: datetime = Field(default_factory=_utc_now)

    @model_validator(mode="after")
    def _validate_unique_assumption_ids(self) -> AssumptionLog:
        ids = [item.assumption_id for item in self.assumptions]
        if len(ids) != len(set(ids)):
            raise ValueError("AssumptionLog não pode conter assumption_id duplicados.")
        return self


class Stage2GraduationCriteria(BaseModel):
    """Critérios objetivos de graduação Estágio 1 -> Estágio 2 (Doc 08 Seção 5.1)."""

    model_config = ConfigDict(extra="forbid")

    consecutive_first_pass_approvals: int = Field(default=5, ge=1)
    shadow_critic_agreement_rate_min: float = Field(default=0.90, ge=0.0, le=1.0)
    post_publish_3s_hold_rate_avg_min: float = Field(default=0.60, ge=0.0, le=1.0)


class Stage3GraduationCriteria(BaseModel):
    """Critérios objetivos de graduação Estágio 2 -> Estágio 3 Full Auto (Doc 08 Seção 5.1)."""

    model_config = ConfigDict(extra="forbid")

    consecutive_t31_first_pass_approvals: int = Field(default=5, ge=1)
    zero_visual_or_audio_qc_escapes: bool = True


class CircuitBreakerPolicy(BaseModel):
    """Regras automáticas de rollback para `STAGE_1_CALIBRATION_HITL` (Doc 08 Seção 5.1)."""

    model_config = ConfigDict(extra="forbid")

    hold_rate_3s_floor: float = Field(default=0.45, ge=0.0, le=1.0)
    consecutive_low_hold_reels: int = Field(default=2, ge=1)
    finops_hard_stop_pct: float = Field(default=0.90, gt=0.0, le=1.0)
    max_internal_rejection_rounds: int = Field(default=3, ge=1)


class AutonomyPolicy(BaseModel):
    """Máquina de estados de graduação `HITL -> Autônomo` com Shadow Critic e Circuit Breaker."""

    model_config = ConfigDict(extra="forbid")

    current_stage: AutonomyStage = AutonomyStage.STAGE_1_CALIBRATION_HITL
    human_gates_stage_1: list[str] = Field(
        default_factory=lambda: ["T-04/G-01-R1", "T-06/G-01-R2", "T-31/Master_Release"],
        min_length=1,
    )
    hitl_notification_channels: list[HITLChannel] = Field(
        default_factory=lambda: [HITLChannel.TELEGRAM, HITLChannel.WHATSAPP],
        min_length=1,
    )
    shadow_critic_enabled: bool = True
    graduation_criteria_to_stage_2: Stage2GraduationCriteria = Field(
        default_factory=Stage2GraduationCriteria
    )
    graduation_criteria_to_stage_3_full_auto: Stage3GraduationCriteria = Field(
        default_factory=Stage3GraduationCriteria
    )
    circuit_breaker: CircuitBreakerPolicy = Field(default_factory=CircuitBreakerPolicy)

    def requires_human_approval(self, gate_key: str) -> bool:
        """Indica se o portão informado exige aprovação humana `#03` no estágio atual."""
        if self.current_stage is AutonomyStage.STAGE_1_CALIBRATION_HITL:
            return gate_key in self.human_gates_stage_1
        if self.current_stage is AutonomyStage.STAGE_2_SEMI_AUTO:
            return gate_key == "T-31/Master_Release"
        return False

    def can_graduate_to_stage_2(
        self,
        *,
        consecutive_first_pass_approvals: int,
        shadow_critic_agreement_rate: float,
        post_publish_3s_hold_rate_avg: float,
    ) -> bool:
        """Avalia se todas as métricas de saída do Estágio 1 foram atendidas."""
        if self.current_stage is not AutonomyStage.STAGE_1_CALIBRATION_HITL:
            return False
        c = self.graduation_criteria_to_stage_2
        return (
            consecutive_first_pass_approvals >= c.consecutive_first_pass_approvals
            and shadow_critic_agreement_rate >= c.shadow_critic_agreement_rate_min
            and post_publish_3s_hold_rate_avg >= c.post_publish_3s_hold_rate_avg_min
        )

    def can_graduate_to_stage_3(
        self,
        *,
        consecutive_t31_first_pass_approvals: int,
        qc_escapes_count: int,
    ) -> bool:
        """Avalia se todas as métricas de saída do Estágio 2 foram atendidas."""
        if self.current_stage is not AutonomyStage.STAGE_2_SEMI_AUTO:
            return False
        c = self.graduation_criteria_to_stage_3_full_auto
        if c.zero_visual_or_audio_qc_escapes and qc_escapes_count > 0:
            return False
        return consecutive_t31_first_pass_approvals >= c.consecutive_t31_first_pass_approvals

    def evaluate_circuit_breaker(
        self,
        *,
        recent_3s_hold_rates: list[float],
        finops_consumption_pct: float,
        internal_rejection_rounds: int,
    ) -> list[str]:
        """Retorna lista de gatilhos disparados que exigem rollback para Estágio 1."""
        reasons: list[str] = []
        cb = self.circuit_breaker

        if len(recent_3s_hold_rates) >= cb.consecutive_low_hold_reels:
            tail = recent_3s_hold_rates[-cb.consecutive_low_hold_reels :]
            if all(rate < cb.hold_rate_3s_floor for rate in tail):
                reasons.append(
                    f"3s_hold_rate abaixo de {cb.hold_rate_3s_floor:.0%} em "
                    f"{cb.consecutive_low_hold_reels} Reels consecutivos."
                )

        if finops_consumption_pct >= cb.finops_hard_stop_pct:
            reasons.append(
                f"Consumo FinOps ({finops_consumption_pct:.0%}) atingiu/excedeu teto "
                f"G-04 ({cb.finops_hard_stop_pct:.0%})."
            )

        if internal_rejection_rounds >= cb.max_internal_rejection_rounds:
            reasons.append(
                f"Atingidas {internal_rejection_rounds} rodadas de reprovação interna "
                f"(limite anti-loop: {cb.max_internal_rejection_rounds})."
            )

        return reasons
