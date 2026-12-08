"""Entrada de episódio (`D-00A/B/C`), `ShotState` e `PipelineState` serializável do LangGraph."""

from __future__ import annotations

import re
from typing import Any, TypedDict, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.domain.canon import CanonStateLedger
from src.domain.enums import (
    BeatComponent,
    EndingStrategy,
    ExecutionProfile,
    GateDecision,
    JobStatus,
    MediaProviderMode,
    PacingMode,
    ShotRecoveryAction,
)
from src.domain.governance import (
    AssumptionLog,
    AutonomyPolicy,
    ConfigFingerprint,
    ExceptionTicket,
    GateDecisionRecord,
    LegalAccessRecord,
    ReviewRevisionList,
    RiskRegister,
    TechnicalControlLog,
)
from src.domain.handover import DistributionHandoverPack
from src.domain.retention import RetentionBlueprint

_IDEMPOTENCY_KEY_RE = re.compile(r"^[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+:v[1-9][0-9]*$")


def build_idempotency_key(episode_id: str, shot_id: str, stage: str, attempt: int) -> str:
    """Constroi chave canônica `{episode_id}:{shot_id}:{stage}:v{attempt}` (Doc 09 Seção 5.2)."""
    if attempt < 1:
        raise ValueError(f"attempt deve ser >= 1 (recebido {attempt}).")
    key = f"{episode_id.strip()}:{shot_id.strip()}:{stage.strip()}:v{attempt}"
    if not _IDEMPOTENCY_KEY_RE.match(key):
        raise ValueError(f"Chave de idempotência malformada: {key!r}")
    return key


class EpisodeInput(BaseModel):
    """`D-00A/B/C` — Parâmetros de abertura e configuração de execução de um episódio."""

    model_config = ConfigDict(extra="forbid")

    program_id: str = Field(min_length=2)
    episode_id: str = Field(min_length=2)
    source_text_path: str = Field(min_length=1)
    execution_profile: ExecutionProfile = ExecutionProfile.PROFILE_REEL_VIRAL
    media_provider: MediaProviderMode = MediaProviderMode.FLOW_DROPZONE
    ending_strategy: EndingStrategy = EndingStrategy.SERIAL_CLIFFHANGER
    duration_target_sec: int = Field(default=55, ge=15, le=120)
    is_self_owned_ip: bool = True
    third_party_ip_license_ref: str | None = None
    audio_commercial_license_ref: str = Field(default="G-05#LIC-AUDIO-COMMERCIAL")


class ShotState(BaseModel):
    """Estado rastreável e idempotente de um plano individual através de `M3`–`M5`."""

    model_config = ConfigDict(extra="forbid")

    shot_id: str = Field(min_length=2)
    beat_id: str = Field(default="B01", min_length=2)
    component: BeatComponent = BeatComponent.PROGRESSAO
    pacing_mode: PacingMode = PacingMode.HIGH_ENERGY
    prompt: str = Field(default="", min_length=0)
    reference_uris: list[str] = Field(default_factory=list)
    status: JobStatus = JobStatus.PENDING
    idempotency_key: str
    attempt: int = Field(default=1, ge=1)
    regenerate_attempts: int = Field(default=0, ge=0)
    conversational_edit_used: bool = False
    trim_tail_applied: bool = False
    duration_sec: float = Field(gt=0.0)
    is_hero_shot: bool = False
    keyframe_uri: str | None = None
    keyframe_sha256: str | None = None
    keyframe_approved: bool = False
    recovery_action: ShotRecoveryAction | None = None
    fallback_25d_used: bool = False
    remote_job_id: str | None = None
    interaction_id: str | None = None
    asset_path: str | None = None
    asset_sha256: str | None = None
    qa_score: float | None = Field(default=None, ge=0.0, le=1.0)
    qa_critical_zero: bool = False
    qa_tail_only_defect: bool = False
    qa_error_code: str | None = None
    config_fingerprint: ConfigFingerprint | None = None

    @field_validator("idempotency_key")
    @classmethod
    def _validate_idempotency_key(cls, value: str) -> str:
        cleaned = value.strip()
        if not _IDEMPOTENCY_KEY_RE.match(cleaned):
            raise ValueError(
                f"idempotency_key inválida: {value!r}. "
                "Formato exigido: '{episode_id}:{shot_id}:{stage}:v{attempt}'."
            )
        return cleaned


class ShadowCriticRecord(BaseModel):
    """Veredicto registrado pelo `Agent_Showrunner_Critic` em *Shadow Mode*."""

    model_config = ConfigDict(extra="forbid")

    gate_id: str = Field(min_length=2)
    shadow_decision: GateDecision
    human_decision: GateDecision | None = None
    agreed: bool | None = None
    rationale: str = Field(min_length=3)


class PipelineEnvelope(BaseModel):
    """Modelo Pydantic validado do estado completo do pipeline (serializável para JSON)."""

    model_config = ConfigDict(extra="forbid")

    episode_input: EpisodeInput
    current_stage: str = "M1"
    job_status: JobStatus = JobStatus.PENDING
    config_fingerprint: ConfigFingerprint
    autonomy_policy: AutonomyPolicy = Field(default_factory=AutonomyPolicy)

    canon_ledger: CanonStateLedger | None = None
    retention_blueprint: RetentionBlueprint | None = None
    fountain_script: str | None = None
    assumption_log: AssumptionLog | None = None
    risk_register: RiskRegister | None = None
    ip_clearance_record: LegalAccessRecord | None = None

    shots: list[ShotState] = Field(default_factory=list)
    fallback_25d_count: int = Field(default=0, ge=0)

    visual_qc_passed: bool = False
    audio_qc_passed: bool = False
    voice_track_uri: str | None = None
    mixed_audio_uri: str | None = None
    master_video_uri: str | None = None
    master_video_sha256: str | None = None
    handover_pack: DistributionHandoverPack | None = None

    published_media_id: str | None = None
    archive_bundle_sha256: str | None = None
    post_publish_3s_hold_rate: float | None = Field(default=None, ge=0.0, le=1.0)

    total_spent_usd: float = Field(default=0.0, ge=0.0)
    total_spent_brl: float = Field(default=0.0, ge=0.0)
    cpi: float = Field(default=1.0, ge=0.0)
    finops_alerts: list[str] = Field(default_factory=list)

    g01_records: list[GateDecisionRecord] = Field(default_factory=list)
    g02_records: list[ReviewRevisionList] = Field(default_factory=list)
    g03_logs: list[TechnicalControlLog] = Field(default_factory=list)
    g04_tickets: list[ExceptionTicket] = Field(default_factory=list)
    g05_records: list[LegalAccessRecord] = Field(default_factory=list)

    gate_rejections: dict[str, int] = Field(default_factory=dict)
    m2_no_conflict_failures: int = Field(default=0, ge=0)
    shadow_critic_records: list[ShadowCriticRecord] = Field(default_factory=list)
    completed_stages: list[str] = Field(default_factory=list)
    termination_reason: str | None = None


class PipelineState(TypedDict, total=False):
    """`State` tipado e 100% JSON-serializável consumido pelos nós do `StateGraph` LangGraph."""

    episode_input: dict[str, Any]
    current_stage: str
    job_status: str
    config_fingerprint: dict[str, Any]
    autonomy_policy: dict[str, Any]

    canon_ledger: dict[str, Any] | None
    retention_blueprint: dict[str, Any] | None
    fountain_script: str | None
    assumption_log: dict[str, Any] | None
    risk_register: dict[str, Any] | None
    ip_clearance_record: dict[str, Any] | None

    shots: list[dict[str, Any]]
    fallback_25d_count: int

    visual_qc_passed: bool
    audio_qc_passed: bool
    voice_track_uri: str | None
    mixed_audio_uri: str | None
    master_video_uri: str | None
    master_video_sha256: str | None
    handover_pack: dict[str, Any] | None

    published_media_id: str | None
    archive_bundle_sha256: str | None
    post_publish_3s_hold_rate: float | None

    total_spent_usd: float
    total_spent_brl: float
    cpi: float
    finops_alerts: list[str]

    g01_records: list[dict[str, Any]]
    g02_records: list[dict[str, Any]]
    g03_logs: list[dict[str, Any]]
    g04_tickets: list[dict[str, Any]]
    g05_records: list[dict[str, Any]]

    gate_rejections: dict[str, int]
    m2_no_conflict_failures: int
    shadow_critic_records: list[dict[str, Any]]
    completed_stages: list[str]
    termination_reason: str | None


def envelope_to_state(envelope: PipelineEnvelope) -> PipelineState:
    """Serializa `PipelineEnvelope` validado para dicionário JSON puro compatível com SQLite."""
    dumped: dict[str, Any] = envelope.model_dump(mode="json")
    return cast(PipelineState, dumped)


def state_to_envelope(state: PipelineState | dict[str, Any]) -> PipelineEnvelope:
    """Hidrata e valida `PipelineEnvelope` a partir do estado bruto do LangGraph."""
    return PipelineEnvelope.model_validate(dict(state))
