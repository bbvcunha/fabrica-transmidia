"""Nó `M6` — Voz PT-BR, Cama Musical & Mix (`T-10`, `T-11`, `T-28`–`T-30` / `G-03-R4`)."""

from __future__ import annotations

from src.domain.enums import CoQCategory, GateDecision, JobStatus
from src.orchestrator.nodes.common import (
    OrchestratorDependencies,
    apply_spend,
    record_g01,
    record_g03,
    register_gate_rejection_and_check_breaker,
)
from src.orchestrator.state import PipelineState, envelope_to_state, state_to_envelope
from src.validators.g03_checks import validate_social_audio


def run_m6_voice_audio_mix(
    deps: OrchestratorDependencies,
    state: PipelineState,
) -> PipelineState:
    """Executa `M6`: síntese de voz PT-BR, mix social e validação determinística `G-03-R4`."""
    env = state_to_envelope(state)
    env.current_stage = "M6"
    ep = env.episode_input
    deps.db.update_episode_status(ep.episode_id, status=JobStatus.RUNNING, current_stage="M6")

    attempt = 1
    while True:
        mix = deps.audio_engine.produce_and_mix(env)
        if not apply_spend(
            deps,
            env,
            cost_usd=mix.cost_usd,
            coq_category=CoQCategory.FIRST_PASS if attempt == 1 else CoQCategory.REWORK,
            provider="audio_stack",
            model_id="tts-ptbr+ffmpeg-ebur128",
            progress_ratio=0.80,
        ):
            return envelope_to_state(env)

        audio_log = validate_social_audio(mix.audio_metrics)
        record_g03(deps, env, audio_log)
        if audio_log.pass_fail:
            env.voice_track_uri = mix.voice_track_uri
            env.mixed_audio_uri = mix.mixed_audio_uri
            env.audio_qc_passed = True
            record_g01(
                deps,
                env,
                gate_id="T-30/Audio_QC_Pass",
                task_id="T-30",
                artifacts=["D-23:v001", "D-44:v001", "D-47:v001"],
                decision=GateDecision.APROVADO,
                approvers=["Core_Editorial_Mastering_Engine"],
            )
            break

        register_gate_rejection_and_check_breaker(
            deps,
            env,
            gate_key="T-30/G-03-R4",
            origin_task="T-30",
            reason="; ".join(audio_log.errors),
        )
        attempt += 1

    env.completed_stages.append("M6")
    return envelope_to_state(env)
