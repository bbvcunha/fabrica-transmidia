"""`Core_DAG_Orchestrator`: LangGraph 8 Macro-Estágios, SQLite WAL, `UNKNOWN` e Circuit Breaker."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from src.orchestrator.db import (
    FinOpsTransactionRow,
    IdempotencyRecord,
    IdempotencyStatus,
    OrchestratorDB,
    UnknownIdempotencyError,
    WIPLimitExceededError,
    open_wal_connection,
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

if TYPE_CHECKING:
    from src.orchestrator.graph import (
        MACRO_STAGE_TASK_MAP,
        MAX_NO_CONFLICT_FAILURES_M2,
        MAX_REGENERATE_PER_SHOT,
        AudioEnginePort,
        AudioMixOutput,
        ContinuityQAPort,
        CoreDAGOrchestrator,
        EditorialMasteringPort,
        GraduationMetricsTracker,
        MasteringOutput,
        OrchestratorDependencies,
        PublisherPort,
        PublishResult,
        QAEvaluation,
        ScreenwriterOutput,
        ScreenwriterPort,
        ShadowCriticVerdict,
        ShowrunnerCriticPort,
        StoryboardOutput,
        VisualDirectorPort,
        build_cpm_dag,
        build_default_handover_pack,
    )

_GRAPH_EXPORTS = frozenset(
    {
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
        "build_cpm_dag",
        "build_default_handover_pack",
    }
)


def __getattr__(name: str) -> Any:
    if name in _GRAPH_EXPORTS:
        from src.orchestrator import graph as _graph

        return getattr(_graph, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "AudioEnginePort",
    "AudioMixOutput",
    "ContinuityQAPort",
    "CoreDAGOrchestrator",
    "EditorialMasteringPort",
    "EpisodeInput",
    "FinOpsTransactionRow",
    "GraduationMetricsTracker",
    "IdempotencyRecord",
    "IdempotencyStatus",
    "MACRO_STAGE_TASK_MAP",
    "MAX_NO_CONFLICT_FAILURES_M2",
    "MAX_REGENERATE_PER_SHOT",
    "MasteringOutput",
    "OrchestratorDB",
    "OrchestratorDependencies",
    "PipelineEnvelope",
    "PipelineState",
    "PublishResult",
    "PublisherPort",
    "QAEvaluation",
    "ScreenwriterOutput",
    "ScreenwriterPort",
    "ShadowCriticRecord",
    "ShadowCriticVerdict",
    "ShowrunnerCriticPort",
    "ShotState",
    "StoryboardOutput",
    "UnknownIdempotencyError",
    "VisualDirectorPort",
    "WIPLimitExceededError",
    "build_cpm_dag",
    "build_default_handover_pack",
    "build_idempotency_key",
    "envelope_to_state",
    "open_wal_connection",
    "state_to_envelope",
]
