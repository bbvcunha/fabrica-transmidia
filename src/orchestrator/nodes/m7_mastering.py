"""Nó `M7` — Edição, Legendas Cinéticas `D-43B` (`G-03-R3`), `D-48B` & `T-31` HITL."""

from __future__ import annotations

from src.domain.enums import CoQCategory, GateDecision, JobStatus
from src.orchestrator.nodes.common import (
    OrchestratorDependencies,
    apply_spend,
    parse_gate_decision,
    pause_for_hitl,
    record_g01,
    record_g03,
    register_gate_rejection_and_check_breaker,
)
from src.orchestrator.state import PipelineState, envelope_to_state, state_to_envelope
from src.validators.g03_checks import validate_safe_zone_9x16


def run_m7_editorial_master(
    deps: OrchestratorDependencies,
    state: PipelineState,
) -> PipelineState:
    """Executa `M7` (`T-26`, `T-27`, `T-31`): master 9:16, `G-03-R3`, `D-48B` e HITL final."""
    env = state_to_envelope(state)
    env.current_stage = "M7"
    ep = env.episode_input

    if not (env.visual_qc_passed and env.audio_qc_passed):
        raise RuntimeError(
            "M7 exige sincronização verde de Visual_QC_Pass (M5) e Audio_QC_Pass (M6)."
        )

    deps.db.update_episode_status(ep.episode_id, status=JobStatus.RUNNING, current_stage="M7")

    attempt = 1
    while True:
        master_out = deps.mastering_engine.master_episode(env)
        if not apply_spend(
            deps,
            env,
            cost_usd=master_out.cost_usd,
            coq_category=CoQCategory.FIRST_PASS if attempt == 1 else CoQCategory.REWORK,
            provider="editorial_mastering",
            model_id="ffmpeg-master+comp-color",
            progress_ratio=0.90,
        ):
            return envelope_to_state(env)

        r3_log = validate_safe_zone_9x16(master_out.safe_zone_metrics)
        record_g03(deps, env, r3_log)
        if not r3_log.pass_fail:
            register_gate_rejection_and_check_breaker(
                deps,
                env,
                gate_key="T-31/G-03-R3",
                origin_task="T-31",
                reason="; ".join(r3_log.errors),
            )
            attempt += 1
            continue

        assert master_out.handover_pack.ai_disclosure.is_ai_generated is True
        env.master_video_uri = master_out.master_video_uri
        env.master_video_sha256 = master_out.master_video_sha256
        env.handover_pack = master_out.handover_pack

        deps.db.append_governance_record(
            episode_id=ep.episode_id,
            artifact_class="D-48B",
            artifact_id=f"D-48B:{ep.episode_id}",
            payload=master_out.handover_pack,
            config_fingerprint=env.config_fingerprint,
        )

        if env.autonomy_policy.requires_human_approval("T-31/Master_Release"):
            reply = pause_for_hitl(
                deps,
                env,
                macro_stage="M7",
                gate_id="T-31/Master_Release",
                summary="Aprovação final do Master MP4 1080x1920 (D-48) + Handover D-48B.",
                shadow_verdict=GateDecision.APROVADO,
                shadow_rationale="G-03-R3 e G-03-R4 100% verdes.",
            )
            decision = parse_gate_decision(reply.get("decision", "APROVADO"))
            approver = "#03_EP"
        else:
            decision = GateDecision.APROVADO
            approver = "AUTO_STAGE_3"

        if decision in {GateDecision.APROVADO, GateDecision.APROVADO_COM_CORTES}:
            conditions = (
                ["Cortes aplicados"] if decision is GateDecision.APROVADO_COM_CORTES else []
            )
            record_g01(
                deps,
                env,
                gate_id="T-31/Master_Release",
                task_id="T-31",
                artifacts=["D-48:v001", "D-48B:v001", "D-43B:v001"],
                decision=decision,
                approvers=[approver],
                conditions=conditions,
            )
            break

        register_gate_rejection_and_check_breaker(
            deps,
            env,
            gate_key="T-31/Master_Release",
            origin_task="T-31",
            reason=f"Master Release reprovado ({decision.value}).",
        )
        attempt += 1

    env.completed_stages.append("M7")
    return envelope_to_state(env)
