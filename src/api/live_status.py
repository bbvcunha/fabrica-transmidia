"""Telemetria ao vivo sanitizada para o Painel O&M (`painel/index.html` e `GET /api/live-status`).

Regras de segurança:
- O payload JSON pode ser publicado no GitHub Pages (`painel/live_status.json`) ou consumido
  pelo navegador via `GET /api/live-status`.
- Estritamente proibido incluir chaves de API, tokens, caminhos locais sensíveis, usuários SSH
  ou endereços internos de máquinas.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums import MediaProviderMode
from src.finops.engine import FinOpsEngine
from src.orchestrator.db import OrchestratorDB

if TYPE_CHECKING:
    from src.orchestrator.graph import CoreDAGOrchestrator

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_PANEL_STATUS_PATH = REPO_ROOT / "painel" / "live_status.json"

_STAGE_RE = re.compile(r"\b(M[1-8])\b")


class Week1ProbeSummary(BaseModel):
    """Resumo público de cada um dos 6 testes empíricos da Semana 1 (`Docs/09` Seção 7)."""

    model_config = ConfigDict(extra="forbid")

    test_id: int = Field(ge=1, le=6)
    code: str
    title: str
    status: Literal["PROBED", "CALIBRATED", "DEFERRED_OPEN", "PENDING", "FAILED"]
    actual_cost_usd: float = Field(ge=0.0)
    finding: str


class LiveEpisodeSummary(BaseModel):
    """Resumo sanitizado de um episódio registrado no SQLite WAL."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str
    program_id: str
    current_stage: str
    node_id: str | None = None
    status: str
    media_provider: str
    spent_usd: float = Field(ge=0.0)
    spent_brl: float = Field(ge=0.0)
    budget_cap_usd: float = Field(ge=0.0)
    updated_at: str


class CreationProgressSnapshot(BaseModel):
    """Estado atual da jornada de Criação da Fábrica (Fases 1–5)."""

    model_config = ConfigDict(extra="forbid")

    current_phase: str = "C-F4"
    current_subflow: str = "sub_f4"
    current_node: str = "F4-4"
    current_label: str = "F4-4 · Canon Lock"
    mvp_tag: str = "v0.1.0-mvp+"
    completed_sprints: int = 6
    total_sprints: int = 6
    summary: str


class OperationLiveSnapshot(BaseModel):
    """Telemetria ao vivo da Operação da Fábrica (`M1`–`M8`) lida do SQLite WAL."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["IDLE", "RUNNING", "WAITING_HITL", "COMPLETED", "FAILED"] = "IDLE"
    active_episode_id: str | None = None
    active_stage: str | None = None
    active_node_id: str | None = None
    active_subflow_id: str | None = None
    media_provider: str | None = None
    pending_gates: list[str] = Field(default_factory=list)
    spent_usd: float = Field(default=0.0, ge=0.0)
    spent_brl: float = Field(default=0.0, ge=0.0)
    budget_cap_usd: float = Field(default=2.50, ge=0.0)
    wip_active: int = Field(default=0, ge=0)
    max_wip: int = Field(default=2, ge=1)
    recent_episodes: list[LiveEpisodeSummary] = Field(default_factory=list)


class PanelLiveStatus(BaseModel):
    """Contrato único consumido pelo Painel O&M v20 (GitHub Pages e FastAPI local)."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    panel_version: str = "v20"
    updated_at: str
    source: Literal["fastapi_live", "snapshot_json"] = "snapshot_json"
    creation: CreationProgressSnapshot
    week1_total_spent_usd: float = Field(ge=0.0)
    week1_budget_cap_usd: float = Field(default=2.00, gt=0.0)
    week1_probes: list[Week1ProbeSummary]
    lessons_learned: list[str]
    operation: OperationLiveSnapshot


def _normalize_stage(raw_stage: str | None) -> str | None:
    if not raw_stage:
        return None
    match = _STAGE_RE.search(raw_stage.upper())
    return match.group(1) if match else None


def _default_week1_probes() -> list[Week1ProbeSummary]:
    return [
        Week1ProbeSummary(
            test_id=1,
            code="T1",
            title="Gemini Omni 1.2 Flash (720p vs 360p)",
            status="PROBED",
            actual_cost_usd=0.3720,
            finding=(
                "720p ($0.28) e 360p ($0.092) baixados com SHA-256 via v1beta. "
                "Sem Prop_Kit no prompt cru, frigideiras saíram com 2 cabos — "
                "reforça obrigatoriedade de Prop_Kit em M3/M4 e QA em M5."
            ),
        ),
        Week1ProbeSummary(
            test_id=2,
            code="T2",
            title="Compatibilidade first_frame + reference_images",
            status="PROBED",
            actual_cost_usd=0.2800,
            finding=(
                "combined_payload_verified=true (9:16 4s). "
                "Confirmado OMNI_ALLOW_FRAME_WITH_REFS=true no .env."
            ),
        ),
        Week1ProbeSummary(
            test_id=3,
            code="T3",
            title="Conectividade LLM (gemini_api / Interactions API)",
            status="PROBED",
            actual_cost_usd=0.0005,
            finding=(
                "gemini-3.5-flash-lite respondeu OK via Interactions API. "
                "gemini-2.5-* descontinuado para novos projetos; "
                "defaults migrados para gemini-3.5-flash-lite e gemini-4-hydrogen."
            ),
        ),
        Week1ProbeSummary(
            test_id=4,
            code="T4",
            title="Voz PT-BR cego (Gemini TTS vs ElevenLabs)",
            status="PROBED",
            actual_cost_usd=0.0127,
            finding=(
                "Gemini 3.8 Flash TTS (5.69s, -0.7 dB, $0.000975) e "
                "ElevenLabs voz clonada (4.04s, -1.0 dB, $0.0117) validados "
                "por media_inspector.validate_audible_audio (zero WAV silencioso)."
            ),
        ),
        Week1ProbeSummary(
            test_id=5,
            code="T5",
            title="Instagram Resumable Upload & is_ai_generated",
            status="DEFERRED_OPEN",
            actual_cost_usd=0.0,
            finding=(
                "PENDENTE / EM ABERTO: aguardando escolha da conta Instagram "
                "de publicação. Bloqueia apenas publicação automática em M8; "
                "M1–M7 e Piloto #1 liberados."
            ),
        ),
        Week1ProbeSummary(
            test_id=6,
            code="T6",
            title="Calibração VLM + Pré-filtro Perceptual (M5)",
            status="CALIBRATED",
            actual_cost_usd=0.0008,
            finding=(
                "AgentContinuityQAGuardian (gemini-3.5-flash-lite) + "
                "LocalPerceptualFilter atingiu accuracy=1.0 (3/3 frames, "
                "0 false-pass, 0 false-fail), reprovando automaticamente as "
                "frigideiras com 2 cabos."
            ),
        ),
    ]


def _default_lessons_learned() -> list[str]:
    return [
        (
            "Interactions API v1beta obrigatória para vídeo/voz: google-genai >=3.7 "
            "usa v1 por padrão, mas gemini-omni-1.2-flash e gemini-3.8-flash-tts exigem "
            "api_version='v1beta' e files.download(file=str(uri))."
        ),
        (
            "Modelos LLM vigentes: gemini-2.5-* foi descontinuado para novos projetos; "
            "pipeline migrado para gemini-3.5-flash-lite (Flash/QA) e gemini-4-hydrogen (Pro)."
        ),
        (
            "Consistência de props exige Prop_Kit + M5 QA: sem ativos canônicos, o modelo "
            "gerou frigideira com 2 cabos no T1, e o AgentContinuityQAGuardian (T6) reprovou "
            "o defeito automaticamente com 100% de acurácia por US$ 0.00076."
        ),
        (
            "Compatibilidade confirmada no T2: first_frame + reference_images funcionam "
            "juntos em gemini-omni-1.2-flash (OMNI_ALLOW_FRAME_WITH_REFS=true)."
        ),
        (
            "Áudio real verificado sem falsos positivos: media_inspector.validate_audible_audio "
            "(ffprobe + volumedetect > -60 dB) bloqueia WAVs silenciosos e valida vozes clonadas "
            "ElevenLabs (sk_...) + Gemini TTS em PT-BR."
        ),
        (
            "Pendência controlada: Teste 5 (Instagram Resumable Upload) permanece em aberto "
            "nos controles até definição da conta de publicação, sem bloquear M1–M7."
        ),
    ]


def _extract_pending_gate_labels(
    orchestrator: CoreDAGOrchestrator | None,
    episode_id: str,
) -> list[str]:
    if orchestrator is None:
        return []
    try:
        raw_interrupts = orchestrator.pending_interrupts(episode_id)
    except Exception:
        return []
    labels: list[str] = []
    for item in raw_interrupts:
        if isinstance(item, dict):
            stage = str(item.get("stage") or "").strip()
            gate = str(item.get("gate_id") or item.get("gate") or item.get("kind") or "").strip()
            if stage and gate:
                labels.append(f"{stage}/{gate}")
            elif gate:
                labels.append(gate)
            elif stage:
                labels.append(stage)
        elif item:
            labels.append(str(item))
    return labels


def _budget_cap_for_provider(
    finops: FinOpsEngine | None,
    provider_raw: str,
) -> float:
    try:
        mode = MediaProviderMode(provider_raw)
    except ValueError:
        mode = MediaProviderMode.FLOW_DROPZONE
    if finops is not None:
        return round(float(finops.tier_for(mode).hard_cap_usd), 4)
    return 14.00 if mode is MediaProviderMode.GEMINI_API else 2.50


def build_live_status(
    *,
    db: OrchestratorDB | None = None,
    finops: FinOpsEngine | None = None,
    orchestrator: CoreDAGOrchestrator | None = None,
    source: Literal["fastapi_live", "snapshot_json"] = "fastapi_live",
) -> PanelLiveStatus:
    """Constrói snapshot sanitizado de estado da Criação + Operação ao vivo."""
    probes = _default_week1_probes()
    total_w1 = round(sum(p.actual_cost_usd for p in probes), 4)

    recent_episodes: list[LiveEpisodeSummary] = []
    wip_active = 0
    max_wip = 2

    if db is not None:
        wip_active = db.count_active_wip()
        max_wip = db.max_wip
        for row in db.list_episodes(limit=8):
            ep_id = str(row["episode_id"])
            spent_usd, spent_brl = db.get_episode_spend_totals(ep_id)
            provider = str(row.get("media_provider") or MediaProviderMode.FLOW_DROPZONE.value)
            stage_code = _normalize_stage(str(row.get("current_stage") or ""))
            recent_episodes.append(
                LiveEpisodeSummary(
                    episode_id=ep_id,
                    program_id=str(row.get("program_id") or ""),
                    current_stage=stage_code or str(row.get("current_stage") or "M1"),
                    node_id=f"O-{stage_code}" if stage_code else None,
                    status=str(row.get("status") or "RUNNING"),
                    media_provider=provider,
                    spent_usd=round(spent_usd, 6),
                    spent_brl=round(spent_brl, 4),
                    budget_cap_usd=_budget_cap_for_provider(finops, provider),
                    updated_at=str(row.get("updated_at") or ""),
                )
            )

    active_ep = next(
        (
            ep
            for ep in recent_episodes
            if ep.status.upper() not in {"COMPLETED", "PUBLISHED", "FAILED", "ABORTED"}
        ),
        recent_episodes[0] if recent_episodes else None,
    )

    op_status: Literal["IDLE", "RUNNING", "WAITING_HITL", "COMPLETED", "FAILED"] = "IDLE"
    pending_gates: list[str] = []
    active_stage: str | None = None
    active_node_id: str | None = None
    active_subflow_id: str | None = None

    if active_ep is not None:
        active_stage = _normalize_stage(active_ep.current_stage)
        active_node_id = f"O-{active_stage}" if active_stage else None
        active_subflow_id = f"sub_{active_stage.lower()}" if active_stage else None
        pending_gates = _extract_pending_gate_labels(orchestrator, active_ep.episode_id)
        raw_st = active_ep.status.upper()
        if pending_gates or "WAIT" in raw_st or "INTERRUPT" in raw_st or "HITL" in raw_st:
            op_status = "WAITING_HITL"
        elif raw_st in {"COMPLETED", "PUBLISHED"}:
            op_status = "COMPLETED"
        elif raw_st in {"FAILED", "ABORTED"}:
            op_status = "FAILED"
        else:
            op_status = "RUNNING"

    operation = OperationLiveSnapshot(
        status=op_status,
        active_episode_id=active_ep.episode_id if active_ep else None,
        active_stage=active_stage,
        active_node_id=active_node_id,
        active_subflow_id=active_subflow_id,
        media_provider=active_ep.media_provider if active_ep else None,
        pending_gates=pending_gates,
        spent_usd=active_ep.spent_usd if active_ep else 0.0,
        spent_brl=active_ep.spent_brl if active_ep else 0.0,
        budget_cap_usd=active_ep.budget_cap_usd if active_ep else 2.50,
        wip_active=wip_active,
        max_wip=max_wip,
        recent_episodes=recent_episodes,
    )

    creation = CreationProgressSnapshot(
        current_phase="C-F4",
        current_subflow="sub_f4",
        current_node="F4-4",
        current_label="F4-4 · Canon Lock",
        mvp_tag="v0.1.0-mvp+",
        completed_sprints=6,
        total_sprints=6,
        summary=(
            "Sprints 1–6 (125+ testes verdes) e Validação Semana 1 (5/6 probes live verdes "
            "por US$ 0.6660) concluídos. Próximo marco: congelar canon/livro_01/canon.json "
            "(4 ativos canônicos) e rodar Piloto #1 A/B. Teste 5 (Instagram) mantido em aberto."
        ),
    )

    return PanelLiveStatus(
        updated_at=datetime.now(tz=UTC).isoformat(),
        source=source,
        creation=creation,
        week1_total_spent_usd=total_w1,
        week1_budget_cap_usd=2.00,
        week1_probes=probes,
        lessons_learned=_default_lessons_learned(),
        operation=operation,
    )


def export_panel_live_status(
    *,
    output_path: Path = DEFAULT_PANEL_STATUS_PATH,
    db: OrchestratorDB | None = None,
    finops: FinOpsEngine | None = None,
    orchestrator: CoreDAGOrchestrator | None = None,
    db_path: str | Path | None = None,
) -> PanelLiveStatus:
    """Grava `painel/live_status.json` sanitizado a partir do banco SQLite (quando existir)."""
    opened_db: OrchestratorDB | None = None
    resolved_db = db
    resolved_finops = finops

    if resolved_db is None and db_path is not None:
        candidate = Path(db_path)
        if candidate.is_file():
            opened_db = OrchestratorDB(candidate)
            resolved_db = opened_db
            resolved_finops = FinOpsEngine(opened_db)

    try:
        snapshot = build_live_status(
            db=resolved_db,
            finops=resolved_finops,
            orchestrator=orchestrator,
            source="snapshot_json",
        )
    finally:
        if opened_db is not None:
            opened_db.close()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(snapshot.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return snapshot
