"""Nó `M2` — Cânone & Retenção (`T-04`, `D-09`, `D-53B`, `G-01-R1`, Kill Switch Fase 1)."""

from __future__ import annotations

from src.domain.enums import CoQCategory, GateDecision, JobStatus
from src.orchestrator.nodes.common import (
    MAX_NO_CONFLICT_FAILURES_M2,
    OrchestratorDependencies,
    apply_spend,
    parse_gate_decision,
    pause_for_hitl,
    record_g01,
    record_g03,
    record_shadow_critic_decision,
    register_gate_rejection_and_check_breaker,
)
from src.orchestrator.state import PipelineState, envelope_to_state, state_to_envelope
from src.validators.g03_checks import validate_canon_referential_integrity


def run_m2_canon_retention(
    deps: OrchestratorDependencies,
    state: PipelineState,
) -> PipelineState:
    """Executa `M2` (`T-04`): geração de cânone/roteiro, integridade `D-53B->D-09` e `G-01-R1`."""
    env = state_to_envelope(state)
    env.current_stage = "M2"
    ep = env.episode_input
    deps.db.update_episode_status(ep.episode_id, status=JobStatus.RUNNING, current_stage="M2")

    attempt = 1
    while True:
        out = deps.screenwriter.generate(env, attempt=attempt)
        coq = CoQCategory.FIRST_PASS if attempt == 1 else CoQCategory.REWORK
        if not apply_spend(
            deps,
            env,
            cost_usd=out.cost_usd,
            coq_category=coq,
            provider="google_genai",
            model_id=env.config_fingerprint.llm_model_id,
            progress_ratio=0.20,
        ):
            return envelope_to_state(env)

        if not out.has_real_conflict or out.retention_blueprint is None:
            env.m2_no_conflict_failures += 1
            if env.m2_no_conflict_failures >= MAX_NO_CONFLICT_FAILURES_M2:
                env.job_status = JobStatus.KILLED
                env.termination_reason = (
                    f"Early Termination (Kill Switch Fase 1): T-04 reprovou "
                    f"{env.m2_no_conflict_failures}x consecutivas em G-01-R1 por ausência "
                    "de conflito real no trecho selecionado de D-00A."
                )
                deps.db.update_episode_status(
                    ep.episode_id, status=JobStatus.KILLED, current_stage="M2"
                )
                return envelope_to_state(env)
            attempt += 1
            continue

        canon_check = validate_canon_referential_integrity(
            out.retention_blueprint, out.canon_ledger
        )
        record_g03(deps, env, canon_check)
        if not canon_check.pass_fail:
            register_gate_rejection_and_check_breaker(
                deps,
                env,
                gate_key="T-04/G-01-R1",
                origin_task="T-04",
                reason="; ".join(canon_check.errors),
            )
            attempt += 1
            continue

        env.canon_ledger = out.canon_ledger
        env.retention_blueprint = out.retention_blueprint
        env.fountain_script = out.fountain_script

        critic_verdict = deps.critic.evaluate_gate(env, gate_id="T-04/G-01-R1")
        if not apply_spend(
            deps,
            env,
            cost_usd=critic_verdict.cost_usd,
            coq_category=CoQCategory.APPRAISAL_QA,
            provider="google_genai",
            model_id=env.config_fingerprint.llm_model_id,
            progress_ratio=0.25,
        ):
            return envelope_to_state(env)

        needs_human = env.autonomy_policy.requires_human_approval("T-04/G-01-R1")
        reply: dict[str, object] = {}
        if needs_human:
            reply = pause_for_hitl(
                deps,
                env,
                macro_stage="M2",
                gate_id="T-04/G-01-R1",
                summary="Revisão de Roteiro + Retention Blueprint (D-53B) com Fechamento Duplo.",
                shadow_verdict=critic_verdict.decision,
                shadow_rationale=critic_verdict.rationale,
            )
            human_decision = parse_gate_decision(reply.get("decision", "APROVADO"))
            record_shadow_critic_decision(
                deps,
                env,
                gate_id="T-04/G-01-R1",
                critic_verdict=critic_verdict,
                human_decision=human_decision,
            )
            final_decision = human_decision
            approver = "#03_EP"
        else:
            final_decision = critic_verdict.decision
            approver = "Agent_Showrunner_Critic"
            record_shadow_critic_decision(
                deps,
                env,
                gate_id="T-04/G-01-R1",
                critic_verdict=critic_verdict,
                human_decision=None,
            )

        if final_decision in {GateDecision.APROVADO, GateDecision.APROVADO_COM_CORTES}:
            conditions = (
                ["Cortes aplicados"]
                if final_decision is GateDecision.APROVADO_COM_CORTES
                else []
            )
            record_g01(
                deps,
                env,
                gate_id="T-04/G-01-R1",
                task_id="T-04",
                artifacts=["D-09:v001", "D-53B:v001", "D-08:v001"],
                decision=final_decision,
                approvers=[approver],
                conditions=conditions,
            )
            break

        if str(final_decision) == GateDecision.REJEITADO.value and bool(
            reply.get("abort", False) if needs_human else False
        ):
            env.job_status = JobStatus.KILLED
            env.termination_reason = "Episódio abortado por #03 em T-04/G-01-R1."
            deps.db.update_episode_status(
                ep.episode_id, status=JobStatus.KILLED, current_stage="M2"
            )
            return envelope_to_state(env)

        register_gate_rejection_and_check_breaker(
            deps,
            env,
            gate_key="T-04/G-01-R1",
            origin_task="T-04",
            reason=f"Reprovação em T-04/G-01-R1 ({final_decision.value}).",
        )
        attempt += 1

    env.completed_stages.append("M2")
    return envelope_to_state(env)
