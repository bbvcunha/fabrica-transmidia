"""Nó `M1` — Iniciação, IP Clearance (`D-02`), Premissas (`D-01B`) & Riscos (`G-06`)."""

from __future__ import annotations

from src.domain.enums import GateDecision, JobStatus, RiskType
from src.domain.governance import AssumptionEntry, AssumptionLog, RiskEntry, RiskRegister
from src.orchestrator.nodes.common import (
    OrchestratorDependencies,
    pause_for_hitl,
    record_g01,
)
from src.orchestrator.state import PipelineState, envelope_to_state, state_to_envelope


def run_m1_initiation(
    deps: OrchestratorDependencies,
    state: PipelineState,
    *,
    critical_path: list[str],
) -> PipelineState:
    """Executa `M1` (`T-01`–`T-03`): WIP <= 2, IP Clearance, `D-01B`, `G-06` e Greenlight."""
    env = state_to_envelope(state)
    env.current_stage = "M1"
    ep = env.episode_input

    deps.db.register_or_activate_episode(
        episode_id=ep.episode_id,
        program_id=ep.program_id,
        execution_profile=ep.execution_profile.value,
        media_provider=ep.media_provider,
        status=JobStatus.RUNNING,
        current_stage="M1",
    )
    env.job_status = JobStatus.RUNNING

    ip_res = deps.finops.check_ip_clearance(
        ep,
        config_fingerprint=env.config_fingerprint,
    )
    if not ip_res.approved:
        reason = " | ".join(ip_res.errors)
        env.job_status = JobStatus.KILLED
        env.termination_reason = f"Kill Imediato Fase 0 (D-02 IP Clearance): {reason}"
        deps.db.update_episode_status(ep.episode_id, status=JobStatus.KILLED, current_stage="M1")
        return envelope_to_state(env)

    env.g05_records.extend(ip_res.records)
    env.ip_clearance_record = ip_res.records[0]

    if ip_res.requires_human_signoff:
        reply = pause_for_hitl(
            deps,
            env,
            macro_stage="M1",
            gate_id="T-01/IP_ThirdParty_Signoff",
            summary="Obra de terceiros requer aprovação irredutível #03 em T-01.",
        )
        if str(reply.get("decision", "APROVADO")).upper() in {"REJEITADO", "ABORT"}:
            env.job_status = JobStatus.KILLED
            env.termination_reason = "T-01 IP de terceiros rejeitado por #03."
            deps.db.update_episode_status(
                ep.episode_id, status=JobStatus.KILLED, current_stage="M1"
            )
            return envelope_to_state(env)

    tier = deps.finops.tier_for(ep.media_provider)
    assumption_log = AssumptionLog(
        program_id=ep.program_id,
        assumptions=[
            AssumptionEntry(
                assumption_id="A-FINOPS-CAP",
                category="finops",
                statement=(
                    f"Modo {ep.media_provider.value} opera com Baseline US$ "
                    f"{tier.baseline_usd:.2f} e Teto Duro US$ {tier.hard_cap_usd:.2f}."
                ),
                validation_method="FinOps Ledger SQLite WAL (alertas 70% / trava 90%)",
                owner="Core_Pipeline_FinOps",
                validated=True,
            ),
            AssumptionEntry(
                assumption_id="A-CPM-DAG",
                category="schedule",
                statement=f"Caminho crítico CPM calculado: {'->'.join(critical_path)}.",
                validation_method="networkx.dag_longest_path",
                owner="Core_DAG_Orchestrator",
                validated=True,
            ),
        ],
    )
    risk_register = RiskRegister(
        program_id=ep.program_id,
        entries=[
            RiskEntry(
                risk_id="R-01",
                risk_type=RiskType.THREAT,
                title="Deprecação ou reajuste de modelo de mídia",
                trigger="HTTP 404 ou mudança de tarifa",
                pre_approved_response="Trocar model_id no MediaProviderAdapter",
                owner="Core_Pipeline_FinOps",
            ),
            RiskEntry(
                risk_id="R-03",
                risk_type=RiskType.THREAT,
                title="Defeito físico em mãos ou alimentos",
                trigger="QA VLM < 85% ou atributo crítico = 0",
                pre_approved_response="Escada TRIM_TAIL -> EDIT -> REGENERATE -> FALLBACK_25D",
                owner="Agent_Continuity_QA_Guardian",
            ),
            RiskEntry(
                risk_id="R-06",
                risk_type=RiskType.OPPORTUNITY,
                title="Episódio viral em 24h",
                trigger="3s_Hold_Rate > 75% em T-32B",
                pre_approved_response="Priorizar next_ep_hook_seed em < 48h",
                owner="Core_DAG_Orchestrator",
            ),
        ],
    )
    env.assumption_log = assumption_log
    env.risk_register = risk_register

    deps.db.append_governance_record(
        episode_id=ep.episode_id,
        artifact_class="D-01B",
        artifact_id=f"D-01B:{ep.episode_id}",
        payload=assumption_log,
        config_fingerprint=env.config_fingerprint,
    )
    deps.db.append_governance_record(
        episode_id=ep.episode_id,
        artifact_class="G-06",
        artifact_id=f"G-06:{ep.episode_id}",
        payload=risk_register,
        config_fingerprint=env.config_fingerprint,
    )
    record_g01(
        deps,
        env,
        gate_id="T-01..T-03/Greenlight",
        task_id="T-03",
        artifacts=["D-02:v001", "D-01B:v001", "G-06:v001"],
        decision=GateDecision.APROVADO,
        approvers=["AUTO_SELF_OWNED_IP"] if ep.is_self_owned_ip else ["#03_EP"],
    )
    env.completed_stages.append("M1")
    return envelope_to_state(env)
