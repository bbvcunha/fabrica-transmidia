"""Nó `M3` — Storyboard, Keyframes (`flow_dropzone`/API), `G-01-R2` & Pre-Flight Cost Gate."""

from __future__ import annotations

from src.domain.enums import CoQCategory, GateDecision, JobStatus
from src.orchestrator.nodes.common import (
    OrchestratorDependencies,
    apply_spend,
    parse_gate_decision,
    pause_for_hitl,
    record_g01,
    record_g03,
    record_shadow_critic_decision,
    register_gate_rejection_and_check_breaker,
)
from src.orchestrator.state import (
    PipelineState,
    build_idempotency_key,
    envelope_to_state,
    state_to_envelope,
)
from src.providers.base import KeyframeRequest
from src.validators.g03_checks import (
    PacingGateInput,
    PacingShotInput,
    validate_pacing_g01_r2,
    validate_visual_prompt,
)


def run_m3_storyboard_keyframes(
    deps: OrchestratorDependencies,
    state: PipelineState,
) -> PipelineState:
    """Executa `M3` (`T-05`–`T-13`): storyboard, keyframes, `G-01-R2` e `Pre-Flight Cost Gate`."""
    env = state_to_envelope(state)
    env.current_stage = "M3"
    ep = env.episode_input
    deps.db.update_episode_status(ep.episode_id, status=JobStatus.RUNNING, current_stage="M3")

    attempt = 1
    while True:
        sb = deps.visual_director.plan_storyboard(env)
        if not apply_spend(
            deps,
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
                record_g03(deps, env, prompt_log)
                if not prompt_log.pass_fail:
                    raise ValueError(
                        f"Prompt inválido em {shot.shot_id}: {' | '.join(prompt_log.errors)}"
                    )

                if shot.keyframe_approved and shot.keyframe_uri:
                    continue

                kf_key = build_idempotency_key(ep.episode_id, shot.shot_id, "M3_KF", shot.attempt)
                cached = deps.db.begin_idempotent_call(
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

                kf_res = deps.media_provider.generate_keyframe(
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

                deps.db.mark_idempotency_succeeded(
                    kf_key,
                    remote_job_id=kf_res.remote_job_id,
                    result={
                        "asset_path": kf_res.asset_path,
                        "asset_sha256": kf_res.asset_sha256,
                    },
                )
                if not apply_spend(
                    deps,
                    env,
                    cost_usd=kf_res.cost_usd,
                    coq_category=CoQCategory.FIRST_PASS,
                    provider=deps.media_provider.mode.value,
                    model_id=kf_res.model_id,
                    shot_id=shot.shot_id,
                    progress_ratio=0.40,
                    already_recorded=kf_res.recorded_in_finops,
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

            pause_for_hitl(
                deps,
                env,
                macro_stage="M3",
                gate_id="M3/FLOW_DROPZONE_KEYFRAMES",
                summary=f"Aguardando keyframes em inbox_flow/ para planos: {waiting_kf_shots}",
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
        record_g03(deps, env, pacing_log)
        if not pacing_log.pass_fail:
            register_gate_rejection_and_check_breaker(
                deps,
                env,
                gate_key="T-06/G-01-R2",
                origin_task="T-06",
                reason="; ".join(pacing_log.errors),
            )
            attempt += 1
            continue

        # Pre-Flight Cost Gate (Triângulo Invertido — comprime escopo antes de M4)
        preflight = deps.finops.run_preflight_cost_gate(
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
            reply = pause_for_hitl(
                deps,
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
                deps.db.update_episode_status(
                    ep.episode_id, status=JobStatus.BLOCKED_FINOPS, current_stage="M3"
                )
                return envelope_to_state(env)

        # Shadow Critic + HITL G-01-R2
        critic_verdict = deps.critic.evaluate_gate(env, gate_id="T-06/G-01-R2")
        if not apply_spend(
            deps,
            env,
            cost_usd=critic_verdict.cost_usd,
            coq_category=CoQCategory.APPRAISAL_QA,
            provider="google_genai",
            model_id=env.config_fingerprint.llm_model_id,
            progress_ratio=0.45,
        ):
            return envelope_to_state(env)

        if env.autonomy_policy.requires_human_approval("T-06/G-01-R2"):
            reply = pause_for_hitl(
                deps,
                env,
                macro_stage="M3",
                gate_id="T-06/G-01-R2",
                summary="Revisão de Animatic/Keyframes + Pre-Flight Cost Gate.",
                shadow_verdict=critic_verdict.decision,
                shadow_rationale=critic_verdict.rationale,
            )
            human_decision = parse_gate_decision(reply.get("decision", "APROVADO"))
            record_shadow_critic_decision(
                deps,
                env,
                gate_id="T-06/G-01-R2",
                critic_verdict=critic_verdict,
                human_decision=human_decision,
            )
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
            record_g01(
                deps,
                env,
                gate_id="T-06/G-01-R2",
                task_id="T-13",
                artifacts=["D-11:v001", "D-13:v001"],
                decision=final_decision,
                approvers=[approver],
                conditions=conditions,
            )
            break

        register_gate_rejection_and_check_breaker(
            deps,
            env,
            gate_key="T-06/G-01-R2",
            origin_task="T-06",
            reason=f"Reprovação em T-06/G-01-R2 ({final_decision.value}).",
        )
        attempt += 1

    env.completed_stages.append("M3")
    return envelope_to_state(env)
