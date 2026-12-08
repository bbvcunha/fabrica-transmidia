"""Nó `M4` — Geração de Vídeo Dual com Idempotência `UNKNOWN` & Dropzone Pause."""

from __future__ import annotations

import hashlib

from src.domain.enums import CoQCategory, JobStatus
from src.orchestrator.db import IdempotencyStatus, UnknownIdempotencyError
from src.orchestrator.nodes.common import (
    OrchestratorDependencies,
    apply_spend,
    pause_for_hitl,
)
from src.orchestrator.state import (
    PipelineEnvelope,
    PipelineState,
    build_idempotency_key,
    envelope_to_state,
    state_to_envelope,
)
from src.providers.base import ProviderTimeoutError, VideoShotRequest


def reconcile_m4_unknown_shots(
    deps: OrchestratorDependencies,
    env: PipelineEnvelope,
    unknown_shots: list[tuple[int, str, str | None]],
) -> None:
    """Reconcilia chaves em estado `UNKNOWN` antes de qualquer novo envio ao provedor."""
    ep = env.episode_input
    for idx, idem_key, remote_job_id in unknown_shots:
        shot = env.shots[idx]
        reconciled = deps.media_provider.reconcile_job(
            episode_id=ep.episode_id,
            shot_id=shot.shot_id,
            idempotency_key=idem_key,
            remote_job_id=remote_job_id,
        )
        if reconciled.status is JobStatus.COMPLETED and reconciled.asset_path:
            deps.db.reconcile_unknown_call(
                idem_key,
                resolved_status=IdempotencyStatus.SUCCEEDED,
                remote_job_id=reconciled.remote_job_id,
                result={
                    "asset_path": reconciled.asset_path,
                    "asset_sha256": reconciled.asset_sha256,
                    "interaction_id": reconciled.interaction_id,
                },
            )
            if not apply_spend(
                deps,
                env,
                cost_usd=reconciled.cost_usd,
                coq_category=CoQCategory.FIRST_PASS,
                provider=deps.media_provider.mode.value,
                model_id=reconciled.model_id,
                shot_id=shot.shot_id,
                progress_ratio=0.60,
                already_recorded=reconciled.recorded_in_finops,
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
            deps.db.reconcile_unknown_call(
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


def run_m4_video_generation(
    deps: OrchestratorDependencies,
    state: PipelineState,
) -> PipelineState:
    """Executa `M4` (`T-14`–`T-21`): geração de vídeo com trava `UNKNOWN` e `flow_dropzone`."""
    env = state_to_envelope(state)
    env.current_stage = "M4"
    ep = env.episode_input
    deps.db.update_episode_status(ep.episode_id, status=JobStatus.RUNNING, current_stage="M4")

    while True:
        waiting_dropzone_shots: list[str] = []
        unknown_shots: list[tuple[int, str, str | None]] = []

        for idx, shot in enumerate(env.shots):
            if shot.fallback_25d_used:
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
                cached = deps.db.begin_idempotent_call(
                    idempotency_key=idem_key,
                    episode_id=ep.episode_id,
                    shot_id=shot.shot_id,
                    stage="M4",
                    remote_job_id=shot.remote_job_id,
                )
            except UnknownIdempotencyError:
                rec = deps.db.get_idempotency_record(idem_key)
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
                res = deps.media_provider.generate_video(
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
                deps.db.mark_idempotency_unknown(idem_key, remote_job_id=exc.remote_job_id)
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

            deps.db.mark_idempotency_succeeded(
                idem_key,
                remote_job_id=res.remote_job_id,
                result={
                    "asset_path": res.asset_path,
                    "asset_sha256": res.asset_sha256,
                    "interaction_id": res.interaction_id,
                },
            )
            if not apply_spend(
                deps,
                env,
                cost_usd=res.cost_usd,
                coq_category=CoQCategory.FIRST_PASS,
                provider=deps.media_provider.mode.value,
                model_id=res.model_id,
                shot_id=shot.shot_id,
                progress_ratio=0.60,
                already_recorded=res.recorded_in_finops,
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
            pause_for_hitl(
                deps,
                env,
                macro_stage="M4",
                gate_id="M4/RECONCILE_UNKNOWN_TIMEOUT",
                summary=(
                    "Timeout detectado em M4 — chaves marcadas como UNKNOWN. "
                    "Reconciliação obrigatória antes de qualquer reenvio."
                ),
                extra_interrupt_data={"unknown_keys": [item[1] for item in unknown_shots]},
                waiting_status=JobStatus.UNKNOWN,
            )
            reconcile_m4_unknown_shots(deps, env, unknown_shots)
            if env.job_status is JobStatus.BLOCKED_FINOPS:
                return envelope_to_state(env)
            continue

        if waiting_dropzone_shots:
            pause_for_hitl(
                deps,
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
