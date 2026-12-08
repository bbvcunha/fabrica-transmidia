"""`Core_Pipeline_FinOps_Engine`: Orçamento Dual v2.0, Pre-Flight Gate, CoQ, EVM e IP (`D-02`)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from src.domain.enums import (
    CoQCategory,
    ExceptionPriority,
    LegalAccessStatus,
    MediaProviderMode,
    ShotRecoveryAction,
)
from src.domain.governance import ConfigFingerprint, ExceptionTicket, LegalAccessRecord
from src.orchestrator.db import FinOpsTransactionRow, OrchestratorDB
from src.orchestrator.state import EpisodeInput, ShotState

MIN_COMPRESSED_SHOT_DURATION_SEC = 2.5
MAX_FALLBACK_25D_PER_EPISODE = 2


@dataclass(frozen=True, slots=True)
class ProviderBudgetTier:
    """Estrutura de orçamento por Reel (55–60s) conforme Doc 09 Seção 5.1."""

    baseline_usd: float
    contingency_reserve_usd: float
    management_reserve_usd: float
    video_rate_per_sec_usd: float

    @property
    def hard_cap_usd(self) -> float:
        """Teto duro total (`Baseline + Contingência + Reserva Gerencial`)."""
        return round(
            self.baseline_usd + self.contingency_reserve_usd + self.management_reserve_usd,
            4,
        )


BUDGET_TIERS: dict[MediaProviderMode, ProviderBudgetTier] = {
    MediaProviderMode.FLOW_DROPZONE: ProviderBudgetTier(
        baseline_usd=1.50,
        contingency_reserve_usd=0.50,
        management_reserve_usd=0.50,
        video_rate_per_sec_usd=0.0,
    ),
    MediaProviderMode.GEMINI_API: ProviderBudgetTier(
        baseline_usd=8.50,
        contingency_reserve_usd=3.50,
        management_reserve_usd=2.00,
        video_rate_per_sec_usd=0.22,
    ),
    MediaProviderMode.FLOW_MCP_BRIDGE: ProviderBudgetTier(
        baseline_usd=1.50,
        contingency_reserve_usd=0.50,
        management_reserve_usd=0.50,
        video_rate_per_sec_usd=0.0,
    ),
}


@dataclass(frozen=True, slots=True)
class PreflightCostResult:
    """Resultado do *Pre-Flight Cost Gate* (Triângulo Invertido — fim de `M3`)."""

    passed: bool
    initial_projected_m4_usd: float
    projected_m4_usd: float
    projected_total_usd: float
    baseline_usd: float
    hard_cap_usd: float
    compressed_shots: list[ShotState]
    compression_actions: list[str] = field(default_factory=list)
    fallback_25d_count: int = 0
    g04_ticket: ExceptionTicket | None = None


@dataclass(frozen=True, slots=True)
class SpendReport:
    """Resumo pós-transação do `record_spend` com métricas EVM (`CPI`) e travas 70%/90%."""

    transaction: FinOpsTransactionRow
    total_spent_usd: float
    total_spent_brl: float
    budget_cap_usd: float
    consumption_pct: float
    cpi: float
    alert_triggered_70: bool
    blocked_90: bool
    alert_message: str | None = None
    g04_ticket: ExceptionTicket | None = None


@dataclass(frozen=True, slots=True)
class IPClearanceResult:
    """Resultado determinístico do portão bloqueante `T-01` (`D-02` IP Clearance)."""

    approved: bool
    requires_human_signoff: bool
    records: list[LegalAccessRecord]
    errors: list[str]


class FinOpsEngine:
    """Motor determinístico de governança financeira, EVM, CoQ e *IP Clearance*."""

    def __init__(
        self,
        db: OrchestratorDB,
        *,
        fx_usd_brl: float = 5.80,
        alert_threshold_pct: float = 0.70,
        hard_stop_threshold_pct: float = 0.90,
        tiers: dict[MediaProviderMode, ProviderBudgetTier] | None = None,
    ) -> None:
        if fx_usd_brl <= 0.0:
            raise ValueError("fx_usd_brl deve ser > 0.")
        if not (0.0 < alert_threshold_pct < hard_stop_threshold_pct <= 1.0):
            raise ValueError(
                "Limiares inválidos: exige 0 < alert_threshold_pct < hard_stop_threshold_pct <= 1."
            )
        self.db = db
        self.fx_usd_brl = fx_usd_brl
        self.alert_threshold_pct = alert_threshold_pct
        self.hard_stop_threshold_pct = hard_stop_threshold_pct
        self.tiers = dict(BUDGET_TIERS) if tiers is None else dict(tiers)

    def tier_for(self, mode: MediaProviderMode) -> ProviderBudgetTier:
        """Retorna a faixa orçamentária configurada para o `MediaProviderMode`."""
        return self.tiers[mode]

    def estimate_m4_video_cost(
        self,
        shots: list[ShotState],
        mode: MediaProviderMode,
        *,
        video_rate_per_sec_usd: float | None = None,
    ) -> float:
        """Calcula custo previsto de geração de vídeo (`M4`) para os planos não-2.5D."""
        rate = (
            self.tier_for(mode).video_rate_per_sec_usd
            if video_rate_per_sec_usd is None
            else video_rate_per_sec_usd
        )
        billable_seconds = sum(
            shot.duration_sec for shot in shots if not shot.fallback_25d_used
        )
        return round(billable_seconds * rate, 4)

    def run_preflight_cost_gate(
        self,
        *,
        episode_id: str,
        mode: MediaProviderMode,
        shots: list[ShotState],
        already_spent_usd: float | None = None,
        video_rate_per_sec_usd: float | None = None,
        max_fallback_25d: int = MAX_FALLBACK_25D_PER_EPISODE,
        config_fingerprint: ConfigFingerprint | None = None,
    ) -> PreflightCostResult:
        """Executa o *Pre-Flight Cost Gate* (Triângulo Invertido) antes de disparar `M4`.

        1. Calcula `already_spent_usd + estimate_m4_video_cost`.
        2. Se exceder `baseline_usd`:
           a) Encurta duração dos planos secundários (`not is_hero_shot`) até `2.5s`.
           b) Se ainda exceder `baseline_usd`, converte planos secundários para `FALLBACK_25D`
              respeitando o teto de `<= 2` planos em 2.5D por episódio.
        3. Se após a compressão o total previsto exceder o limite duro `90%` (`G-04`) ou o
           `hard_cap_usd`, emite `ExceptionTicket` (`G-04`), persiste no SQLite e reprova o gate.
        """
        tier = self.tier_for(mode)
        spent = (
            self.db.get_episode_spend_totals(episode_id)[0]
            if already_spent_usd is None
            else already_spent_usd
        )
        working_shots = [s.model_copy(deep=True) for s in shots]
        initial_m4 = self.estimate_m4_video_cost(
            working_shots, mode, video_rate_per_sec_usd=video_rate_per_sec_usd
        )
        actions: list[str] = []

        def _current_total() -> float:
            m4 = self.estimate_m4_video_cost(
                working_shots, mode, video_rate_per_sec_usd=video_rate_per_sec_usd
            )
            return round(spent + m4, 4)

        # Etapa A: encurtar planos secundários (mais longos primeiro) até 2.5s
        if _current_total() > tier.baseline_usd:
            secondary_indices = sorted(
                [
                    idx
                    for idx, s in enumerate(working_shots)
                    if not s.is_hero_shot
                    and not s.fallback_25d_used
                    and s.duration_sec > MIN_COMPRESSED_SHOT_DURATION_SEC
                ],
                key=lambda i: working_shots[i].duration_sec,
                reverse=True,
            )
            for idx in secondary_indices:
                if _current_total() <= tier.baseline_usd:
                    break
                shot = working_shots[idx]
                old_dur = shot.duration_sec
                working_shots[idx] = shot.model_copy(
                    update={"duration_sec": MIN_COMPRESSED_SHOT_DURATION_SEC}
                )
                actions.append(
                    f"SHORTEN:{shot.shot_id}:{old_dur:.1f}s->{MIN_COMPRESSED_SHOT_DURATION_SEC:.1f}s"
                )

        # Etapa B: converter planos não-hero para FALLBACK_25D respeitando max_fallback_25d
        fallback_count = sum(1 for s in working_shots if s.fallback_25d_used)
        if _current_total() > tier.baseline_usd and fallback_count < max_fallback_25d:
            convertible_indices = sorted(
                [
                    idx
                    for idx, s in enumerate(working_shots)
                    if not s.is_hero_shot and not s.fallback_25d_used
                ],
                key=lambda i: working_shots[i].duration_sec,
                reverse=True,
            )
            for idx in convertible_indices:
                if _current_total() <= tier.baseline_usd or fallback_count >= max_fallback_25d:
                    break
                shot = working_shots[idx]
                working_shots[idx] = shot.model_copy(
                    update={
                        "fallback_25d_used": True,
                        "recovery_action": ShotRecoveryAction.FALLBACK_25D,
                    }
                )
                fallback_count += 1
                actions.append(f"FALLBACK_25D:{shot.shot_id}")

        final_m4 = self.estimate_m4_video_cost(
            working_shots, mode, video_rate_per_sec_usd=video_rate_per_sec_usd
        )
        projected_total = round(spent + final_m4, 4)
        g04_limit_usd = round(tier.hard_cap_usd * self.hard_stop_threshold_pct, 4)

        ticket: ExceptionTicket | None = None
        passed = projected_total <= g04_limit_usd
        if not passed:
            ticket = ExceptionTicket(
                ticket_id=f"G04-PREFLIGHT-{uuid.uuid4().hex[:8].upper()}",
                priority=ExceptionPriority.P0,
                origin_task="T-13/PreFlightCostGate",
                impacted_tasks=["T-14", "T-18", "T-21", "T-31"],
                cost_schedule_impact=(
                    f"Projeção US$ {projected_total:.2f} excede trava G-04 90% "
                    f"(US$ {g04_limit_usd:.2f} / teto US$ {tier.hard_cap_usd:.2f})."
                ),
                cost_delta_usd=round(max(0.0, projected_total - tier.baseline_usd), 4),
                mitigation_plan=(
                    "Pausar M4 e solicitar autorização de Reserva Gerencial ou corte a #03."
                ),
            )
            self.db.append_governance_record(
                episode_id=episode_id,
                artifact_class="G-04",
                artifact_id=ticket.ticket_id,
                payload=ticket,
                config_fingerprint=config_fingerprint,
            )

        return PreflightCostResult(
            passed=passed,
            initial_projected_m4_usd=initial_m4,
            projected_m4_usd=final_m4,
            projected_total_usd=projected_total,
            baseline_usd=tier.baseline_usd,
            hard_cap_usd=tier.hard_cap_usd,
            compressed_shots=working_shots,
            compression_actions=actions,
            fallback_25d_count=fallback_count,
            g04_ticket=ticket,
        )

    def record_spend(
        self,
        *,
        episode_id: str,
        mode: MediaProviderMode,
        cost_usd: float,
        coq_category: CoQCategory,
        provider: str,
        model_id: str,
        shot_id: str | None = None,
        earned_progress_ratio: float = 1.0,
        config_fingerprint: ConfigFingerprint | None = None,
    ) -> SpendReport:
        """Registra gasto USD/BRL + CoQ, calcula `CPI` (EVM) e aplica travas 70%/90% (`G-04`)."""
        if cost_usd < 0.0:
            raise ValueError("cost_usd não pode ser negativo.")
        if not (0.0 <= earned_progress_ratio <= 1.0):
            raise ValueError("earned_progress_ratio deve estar entre 0.0 e 1.0.")

        tx = self.db.insert_finops_tx(
            episode_id=episode_id,
            shot_id=shot_id,
            cost_usd=cost_usd,
            fx_usd_brl=self.fx_usd_brl,
            coq_category=coq_category,
            provider=provider,
            model_id=model_id,
        )
        total_usd, total_brl = self.db.get_episode_spend_totals(episode_id)
        tier = self.tier_for(mode)
        cap = tier.hard_cap_usd
        pct = round(total_usd / cap, 4) if cap > 0 else 0.0

        earned_value_usd = tier.baseline_usd * max(earned_progress_ratio, 0.01)
        cpi = round(earned_value_usd / total_usd, 4) if total_usd > 0.0 else 1.0

        alert_70 = pct >= self.alert_threshold_pct
        blocked_90 = pct >= self.hard_stop_threshold_pct
        alert_msg: str | None = None
        ticket: ExceptionTicket | None = None

        if blocked_90:
            alert_msg = (
                f"FINOPS HARD STOP G-04 ({pct:.0%}): US$ {total_usd:.2f} / US$ {cap:.2f} "
                f"(R$ {total_brl:.2f}; CPI={cpi:.2f})."
            )
            ticket = ExceptionTicket(
                ticket_id=f"G04-FINOPS-{uuid.uuid4().hex[:8].upper()}",
                priority=ExceptionPriority.P0,
                origin_task="T-03/FinOpsLedger",
                impacted_tasks=["M4", "M5", "M7", "M8"],
                cost_schedule_impact=alert_msg,
                cost_delta_usd=round(max(0.0, total_usd - tier.baseline_usd), 4),
                mitigation_plan="Bloqueio imediato de novas chamadas pagas até deliberação de #03.",
            )
            self.db.append_governance_record(
                episode_id=episode_id,
                artifact_class="G-04",
                artifact_id=ticket.ticket_id,
                payload=ticket,
                config_fingerprint=config_fingerprint,
            )
        elif alert_70:
            alert_msg = (
                f"FINOPS ALERTA 70% ({pct:.0%}): US$ {total_usd:.2f} / US$ {cap:.2f} "
                f"(R$ {total_brl:.2f}; CPI={cpi:.2f})."
            )

        return SpendReport(
            transaction=tx,
            total_spent_usd=total_usd,
            total_spent_brl=total_brl,
            budget_cap_usd=cap,
            consumption_pct=pct,
            cpi=cpi,
            alert_triggered_70=alert_70,
            blocked_90=blocked_90,
            alert_message=alert_msg,
            g04_ticket=ticket,
        )

    def check_ip_clearance(
        self,
        episode_input: EpisodeInput,
        *,
        existing_records: list[LegalAccessRecord] | None = None,
        today: date | None = None,
        require_source_file: bool = False,
        config_fingerprint: ConfigFingerprint | None = None,
    ) -> IPClearanceResult:
        """Portão bloqueante `T-01` (`D-02` IP Clearance + licença comercial de áudio `G-05`)."""
        ref_today = today or date.today()
        errors: list[str] = []
        records: list[LegalAccessRecord] = list(existing_records or [])

        if require_source_file and not Path(episode_input.source_text_path).is_file():
            errors.append(
                f"Arquivo da obra-fonte D-00A não encontrado: {episode_input.source_text_path!r}."
            )

        if not episode_input.audio_commercial_license_ref.strip():
            errors.append("Licença comercial de trilha/voz ausente (G-05 obrigatório).")

        if episode_input.is_self_owned_ip:
            ip_rec = LegalAccessRecord(
                record_id=f"G05-IP-{episode_input.program_id}",
                entity_or_asset=episode_input.source_text_path,
                rights_scope="Obra original própria — adaptação transmídia comercial mundial",
                commercial_use_allowed=True,
                access_status=LegalAccessStatus.ATIVO,
            )
            records.append(ip_rec)
        else:
            if not episode_input.third_party_ip_license_ref:
                errors.append(
                    "IP de terceiros sem third_party_ip_license_ref (Kill Imediato Fase 0)."
                )
            else:
                records.append(
                    LegalAccessRecord(
                        record_id=episode_input.third_party_ip_license_ref,
                        entity_or_asset=episode_input.source_text_path,
                        rights_scope="Adaptação licenciada de terceiros — sujeito a sign-off #03",
                        commercial_use_allowed=True,
                        access_status=LegalAccessStatus.ATIVO,
                        license_proof_uri=episode_input.third_party_ip_license_ref,
                    )
                )

        if episode_input.audio_commercial_license_ref.strip():
            records.append(
                LegalAccessRecord(
                    record_id=episode_input.audio_commercial_license_ref.strip(),
                    entity_or_asset="Audio_Commercial_Stack_PTBR",
                    rights_scope="Voz PT-BR + cama musical comercial licenciada",
                    commercial_use_allowed=True,
                    access_status=LegalAccessStatus.ATIVO,
                )
            )

        for rec in records:
            if rec.access_status is not LegalAccessStatus.ATIVO:
                errors.append(f"Licença G-05 revogada/inativa: {rec.record_id}.")
            if not rec.commercial_use_allowed:
                errors.append(
                    f"Licença G-05 sem permissão comercial (grátis proibido): {rec.record_id}."
                )
            if rec.expiration_date is not None and rec.expiration_date < ref_today:
                errors.append(f"Licença G-05 expirada em {rec.expiration_date}: {rec.record_id}.")

        approved = not errors
        if approved:
            for rec in records:
                self.db.append_governance_record(
                    episode_id=episode_input.episode_id,
                    artifact_class="G-05",
                    artifact_id=rec.record_id,
                    payload=rec,
                    config_fingerprint=config_fingerprint,
                )

        return IPClearanceResult(
            approved=approved,
            requires_human_signoff=not episode_input.is_self_owned_ip,
            records=records,
            errors=errors,
        )
