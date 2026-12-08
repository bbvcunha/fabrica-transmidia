"""`Core_DAG_Orchestrator` — Compositor enxuto do `StateGraph` LangGraph (`M1`–`M8`)."""

from __future__ import annotations

from functools import partial
from typing import Any

import networkx as nx
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from src.domain.enums import JobStatus
from src.domain.governance import AutonomyPolicy, ConfigFingerprint
from src.orchestrator.db import WIPLimitExceededError
from src.orchestrator.nodes import (
    MACRO_STAGE_TASK_MAP,
    MAX_NO_CONFLICT_FAILURES_M2,
    MAX_REGENERATE_PER_SHOT,
    AudioEnginePort,
    AudioMixOutput,
    ContinuityQAPort,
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
    build_default_handover_pack,
    route_m5_to_hitl_or_m6,
    route_or_halt,
    run_m1_initiation,
    run_m2_canon_retention,
    run_m3_storyboard_keyframes,
    run_m4_video_generation,
    run_m5_continuity_qa,
    run_m5_fallback_hitl_gate,
    run_m6_voice_audio_mix,
    run_m7_editorial_master,
    run_m8_publish_archive_aar,
)
from src.orchestrator.state import (
    EpisodeInput,
    PipelineEnvelope,
    PipelineState,
    envelope_to_state,
    state_to_envelope,
)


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

    def _compile_graph(self) -> Any:
        builder: StateGraph[Any] = StateGraph(PipelineState)
        cpm_path = self.critical_path()

        builder.add_node("M1", partial(run_m1_initiation, self.deps, critical_path=cpm_path))
        builder.add_node("M2", partial(run_m2_canon_retention, self.deps))
        builder.add_node("M3", partial(run_m3_storyboard_keyframes, self.deps))
        builder.add_node("M4", partial(run_m4_video_generation, self.deps))
        builder.add_node("M5", partial(run_m5_continuity_qa, self.deps))
        builder.add_node("M5_HITL", partial(run_m5_fallback_hitl_gate, self.deps))
        builder.add_node("M6", partial(run_m6_voice_audio_mix, self.deps))
        builder.add_node("M7", partial(run_m7_editorial_master, self.deps))
        builder.add_node("M8", partial(run_m8_publish_archive_aar, self.deps))

        builder.add_edge(START, "M1")
        builder.add_conditional_edges("M1", route_or_halt("M2"), {"M2": "M2", END: END})
        builder.add_conditional_edges("M2", route_or_halt("M3"), {"M3": "M3", END: END})
        builder.add_conditional_edges("M3", route_or_halt("M4"), {"M4": "M4", END: END})
        builder.add_conditional_edges("M4", route_or_halt("M5"), {"M5": "M5", END: END})
        builder.add_conditional_edges(
            "M5",
            route_m5_to_hitl_or_m6,
            {"M5_HITL": "M5_HITL", "M6": "M6", END: END},
        )
        builder.add_conditional_edges("M5_HITL", route_or_halt("M6"), {"M6": "M6", END: END})
        builder.add_conditional_edges("M6", route_or_halt("M7"), {"M7": "M7", END: END})
        builder.add_conditional_edges("M7", route_or_halt("M8"), {"M8": "M8", END: END})
        builder.add_edge("M8", END)

        return builder.compile(checkpointer=self.checkpointer)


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
