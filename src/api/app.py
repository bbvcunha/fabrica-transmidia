"""Servidor local `FastAPI` (`127.0.0.1`) para orquestração `M1–M8`, UI HITL (`M-05`) e Webhooks."""

from __future__ import annotations

import hmac
import json
import mimetypes
import re
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import parse_qs, unquote

import uvicorn
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.api.live_status import REPO_ROOT, build_live_status
from src.api.templates import render_episode_hitl_html
from src.domain.enums import (
    AutonomyStage,
    EndingStrategy,
    ExecutionProfile,
    JobStatus,
    MediaProviderMode,
    ReviewSeverity,
)
from src.domain.governance import (
    AutonomyPolicy,
    ConfigFingerprint,
    ReviewRevisionItem,
    ReviewRevisionList,
)
from src.engines.ffmpeg_master import get_ffmpeg_version
from src.engines.instagram_publisher import create_publisher_from_env
from src.finops.engine import FinOpsEngine
from src.notifications import (
    WebhookAuthError,
    WebhookPayloadError,
    create_composite_notifier_from_env,
    parse_telegram_callback,
    parse_whatsapp_webhook,
)
from src.orchestrator.db import OrchestratorDB, WIPLimitExceededError
from src.orchestrator.graph import CoreDAGOrchestrator, OrchestratorDependencies
from src.orchestrator.nodes.common import parse_gate_decision
from src.orchestrator.state import EpisodeInput, PipelineEnvelope
from src.providers import FlowMcpAccountIsolationError, RoutingMediaProviderAdapter

ALLOWED_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})
_SAFE_EPISODE_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{2,80}$")
_RANGE_HEADER_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
_ALLOWED_MEDIA_SUFFIXES: frozenset[str] = frozenset(
    {".mp4", ".mov", ".png", ".jpg", ".jpeg", ".webp", ".wav"}
)


def validate_bind_host(host: str, *, allow_external_debug: bool = False) -> str:
    """Garante isolamento estrito em `127.0.0.1` (`AGENTS.md` / `Docs/09` M-15)."""
    cleaned = host.strip()
    if cleaned not in ALLOWED_LOOPBACK_HOSTS and not allow_external_debug:
        raise ValueError(
            f"Bind externo bloqueado ({host!r}). Por segurança (AGENTS.md / Docs/09), "
            "a API local e UI HITL devem rodar exclusivamente em 127.0.0.1 "
            "(defina API_ALLOW_EXTERNAL_BIND_DEBUG=true apenas para debug controlado)."
        )
    return cleaned


class APISettings(BaseSettings):
    """Configuração tipada do servidor FastAPI carregada de `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    api_host: str = Field(
        default="127.0.0.1",
        validation_alias=AliasChoices("API_HOST", "APP_HOST"),
    )
    api_port: int = Field(
        default=8000,
        ge=1,
        le=65535,
        validation_alias=AliasChoices("API_PORT", "APP_PORT"),
    )
    api_allow_external_bind_debug: bool = Field(default=False)

    sqlite_db_path: str = Field(default="./data/fabrica_transmidia.db")
    jobs_base_dir: str = Field(default="./jobs")
    inputs_base_dir: str = Field(default="./inputs")
    max_wip_jobs: int = Field(default=2, ge=1, le=10)
    default_media_provider: MediaProviderMode = Field(default=MediaProviderMode.FLOW_DROPZONE)

    finops_usd_brl_rate: float = Field(default=5.80, gt=0.0)
    finops_alert_threshold_pct: float = Field(default=0.70, gt=0.0, lt=1.0)
    finops_hard_stop_threshold_pct: float = Field(default=0.90, gt=0.0, le=1.0)
    autonomy_initial_stage: AutonomyStage = Field(default=AutonomyStage.STAGE_1_CALIBRATION_HITL)

    llm_model_pro: str = Field(default="gemini-4-hydrogen")
    gemini_video_model: str = Field(default="gemini-omni-1.2-flash")
    git_commit_sha: str = Field(default="sprint6-mvp")

    telegram_webhook_secret: str = Field(default="")
    whatsapp_webhook_secret: str = Field(default="")
    whatsapp_verify_token: str = Field(default="")


class CreateEpisodeRequest(BaseModel):
    """Payload de abertura de episódio em `POST /episodes` (`D-00A/B/C`)."""

    model_config = ConfigDict(extra="forbid")

    program_id: str = Field(min_length=2)
    episode_id: str = Field(min_length=2)
    source_text_path: str | None = None
    source_text: str | None = None
    execution_profile: ExecutionProfile = ExecutionProfile.PROFILE_REEL_VIRAL
    media_provider: MediaProviderMode = MediaProviderMode.FLOW_DROPZONE
    ending_strategy: EndingStrategy = EndingStrategy.SERIAL_CLIFFHANGER
    duration_target_sec: int = Field(default=55, ge=15, le=120)
    is_self_owned_ip: bool = True
    third_party_ip_license_ref: str | None = None
    audio_commercial_license_ref: str = Field(default="G-05#LIC-AUDIO-COMMERCIAL")
    seed: int | None = Field(default=42, ge=0)


class TimecodeNoteInput(BaseModel):
    """Nota acionável por timecode submetida em `G-02` via API ou UI `M-05`."""

    model_config = ConfigDict(extra="forbid")

    shot_or_asset_id: str = Field(default="S01", min_length=1)
    timecode_or_frame: str = Field(default="00:00.000", min_length=1)
    severity: ReviewSeverity = ReviewSeverity.CRITICA
    note: str = Field(min_length=3)
    drawover_ref: str | None = None


class GateDecisionRequest(BaseModel):
    """Deliberação humana `#03` em `POST /episodes/{episode_id}/gates/{gate_id}/decision`."""

    model_config = ConfigDict(extra="forbid")

    decision: str = Field(min_length=3)
    abort: bool = False
    approver: str = Field(default="#03_EP", min_length=2)
    conditions: list[str] = Field(default_factory=list)
    notes: list[TimecodeNoteInput] = Field(default_factory=list)


def _validate_safe_episode_id(episode_id: str) -> str:
    cleaned = unquote(episode_id).strip()
    if not _SAFE_EPISODE_ID_RE.match(cleaned) or ".." in cleaned:
        raise HTTPException(status_code=400, detail=f"episode_id inválido: {episode_id!r}")
    return cleaned


def _resolve_safe_episode_media_file(
    *,
    jobs_base_dir: Path,
    episode_id: str,
    raw_filename: str,
) -> Path:
    """Resolve arquivo de mídia dentro de `jobs/<episode_id>/` bloqueando *path traversal*."""
    safe_ep = _validate_safe_episode_id(episode_id)
    decoded = unquote(raw_filename).strip()
    if (
        not decoded
        or "\x00" in decoded
        or "\\" in decoded
        or decoded.startswith("/")
        or ".." in decoded.split("/")
        or ".." in PurePosixPath(decoded).parts
    ):
        raise HTTPException(
            status_code=400,
            detail="Acesso negado: tentativa de path traversal ou caminho inválido.",
        )

    rel_posix = PurePosixPath(decoded)
    suffix = rel_posix.suffix.lower()
    if suffix not in _ALLOWED_MEDIA_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"Extensão de mídia não permitida: {suffix or '<vazia>'}.",
        )

    ep_root = (jobs_base_dir / safe_ep).resolve()
    candidates = [
        ep_root / Path(*rel_posix.parts),
        ep_root / "master" / rel_posix.name,
        ep_root / "media" / rel_posix.name,
        ep_root / "inbox_flow" / rel_posix.name,
    ]
    for cand in candidates:
        resolved = cand.resolve()
        if not resolved.is_relative_to(ep_root):
            raise HTTPException(
                status_code=403,
                detail="Acesso bloqueado fora do diretório isolado do episódio.",
            )
        if resolved.is_file():
            return resolved

    raise HTTPException(
        status_code=404,
        detail=f"Mídia {decoded!r} não encontrada para o episódio {safe_ep!r}.",
    )


def _parse_byte_range(range_header: str, file_size: int) -> tuple[int, int]:
    """Valida cabeçalho HTTP `Range: bytes=start-end` (RFC 9110) ou levanta HTTP 416."""
    headers_416 = {"Content-Range": f"bytes */{file_size}"}
    if file_size <= 0:
        raise HTTPException(status_code=416, detail="Arquivo vazio.", headers=headers_416)

    match = _RANGE_HEADER_RE.match(range_header.strip())
    if match is None:
        raise HTTPException(
            status_code=416,
            detail=f"Cabeçalho Range malformado: {range_header!r}",
            headers=headers_416,
        )
    start_str, end_str = match.group(1), match.group(2)
    if not start_str and not end_str:
        raise HTTPException(
            status_code=416,
            detail="Intervalo Range vazio ('bytes=-').",
            headers=headers_416,
        )

    if start_str and end_str:
        start = int(start_str)
        end = int(end_str)
        if start > end or start >= file_size:
            raise HTTPException(
                status_code=416,
                detail="Intervalo fora dos limites do arquivo.",
                headers=headers_416,
            )
        return start, min(end, file_size - 1)

    if start_str:
        start = int(start_str)
        if start >= file_size:
            raise HTTPException(
                status_code=416,
                detail="Offset inicial acima do tamanho do arquivo.",
                headers=headers_416,
            )
        return start, file_size - 1

    suffix_len = int(end_str)
    if suffix_len <= 0:
        raise HTTPException(
            status_code=416,
            detail="Sufixo de bytes deve ser > 0.",
            headers=headers_416,
        )
    start = max(0, file_size - suffix_len)
    return start, file_size - 1


def _find_preview_media_filename(
    jobs_base_dir: Path,
    episode_id: str,
    env: PipelineEnvelope | None,
) -> str | None:
    if env is not None and env.master_video_uri:
        master_p = Path(env.master_video_uri)
        if master_p.is_file():
            return master_p.name
    ep_dir = jobs_base_dir / episode_id
    for subdir in ("master", "media", "inbox_flow"):
        folder = ep_dir / subdir
        if folder.is_dir():
            for ext in ("*.mp4", "*.png"):
                matches = sorted(folder.glob(ext))
                if matches:
                    return matches[0].name
    return None


def _build_episode_response(
    *,
    episode_id: str,
    db: OrchestratorDB,
    finops: FinOpsEngine,
    orchestrator: CoreDAGOrchestrator,
    jobs_base_dir: Path,
) -> dict[str, Any]:
    ep_row = db.get_episode(episode_id)
    if ep_row is None:
        raise HTTPException(status_code=404, detail=f"Episódio {episode_id!r} não encontrado.")

    mode = MediaProviderMode(str(ep_row["media_provider"]))
    tier = finops.tier_for(mode)
    spent_usd, spent_brl = db.get_episode_spend_totals(episode_id)

    env: PipelineEnvelope | None = None
    pending: list[Any] = []
    try:
        pending = orchestrator.pending_interrupts(episode_id)
        env = orchestrator.get_state_envelope(episode_id)
    except Exception:
        env = None

    gov_rows = db.list_governance_records(episode_id)
    gov_by_class: dict[str, list[Any]] = {
        "G-01": [],
        "G-02": [],
        "G-03": [],
        "G-04": [],
        "G-05": [],
        "G-06": [],
        "D-01B": [],
        "D-48B": [],
        "D-67": [],
    }
    for row in gov_rows:
        cls_name = str(row["artifact_class"])
        parsed_payload = json.loads(str(row["payload_json"]))
        gov_by_class.setdefault(cls_name, []).append(parsed_payload)

    first_pending = pending[0] if (pending and isinstance(pending[0], dict)) else {}
    cpi = float(first_pending.get("cpi") or (env.cpi if env is not None else 1.0))
    alerts = list(env.finops_alerts) if env is not None else []
    blueprint_dump = (
        env.retention_blueprint.model_dump(mode="json")
        if (env is not None and env.retention_blueprint is not None)
        else first_pending.get("retention_blueprint")
    )
    shadow_dump = (
        [r.model_dump(mode="json") for r in env.shadow_critic_records]
        if env is not None
        else []
    )
    shots_dump = (
        [s.model_dump(mode="json") for s in env.shots]
        if (env is not None and env.shots)
        else list(first_pending.get("shots") or [])
    )
    master_uri = (
        env.master_video_uri
        if (env is not None and env.master_video_uri)
        else first_pending.get("master_video_uri")
    )

    return {
        "episode_id": episode_id,
        "program_id": str(ep_row["program_id"]),
        "execution_profile": str(ep_row["execution_profile"]),
        "media_provider": mode.value,
        "status": str(ep_row["status"]),
        "current_stage": str(ep_row["current_stage"]),
        "hold_rate_3s": ep_row["hold_rate_3s"],
        "published_media_id": env.published_media_id if env is not None else None,
        "master_video_uri": master_uri,
        "preview_media_filename": _find_preview_media_filename(jobs_base_dir, episode_id, env),
        "finops": {
            "spent_usd": spent_usd,
            "spent_brl": spent_brl,
            "budget_cap_usd": tier.hard_cap_usd,
            "baseline_usd": tier.baseline_usd,
            "cpi": cpi,
            "alerts": alerts,
            "transactions_count": len(db.list_finops_transactions(episode_id)),
        },
        "governance": gov_by_class,
        "shadow_critic_records": shadow_dump,
        "retention_blueprint": blueprint_dump,
        "shots": shots_dump,
        "pending_hitl": pending,
        "updated_at": str(ep_row["updated_at"]),
    }


async def _parse_gate_decision_input(request: Request) -> GateDecisionRequest:
    content_type = (request.headers.get("content-type") or "").lower()
    raw_bytes = await request.body()
    if "application/x-www-form-urlencoded" in content_type:
        form = parse_qs(raw_bytes.decode("utf-8"), keep_blank_values=True)
        decision = (form.get("decision") or ["APPROVE"])[0].strip()
        note_text = (form.get("note") or [""])[0].strip()
        shot_id = (form.get("shot_or_asset_id") or ["S01"])[0].strip() or "S01"
        tc = (form.get("timecode_or_frame") or ["00:00.000"])[0].strip() or "00:00.000"
        sev_raw = (form.get("severity") or ["CRITICA"])[0].strip().upper()
        notes: list[TimecodeNoteInput] = []
        if len(note_text) >= 3:
            notes.append(
                TimecodeNoteInput(
                    shot_or_asset_id=shot_id,
                    timecode_or_frame=tc,
                    severity=ReviewSeverity(sev_raw),
                    note=note_text,
                )
            )
        return GateDecisionRequest(
            decision=decision,
            abort=decision.upper() == "ABORT",
            notes=notes,
        )

    data = json.loads(raw_bytes.decode("utf-8")) if raw_bytes else {}
    return GateDecisionRequest.model_validate(data)


def build_default_dependencies(settings: APISettings) -> OrchestratorDependencies:
    """Constroi `OrchestratorDependencies` conectando provedores, FinOps, IG e Notifiers reais."""
    db = OrchestratorDB(settings.sqlite_db_path, max_wip=settings.max_wip_jobs)
    finops = FinOpsEngine(
        db,
        fx_usd_brl=settings.finops_usd_brl_rate,
        alert_threshold_pct=settings.finops_alert_threshold_pct,
        hard_stop_threshold_pct=settings.finops_hard_stop_threshold_pct,
    )
    notifier = create_composite_notifier_from_env()
    router_provider = RoutingMediaProviderAdapter(
        db=db,
        finops=finops,
        notifier=notifier,
        jobs_base_dir=settings.jobs_base_dir,
        default_mode=settings.default_media_provider,
    )
    publisher = create_publisher_from_env(db=db, jobs_base_dir=settings.jobs_base_dir)
    return OrchestratorDependencies(
        db=db,
        finops=finops,
        media_provider=router_provider,
        publisher=publisher,
        notifier=notifier,
    )


def create_app(
    *,
    settings: APISettings | None = None,
    deps: OrchestratorDependencies | None = None,
) -> FastAPI:
    """Factory FastAPI estritamente restrita a loopback (`127.0.0.1`) com UI HITL `M-05`."""
    cfg = settings if settings is not None else APISettings()
    validate_bind_host(cfg.api_host, allow_external_debug=cfg.api_allow_external_bind_debug)

    owns_db = deps is None
    resolved_deps = deps if deps is not None else build_default_dependencies(cfg)
    orchestrator = CoreDAGOrchestrator(resolved_deps)
    jobs_dir = Path(cfg.jobs_base_dir)
    inputs_dir = Path(cfg.inputs_base_dir)
    jobs_dir.mkdir(parents=True, exist_ok=True)
    inputs_dir.mkdir(parents=True, exist_ok=True)

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if owns_db:
                resolved_deps.db.close()

    app = FastAPI(
        title="fabrica-transmidia — Orquestrador Local & HITL #03 (M-05)",
        version="2.0.0",
        lifespan=_lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "https://bbvcunha.github.io",
            "http://127.0.0.1:8000",
            "http://localhost:8000",
        ],
        allow_methods=["GET", "OPTIONS"],
        allow_headers=["*"],
    )
    app.state.settings = cfg
    app.state.deps = resolved_deps
    app.state.db = resolved_deps.db
    app.state.finops = resolved_deps.finops
    app.state.orchestrator = orchestrator

    @app.get("/health")
    def get_health() -> dict[str, Any]:
        return {
            "status": "ok",
            "host": cfg.api_host,
            "journal_mode": resolved_deps.db.journal_mode(),
            "active_wip": resolved_deps.db.count_active_wip(),
            "max_wip": resolved_deps.db.max_wip,
        }

    @app.post("/episodes", status_code=201)
    def post_create_episode(req: CreateEpisodeRequest) -> dict[str, Any]:
        safe_ep_id = _validate_safe_episode_id(req.episode_id)
        if (
            req.media_provider is MediaProviderMode.FLOW_MCP_BRIDGE
            and isinstance(resolved_deps.media_provider, RoutingMediaProviderAdapter)
        ):
            try:
                resolved_deps.media_provider.adapter_for_mode(MediaProviderMode.FLOW_MCP_BRIDGE)
            except FlowMcpAccountIsolationError as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc

        if req.source_text_path:
            source_path = req.source_text_path
        elif req.source_text and req.source_text.strip():
            written = inputs_dir / f"{safe_ep_id}_d00a.txt"
            written.write_text(req.source_text.strip(), encoding="utf-8")
            source_path = str(written)
        else:
            raise HTTPException(
                status_code=422,
                detail="Informe source_text_path ou source_text para abrir o episódio.",
            )

        ep_input = EpisodeInput(
            program_id=req.program_id,
            episode_id=safe_ep_id,
            source_text_path=source_path,
            execution_profile=req.execution_profile,
            media_provider=req.media_provider,
            ending_strategy=req.ending_strategy,
            duration_target_sec=req.duration_target_sec,
            is_self_owned_ip=req.is_self_owned_ip,
            third_party_ip_license_ref=req.third_party_ip_license_ref,
            audio_commercial_license_ref=req.audio_commercial_license_ref,
        )
        media_model = (
            cfg.gemini_video_model
            if req.media_provider is MediaProviderMode.GEMINI_API
            else "google-flow-pro"
        )
        try:
            ffmpeg_ver = get_ffmpeg_version()
        except Exception:
            ffmpeg_ver = "ffmpeg-unavailable"

        fp = ConfigFingerprint(
            git_commit=cfg.git_commit_sha,
            prompt_template_version="2.0.0",
            llm_model_id=cfg.llm_model_pro,
            media_provider_mode=req.media_provider,
            media_model_id=media_model,
            seed=req.seed,
            ffmpeg_version=ffmpeg_ver,
        )
        policy = AutonomyPolicy(current_stage=cfg.autonomy_initial_stage)

        try:
            orchestrator.start_episode(
                episode_input=ep_input,
                config_fingerprint=fp,
                autonomy_policy=policy,
            )
        except WIPLimitExceededError as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc

        return _build_episode_response(
            episode_id=safe_ep_id,
            db=resolved_deps.db,
            finops=resolved_deps.finops,
            orchestrator=orchestrator,
            jobs_base_dir=jobs_dir,
        )

    @app.get("/episodes")
    def get_episodes_list() -> dict[str, Any]:
        rows = resolved_deps.db.list_episodes()
        return {"count": len(rows), "episodes": rows}

    @app.get("/episodes/{episode_id}")
    def get_episode_detail(episode_id: str) -> dict[str, Any]:
        safe_ep = _validate_safe_episode_id(episode_id)
        return _build_episode_response(
            episode_id=safe_ep,
            db=resolved_deps.db,
            finops=resolved_deps.finops,
            orchestrator=orchestrator,
            jobs_base_dir=jobs_dir,
        )

    @app.get("/episodes/{episode_id}/media/{filename:path}")
    def get_episode_media(episode_id: str, filename: str, request: Request) -> Response:
        media_file = _resolve_safe_episode_media_file(
            jobs_base_dir=jobs_dir,
            episode_id=episode_id,
            raw_filename=filename,
        )
        file_size = media_file.stat().st_size
        mime_type, _ = mimetypes.guess_type(str(media_file))
        resolved_mime = mime_type or "application/octet-stream"

        range_hdr = request.headers.get("range")
        if range_hdr is not None:
            start, end = _parse_byte_range(range_hdr, file_size)
            length = end - start + 1
            with media_file.open("rb") as handle:
                handle.seek(start)
                chunk = handle.read(length)
            return Response(
                content=chunk,
                status_code=206,
                media_type=resolved_mime,
                headers={
                    "Content-Range": f"bytes {start}-{end}/{file_size}",
                    "Accept-Ranges": "bytes",
                    "Content-Length": str(len(chunk)),
                },
            )

        data = media_file.read_bytes()
        return Response(
            content=data,
            status_code=200,
            media_type=resolved_mime,
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": str(len(data)),
            },
        )

    @app.post("/episodes/{episode_id}/gates/{gate_id:path}/decision", response_model=None)
    async def post_gate_decision(
        episode_id: str,
        gate_id: str,
        request: Request,
    ) -> dict[str, Any] | RedirectResponse:
        safe_ep = _validate_safe_episode_id(episode_id)
        if resolved_deps.db.get_episode(safe_ep) is None:
            raise HTTPException(status_code=404, detail=f"Episódio {safe_ep!r} não encontrado.")

        body = await _parse_gate_decision_input(request)
        normalized_decision = parse_gate_decision(body.decision)
        is_abort = body.abort or body.decision.strip().upper() == "ABORT"

        resume_payload: dict[str, Any] = {
            "decision": normalized_decision.value,
            "abort": is_abort,
            "approver": body.approver,
            "gate_id": gate_id,
            "conditions": body.conditions,
        }

        if body.notes:
            existing_g02 = resolved_deps.db.list_governance_records(safe_ep, artifact_class="G-02")
            round_num = len(existing_g02) + 1
            task_id = gate_id.split("/")[0] if "/" in gate_id else gate_id
            g02 = ReviewRevisionList(
                review_id=f"G02-{safe_ep}-R{round_num}-{uuid.uuid4().hex[:6].upper()}",
                task_id=task_id,
                round_number=round_num,
                items=[
                    ReviewRevisionItem(
                        shot_or_asset_id=item.shot_or_asset_id,
                        timecode_or_frame=item.timecode_or_frame,
                        severity=item.severity,
                        note=item.note,
                        drawover_ref=item.drawover_ref,
                    )
                    for item in body.notes
                ],
            )
            env_fp: ConfigFingerprint | None = None
            try:
                env_fp = orchestrator.get_state_envelope(safe_ep).config_fingerprint
            except Exception:
                env_fp = None
            resolved_deps.db.append_governance_record(
                episode_id=safe_ep,
                artifact_class="G-02",
                artifact_id=g02.review_id,
                payload=g02,
                config_fingerprint=env_fp,
            )
            resume_payload["g02_review"] = g02.model_dump(mode="json")
            resume_payload["g02_persisted_in_db"] = True

        orchestrator.resume_episode(safe_ep, resume_payload)

        content_type = (request.headers.get("content-type") or "").lower()
        if "application/x-www-form-urlencoded" in content_type:
            return RedirectResponse(url=f"/ui/episodes/{safe_ep}", status_code=303)

        return _build_episode_response(
            episode_id=safe_ep,
            db=resolved_deps.db,
            finops=resolved_deps.finops,
            orchestrator=orchestrator,
            jobs_base_dir=jobs_dir,
        )

    @app.post("/episodes/{episode_id}/dropzone/ingest")
    def post_dropzone_ingest(episode_id: str) -> dict[str, Any]:
        safe_ep = _validate_safe_episode_id(episode_id)
        ep_row = resolved_deps.db.get_episode(safe_ep)
        if ep_row is None:
            raise HTTPException(status_code=404, detail=f"Episódio {safe_ep!r} não encontrado.")
        if str(ep_row["status"]) != JobStatus.WAITING_DROPZONE.value:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Episódio {safe_ep!r} não aguarda ingestão em inbox_flow/ "
                    f"(status atual: {ep_row['status']})."
                ),
            )

        orchestrator.resume_episode(safe_ep, {"decision": "DROPZONE_INGEST"})
        return _build_episode_response(
            episode_id=safe_ep,
            db=resolved_deps.db,
            finops=resolved_deps.finops,
            orchestrator=orchestrator,
            jobs_base_dir=jobs_dir,
        )

    @app.get("/webhooks/whatsapp", response_class=PlainTextResponse)
    def get_whatsapp_webhook_handshake(
        hub_mode: str = Query(default="", alias="hub.mode"),
        hub_verify_token: str = Query(default="", alias="hub.verify_token"),
        hub_challenge: str = Query(default="", alias="hub.challenge"),
    ) -> PlainTextResponse:
        expected = cfg.whatsapp_verify_token.strip() or cfg.whatsapp_webhook_secret.strip()
        if (
            hub_mode != "subscribe"
            or not expected
            or not hub_verify_token
            or not hmac.compare_digest(hub_verify_token, expected)
        ):
            raise HTTPException(
                status_code=403,
                detail="Falha na verificação do webhook WhatsApp (hub.mode / hub.verify_token).",
            )
        return PlainTextResponse(content=hub_challenge, status_code=200)

    @app.post("/webhooks/telegram")
    async def post_telegram_webhook(
        request: Request,
        background_tasks: BackgroundTasks,
    ) -> dict[str, Any]:
        raw = await request.body()
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else {}
            parsed = parse_telegram_callback(
                payload,
                headers=dict(request.headers),
                expected_secret_token=cfg.telegram_webhook_secret,
            )
        except WebhookAuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        except (WebhookPayloadError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        if resolved_deps.db.get_episode(parsed.episode_id) is None:
            raise HTTPException(
                status_code=404,
                detail=f"Episódio {parsed.episode_id!r} não encontrado.",
            )

        if parsed.callback_id:
            dedup_key = f"telegram:{parsed.callback_id}"
            is_new = resolved_deps.db.register_webhook_callback_once(
                dedup_key,
                channel=parsed.channel.value,
                episode_id=parsed.episode_id,
            )
            if not is_new:
                return {
                    "status": "duplicate_ignored",
                    "channel": parsed.channel.value,
                    "episode_id": parsed.episode_id,
                    "gate_id": parsed.gate_id,
                    "callback_id": parsed.callback_id,
                }

        background_tasks.add_task(
            orchestrator.resume_episode,
            parsed.episode_id,
            parsed.to_resume_payload(),
        )
        return {
            "status": "accepted",
            "channel": parsed.channel.value,
            "episode_id": parsed.episode_id,
            "gate_id": parsed.gate_id,
            "decision": parsed.decision.value,
            "callback_id": parsed.callback_id,
        }

    @app.post("/webhooks/whatsapp")
    async def post_whatsapp_webhook(
        request: Request,
        background_tasks: BackgroundTasks,
    ) -> dict[str, Any]:
        raw = await request.body()
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else {}
            parsed = parse_whatsapp_webhook(
                payload,
                headers=dict(request.headers),
                expected_secret_token=cfg.whatsapp_webhook_secret,
                raw_body=raw,
            )
        except WebhookAuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        except (WebhookPayloadError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        if resolved_deps.db.get_episode(parsed.episode_id) is None:
            raise HTTPException(
                status_code=404,
                detail=f"Episódio {parsed.episode_id!r} não encontrado.",
            )

        if parsed.callback_id:
            dedup_key = f"whatsapp:{parsed.callback_id}"
            is_new = resolved_deps.db.register_webhook_callback_once(
                dedup_key,
                channel=parsed.channel.value,
                episode_id=parsed.episode_id,
            )
            if not is_new:
                return {
                    "status": "duplicate_ignored",
                    "channel": parsed.channel.value,
                    "episode_id": parsed.episode_id,
                    "gate_id": parsed.gate_id,
                    "callback_id": parsed.callback_id,
                }

        background_tasks.add_task(
            orchestrator.resume_episode,
            parsed.episode_id,
            parsed.to_resume_payload(),
        )
        return {
            "status": "accepted",
            "channel": parsed.channel.value,
            "episode_id": parsed.episode_id,
            "gate_id": parsed.gate_id,
            "decision": parsed.decision.value,
            "callback_id": parsed.callback_id,
        }

    @app.get("/ui/episodes/{episode_id}", response_class=HTMLResponse)
    def get_episode_hitl_ui(episode_id: str) -> HTMLResponse:
        safe_ep = _validate_safe_episode_id(episode_id)
        summary = _build_episode_response(
            episode_id=safe_ep,
            db=resolved_deps.db,
            finops=resolved_deps.finops,
            orchestrator=orchestrator,
            jobs_base_dir=jobs_dir,
        )
        return HTMLResponse(content=render_episode_hitl_html(summary))

    @app.get("/episodes/{episode_id}/gates/{gate_id:path}")
    def redirect_hitl_link_to_ui(episode_id: str, gate_id: str) -> RedirectResponse:
        del gate_id
        safe_ep = _validate_safe_episode_id(episode_id)
        return RedirectResponse(url=f"/ui/episodes/{safe_ep}", status_code=307)

    @app.get("/api/live-status")
    def get_live_status() -> JSONResponse:
        snapshot = build_live_status(
            db=resolved_deps.db,
            finops=resolved_deps.finops,
            orchestrator=orchestrator,
            source="fastapi_live",
        )
        return JSONResponse(
            content=snapshot.model_dump(mode="json"),
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/painel/live_status.json")
    def get_panel_live_status_json() -> JSONResponse:
        snapshot = build_live_status(
            db=resolved_deps.db,
            finops=resolved_deps.finops,
            orchestrator=orchestrator,
            source="fastapi_live",
        )
        return JSONResponse(
            content=snapshot.model_dump(mode="json"),
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/painel/", response_class=HTMLResponse)
    def get_panel_html() -> HTMLResponse:
        panel_file = REPO_ROOT / "painel" / "index.html"
        if not panel_file.is_file():
            raise HTTPException(status_code=404, detail="painel/index.html não encontrado.")
        return HTMLResponse(content=panel_file.read_text(encoding="utf-8"))

    return app


def run_server() -> None:
    """Inicia servidor `uvicorn` estritamente em `127.0.0.1`."""
    cfg = APISettings()
    host = validate_bind_host(cfg.api_host, allow_external_debug=cfg.api_allow_external_bind_debug)
    uvicorn.run(
        "src.api.app:create_app",
        factory=True,
        host=host,
        port=cfg.api_port,
        reload=False,
    )


if __name__ == "__main__":
    run_server()
