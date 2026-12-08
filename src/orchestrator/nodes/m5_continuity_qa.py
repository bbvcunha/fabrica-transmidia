"""Nó `M5` — QA de Continuidade & Escada `APPROVE -> TRIM_TAIL -> EDIT -> REGEN -> 2.5D`."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from src.domain.enums import (
    CoQCategory,
    ExceptionPriority,
    GateDecision,
    JobStatus,
    ShotRecoveryAction,
)
from src.domain.governance import ExceptionTicket
from src.engines.ffmpeg_master import (
    compute_file_sha256,
    render_fallback_25d,
    trim_tail,
)
from src.engines.media_inspector import probe_media_duration_sec
from src.finops.engine import MAX_FALLBACK_25D_PER_EPISODE
from src.orchestrator.nodes.common import (
    MAX_REGENERATE_PER_SHOT,
    OrchestratorDependencies,
    QAEvaluation,
    apply_spend,
    pause_for_hitl,
    record_g01,
)
from src.orchestrator.state import (
    PipelineEnvelope,
    PipelineState,
    ShotState,
    build_idempotency_key,
    envelope_to_state,
    state_to_envelope,
)
from src.providers.base import ConversationalEditRequest, VideoShotRequest

_VIDEO_SUFFIXES: frozenset[str] = frozenset({".mp4", ".mov", ".mkv", ".webm"})
_IMAGE_SUFFIXES: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp"})


def _collect_existing_reference_images(shot: ShotState, env: PipelineEnvelope) -> list[Path]:
    """Coleta imagens canônicas e keyframes existentes em disco para o pré-filtro perceptual."""
    candidates: list[str] = []
    if shot.keyframe_uri:
        candidates.append(shot.keyframe_uri)
    candidates.extend(shot.reference_uris)
    if env.canon_ledger is not None:
        ledger = env.canon_ledger
        candidates.append(ledger.dupla_height_sheet.reference_image_uri)
        candidates.append(ledger.prop_kit.sheet_uri)
        candidates.extend(p.empty_plate_uri for p in ledger.set_plates)
        candidates.extend(d.anchor_image_uri for d in ledger.hero_dishes)
        candidates.extend(h.reference_image_uri for h in ledger.hands_sheets)

    valid: list[Path] = []
    seen: set[Path] = set()
    for raw in candidates:
        if not raw:
            continue
        p = Path(raw)
        if p.is_file() and p.suffix.lower() in _IMAGE_SUFFIXES:
            resolved = p.resolve()
            if resolved not in seen:
                seen.add(resolved)
                valid.append(p)
    return valid


def _maybe_run_local_trim_tail(
    shot: ShotState,
    trim_sec: float = 1.0,
) -> tuple[str | None, str | None, float]:
    """Executa `trim_tail` via FFmpeg quando `shot.asset_path` é um clipe real em disco."""
    new_duration = round(shot.duration_sec - trim_sec, 2)
    if not shot.asset_path:
        return shot.asset_path, shot.asset_sha256, new_duration
    clip_path = Path(shot.asset_path)
    if not (clip_path.is_file() and clip_path.suffix.lower() in _VIDEO_SUFFIXES):
        return shot.asset_path, shot.asset_sha256, new_duration

    trimmed_out = clip_path.parent / f"{clip_path.stem}_trimmed{clip_path.suffix}"
    trimmed = trim_tail(clip_path, trim_sec, output_path=trimmed_out, min_duration_sec=2.0)
    real_dur = round(probe_media_duration_sec(trimmed), 2)
    return str(trimmed), compute_file_sha256(trimmed), real_dur


def _maybe_run_local_fallback_25d(shot: ShotState) -> tuple[str, str]:
    """Executa `render_fallback_25d` via FFmpeg se o keyframe for uma imagem real em disco."""
    fallback_uri = shot.keyframe_uri or shot.asset_path or f"25d_{shot.shot_id}.mp4"
    fallback_sha = (
        shot.keyframe_sha256
        or shot.asset_sha256
        or hashlib.sha256(fallback_uri.encode()).hexdigest()
    )
    kf_candidate = Path(shot.keyframe_uri) if shot.keyframe_uri else None
    if (
        kf_candidate is not None
        and kf_candidate.is_file()
        and kf_candidate.suffix.lower() in _IMAGE_SUFFIXES
    ):
        try:
            rendered_out = kf_candidate.parent / f"{shot.shot_id}_fallback_25d.mp4"
            rendered = render_fallback_25d(
                kf_candidate,
                duration_sec=max(2.0, shot.duration_sec),
                output_path=rendered_out,
            )
            return str(rendered), compute_file_sha256(rendered)
        except Exception:
            return fallback_uri, fallback_sha
    return fallback_uri, fallback_sha


def run_m5_continuity_qa(
    deps: OrchestratorDependencies,
    state: PipelineState,
) -> PipelineState:
    """Executa `M5` (`T-22`–`T-25`): pré-filtro perceptual, VLM QA e escada de recuperação."""
    env = state_to_envelope(state)
    env.current_stage = "M5"
    ep = env.episode_input
    deps.db.update_episode_status(ep.episode_id, status=JobStatus.RUNNING, current_stage="M5")

    for idx in range(len(env.shots)):
        shot = env.shots[idx]
        if shot.fallback_25d_used:
            fb_uri, fb_sha = _maybe_run_local_fallback_25d(shot)
            env.shots[idx] = shot.model_copy(
                update={
                    "recovery_action": ShotRecoveryAction.FALLBACK_25D,
                    "asset_path": fb_uri,
                    "asset_sha256": fb_sha,
                    "qa_score": 1.0,
                }
            )
            continue

        while True:
            shot = env.shots[idx]

            # Cascata 1 (US$ 0): pré-filtro perceptual local DINOv2/CLIP antes do VLM pago
            eval_res: QAEvaluation | None = None
            if deps.perceptual_filter is not None and shot.asset_path:
                clip_path = Path(shot.asset_path)
                if clip_path.is_file() and clip_path.suffix.lower() in _VIDEO_SUFFIXES:
                    refs = _collect_existing_reference_images(shot, env)
                    if refs:
                        pf_res = deps.perceptual_filter.evaluate_clip(
                            clip_path,
                            refs,
                            work_dir=clip_path.parent / ".qa_frames" / shot.shot_id,
                        )
                        if pf_res.rejected_early:
                            eval_res = QAEvaluation(
                                score=max(0.0, min(1.0, float(pf_res.mean_similarity))),
                                critical_zero=True,
                                tail_only_defect=False,
                                error_code="PERCEPTUAL_PREFILTER_REJECT",
                                corrective_instruction=(
                                    pf_res.reason
                                    or "Corrigir paleta/enquadramento divergente do cânone visual."
                                ),
                                cost_usd=0.0,
                            )

            if eval_res is None:
                eval_res = deps.qa_guardian.evaluate_shot(shot, env)

            if not apply_spend(
                deps,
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
                trimmed_path, trimmed_sha, trimmed_dur = _maybe_run_local_trim_tail(
                    shot, trim_sec=1.0
                )
                env.shots[idx] = shot.model_copy(
                    update={
                        "duration_sec": trimmed_dur,
                        "asset_path": trimmed_path,
                        "asset_sha256": trimmed_sha,
                        "trim_tail_applied": True,
                        "recovery_action": ShotRecoveryAction.TRIM_TAIL,
                        "qa_error_code": eval_res.error_code,
                    }
                )
                continue

            # Degrau 2: CONVERSATIONAL_EDIT (1x, somente quando suportado ex.: gemini_api)
            if (
                deps.media_provider.supports_conversational_edit
                and not shot.conversational_edit_used
                and shot.interaction_id
            ):
                next_attempt = shot.attempt + 1
                edit_key = build_idempotency_key(
                    ep.episode_id, shot.shot_id, "M5_EDIT", next_attempt
                )
                deps.db.begin_idempotent_call(
                    idempotency_key=edit_key,
                    episode_id=ep.episode_id,
                    shot_id=shot.shot_id,
                    stage="M5_EDIT",
                )
                edit_res = deps.media_provider.conversational_edit(
                    ConversationalEditRequest(
                        episode_id=ep.episode_id,
                        shot_id=shot.shot_id,
                        idempotency_key=edit_key,
                        previous_interaction_id=shot.interaction_id,
                        corrective_instruction=eval_res.corrective_instruction,
                    )
                )
                deps.db.mark_idempotency_succeeded(
                    edit_key,
                    remote_job_id=edit_res.remote_job_id,
                    result={
                        "asset_path": edit_res.asset_path,
                        "asset_sha256": edit_res.asset_sha256,
                        "interaction_id": edit_res.interaction_id,
                    },
                )
                if not apply_spend(
                    deps,
                    env,
                    cost_usd=edit_res.cost_usd,
                    coq_category=CoQCategory.REWORK,
                    provider=deps.media_provider.mode.value,
                    model_id=edit_res.model_id,
                    shot_id=shot.shot_id,
                    progress_ratio=0.72,
                    already_recorded=edit_res.recorded_in_finops,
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
                deps.db.begin_idempotent_call(
                    idempotency_key=regen_key,
                    episode_id=ep.episode_id,
                    shot_id=shot.shot_id,
                    stage="M5_REGEN",
                )
                regen_res = deps.media_provider.generate_video(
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
                    pause_for_hitl(
                        deps,
                        env,
                        macro_stage="M5",
                        gate_id=f"M5/DROPZONE_REGEN_{shot.shot_id}",
                        summary=f"Regeneração #{regen_num} solicitada para {shot.shot_id}.",
                        waiting_status=JobStatus.WAITING_DROPZONE,
                    )
                    regen_res = deps.media_provider.generate_video(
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

                deps.db.mark_idempotency_succeeded(
                    regen_key,
                    remote_job_id=regen_res.remote_job_id,
                    result={
                        "asset_path": regen_res.asset_path,
                        "asset_sha256": regen_res.asset_sha256,
                        "interaction_id": regen_res.interaction_id,
                    },
                )
                if not apply_spend(
                    deps,
                    env,
                    cost_usd=regen_res.cost_usd,
                    coq_category=CoQCategory.REWORK,
                    provider=deps.media_provider.mode.value,
                    model_id=regen_res.model_id,
                    shot_id=shot.shot_id,
                    progress_ratio=0.74,
                    already_recorded=regen_res.recorded_in_finops,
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
            fallback_uri, fallback_sha = _maybe_run_local_fallback_25d(shot)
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
        deps.db.append_governance_record(
            episode_id=ep.episode_id,
            artifact_class="G-04",
            artifact_id=ticket.ticket_id,
            payload=ticket,
            config_fingerprint=env.config_fingerprint,
        )
        return envelope_to_state(env)

    env.visual_qc_passed = True
    record_g01(
        deps,
        env,
        gate_id="T-25/Visual_QC_Pass",
        task_id="T-25",
        artifacts=["D-41:v001"],
        decision=GateDecision.APROVADO,
        approvers=["Agent_Continuity_QA_Guardian"],
    )
    env.completed_stages.append("M5")
    return envelope_to_state(env)


def run_m5_fallback_hitl_gate(
    deps: OrchestratorDependencies,
    state: PipelineState,
) -> PipelineState:
    """Barreira HITL isolada pós-checkpoint de `M5` quando `> 2` planos caem em `2.5D`."""
    env = state_to_envelope(state)
    ep = env.episode_input
    reply = pause_for_hitl(
        deps,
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
        deps.db.update_episode_status(ep.episode_id, status=JobStatus.FAILED, current_stage="M5")
        return envelope_to_state(env)

    env.visual_qc_passed = True
    record_g01(
        deps,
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
