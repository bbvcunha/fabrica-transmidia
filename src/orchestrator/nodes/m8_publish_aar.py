"""Nó `M8` — Publicação Idempotente (`UNKNOWN`), Archive `SHA-256`, `T-32B` & Graduação."""

from __future__ import annotations

import hashlib

from src.domain.enums import GateDecision, JobStatus
from src.orchestrator.db import IdempotencyStatus, UnknownIdempotencyError
from src.orchestrator.nodes.common import (
    OrchestratorDependencies,
    evaluate_autonomy_lifecycle,
    pause_for_hitl,
    record_g01,
)
from src.orchestrator.state import (
    PipelineState,
    build_idempotency_key,
    envelope_to_state,
    state_to_envelope,
)
from src.providers.base import ProviderTimeoutError


def run_m8_publish_archive_aar(
    deps: OrchestratorDependencies,
    state: PipelineState,
) -> PipelineState:
    """Executa `M8` (`T-32`, `T-32B`): publicação resumable idempotente, archive e graduação."""
    env = state_to_envelope(state)
    env.current_stage = "M8"
    ep = env.episode_input
    assert env.handover_pack is not None

    deps.db.update_episode_status(ep.episode_id, status=JobStatus.RUNNING, current_stage="M8")

    pub_attempt = 1
    while env.published_media_id is None:
        pub_key = build_idempotency_key(ep.episode_id, "MASTER", "M8_PUBLISH", pub_attempt)
        try:
            cached = deps.db.begin_idempotent_call(
                idempotency_key=pub_key,
                episode_id=ep.episode_id,
                shot_id="MASTER",
                stage="M8_PUBLISH",
            )
        except UnknownIdempotencyError:
            rec = deps.db.get_idempotency_record(pub_key)
            pause_for_hitl(
                deps,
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
            pub_rec = deps.publisher.reconcile_publish(
                episode_id=ep.episode_id,
                idempotency_key=pub_key,
                remote_job_id=rec.remote_job_id if rec is not None else None,
            )
            if pub_rec is not None:
                deps.db.reconcile_unknown_call(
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
                deps.db.reconcile_unknown_call(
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
            pub_res = deps.publisher.publish_resumable(
                episode_id=ep.episode_id,
                idempotency_key=pub_key,
                handover=env.handover_pack,
            )
        except ProviderTimeoutError as exc:
            deps.db.mark_idempotency_unknown(pub_key, remote_job_id=exc.remote_job_id)
            continue

        deps.db.mark_idempotency_succeeded(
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
    deps.db.update_episode_status(
        ep.episode_id,
        status=JobStatus.COMPLETED,
        current_stage="M8",
        hold_rate_3s=env.post_publish_3s_hold_rate,
    )

    evaluate_autonomy_lifecycle(deps, env)

    record_g01(
        deps,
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
