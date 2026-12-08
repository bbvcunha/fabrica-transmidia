"""`FlowMcpBridgeAdapter`: conector opcional experimental em conta Google secundária isolada.

Regras Duras (`AGENTS.md` e `Docs/09` Seção 3 / `R-02`):
- Exige confirmação explícita `FLOW_MCP_SECONDARY_ACCOUNT_CONFIRMED=true` — recusa instanciar ou
  executar sobre conta principal ou sem confirmação explícita.
- Zero horas gastas consertando seletor DOM quebrado: qualquer erro de seletor DOM, timeout de
  sessão, erro HTTP ou recusa `"Unusual Activity"` aciona o *Circuit Breaker* imediato, grava `G-06`
  (`R-02`, `TRIGGERED`) no `OrchestratorDB` e comuta o plano imediatamente para `gemini_api` (se
  configurado e dentro do teto FinOps `G-04`) ou `flow_dropzone`.
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import httpx
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.domain.enums import JobStatus, MediaProviderMode, RiskStatus, RiskType
from src.domain.governance import ConfigFingerprint, RiskEntry, RiskRegister
from src.finops.engine import FinOpsEngine
from src.notifications.hitl import NotificationChannel
from src.orchestrator.db import OrchestratorDB
from src.providers.base import (
    ConversationalEditRequest,
    KeyframeRequest,
    MediaArtifactResult,
    MediaProviderAdapter,
    VideoShotRequest,
    compute_file_sha256,
)
from src.providers.flow_dropzone import FlowDropzoneAdapter

_CIRCUIT_BREAKER_KEYWORDS: tuple[str, ...] = (
    "unusual activity",
    "unusual_activity",
    "selector",
    "dom",
    "element not found",
    "session expired",
    "login required",
    "captcha",
    "verify you are human",
)


class FlowMcpAccountIsolationError(PermissionError):
    """Bloqueia execução do `flow_mcp_bridge` sem confirmação de conta Google secundária isolada."""


class FlowMcpBridgeSettings(BaseSettings):
    """Configuração tipada do `FlowMcpBridgeAdapter` carregada de `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    flow_mcp_secondary_account_confirmed: bool = Field(default=False)
    flow_mcp_bridge_url: str = Field(default="http://127.0.0.1:8787")
    flow_mcp_request_timeout_sec: float = Field(default=60.0, gt=0.0)
    flow_mcp_estimated_gemini_fallback_sec_usd: float = Field(default=0.07, ge=0.0)


class FlowMcpBridgeAdapter(MediaProviderAdapter):
    """Conector fino para bridge MCP (`Pho3niX90/flow-mcp` / `gflow-cli`) em conta isolada."""

    def __init__(
        self,
        *,
        jobs_base_dir: str | Path = "./jobs",
        db: OrchestratorDB | None = None,
        finops: FinOpsEngine | None = None,
        config_fingerprint: ConfigFingerprint | None = None,
        notifier: NotificationChannel | None = None,
        dropzone_fallback: MediaProviderAdapter | None = None,
        gemini_fallback: MediaProviderAdapter | None = None,
        settings: FlowMcpBridgeSettings | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.settings = settings if settings is not None else FlowMcpBridgeSettings()
        if not self.settings.flow_mcp_secondary_account_confirmed:
            raise FlowMcpAccountIsolationError(
                "Proibido usar flow_mcp_bridge sem conta Google secundária dedicada confirmada. "
                "Defina FLOW_MCP_SECONDARY_ACCOUNT_CONFIRMED=true somente em conta secundária "
                "isolada (jamais na conta principal — AGENTS.md / Docs/09 Seção 3)."
            )
        bridge_url = self.settings.flow_mcp_bridge_url.strip().rstrip("/")
        if not bridge_url:
            raise ValueError("FLOW_MCP_BRIDGE_URL não pode ser vazio quando flow_mcp_bridge ativo.")

        self.jobs_base_dir = Path(jobs_base_dir)
        self.bridge_url = bridge_url
        self.db = db
        self.finops = finops
        self.config_fingerprint = config_fingerprint
        self.notifier = notifier
        self.dropzone_fallback: MediaProviderAdapter = dropzone_fallback or FlowDropzoneAdapter(
            jobs_base_dir=self.jobs_base_dir
        )
        self.gemini_fallback = gemini_fallback
        self._http_client = http_client
        self._owns_client = http_client is None
        self.circuit_breaker_tripped: bool = False
        self.last_trip_reason: str | None = None

    @property
    def mode(self) -> MediaProviderMode:
        return MediaProviderMode.FLOW_MCP_BRIDGE

    def _client(self) -> httpx.Client:
        if self._http_client is None:
            self._http_client = httpx.Client(timeout=self.settings.flow_mcp_request_timeout_sec)
        return self._http_client

    def close(self) -> None:
        """Fecha `httpx.Client` interno caso tenha sido criado pelo próprio adapter."""
        if self._owns_client and self._http_client is not None:
            self._http_client.close()

    def _select_fallback_adapter(
        self,
        *,
        episode_id: str,
        estimated_duration_sec: float = 5.0,
    ) -> MediaProviderAdapter:
        """Escolhe `gemini_api` se dentro do teto FinOps `G-04`, senão `flow_dropzone`."""
        if self.gemini_fallback is not None and self.finops is not None and self.db is not None:
            spent_usd, _ = self.db.get_episode_spend_totals(episode_id)
            tier = self.finops.tier_for(MediaProviderMode.GEMINI_API)
            g04_limit = tier.hard_cap_usd * self.finops.hard_stop_threshold_pct
            est_cost = max(1.0, estimated_duration_sec) * (
                self.settings.flow_mcp_estimated_gemini_fallback_sec_usd
            )
            if (spent_usd + est_cost) <= g04_limit:
                return self.gemini_fallback
        return self.dropzone_fallback

    def _trip_circuit_breaker(
        self,
        *,
        episode_id: str,
        reason: str,
        fallback_mode: MediaProviderMode,
    ) -> None:
        first_trip = not self.circuit_breaker_tripped
        self.circuit_breaker_tripped = True
        self.last_trip_reason = reason

        if first_trip and self.db is not None:
            ep_row = self.db.get_episode(episode_id)
            program_id = str(ep_row["program_id"]) if ep_row is not None else "UNKNOWN_PROGRAM"
            risk_reg = RiskRegister(
                program_id=program_id,
                entries=[
                    RiskEntry(
                        risk_id="R-02",
                        risk_type=RiskType.THREAT,
                        title="Quebra de UI ou bloqueio Unusual Activity em automação Flow",
                        trigger=reason[:240],
                        pre_approved_response=(
                            f"Circuit Breaker ativado: bloqueio imediato do flow_mcp_bridge -> "
                            f"comutação automática para {fallback_mode.value}."
                        ),
                        owner="Core_DAG_Orchestrator",
                        status=RiskStatus.TRIGGERED,
                    )
                ],
            )
            if ep_row is not None:
                self.db.append_governance_record(
                    episode_id=episode_id,
                    artifact_class="G-06",
                    artifact_id="R-02",
                    payload=risk_reg,
                    config_fingerprint=self.config_fingerprint,
                )

        if first_trip and self.notifier is not None:
            self.notifier.send_alert(
                episode_id=episode_id,
                title="FLOW_MCP_CIRCUIT_BREAKER_R02",
                message=f"Comutando para {fallback_mode.value}: {reason}",
            )

    def _post_bridge(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        resp = self._client().post(f"{self.bridge_url}{endpoint}", json=payload)
        body_text = resp.text
        lowered = body_text.lower()
        if resp.status_code >= 400 or any(kw in lowered for kw in _CIRCUIT_BREAKER_KEYWORDS):
            raise RuntimeError(f"HTTP {resp.status_code}: {body_text[:300]}")
        parsed: dict[str, Any] = resp.json()
        err_field = str(parsed.get("error", "") or "")
        if err_field:
            raise RuntimeError(err_field)
        return parsed

    def _save_bridge_artifact(
        self,
        *,
        episode_id: str,
        filename: str,
        data: dict[str, Any],
    ) -> tuple[Path, str]:
        media_dir = self.jobs_base_dir / episode_id / "media"
        media_dir.mkdir(parents=True, exist_ok=True)
        dest = media_dir / filename
        if "data_base64" in data and data["data_base64"]:
            dest.write_bytes(base64.b64decode(str(data["data_base64"])))
        elif "local_path" in data and Path(str(data["local_path"])).is_file():
            dest.write_bytes(Path(str(data["local_path"])).read_bytes())
        else:
            raise RuntimeError("Resposta do bridge MCP não trouxe data_base64 nem local_path.")
        return dest, compute_file_sha256(dest)

    def generate_keyframe(self, request: KeyframeRequest) -> MediaArtifactResult:
        if self.circuit_breaker_tripped:
            fb = self._select_fallback_adapter(
                episode_id=request.episode_id,
                estimated_duration_sec=1.0,
            )
            return fb.generate_keyframe(request)

        try:
            res = self._post_bridge(
                "/v1/keyframes",
                {
                    "episode_id": request.episode_id,
                    "shot_id": request.shot_id,
                    "idempotency_key": request.idempotency_key,
                    "prompt": request.prompt,
                    "reference_uris": request.reference_uris,
                    "seed": request.seed,
                },
            )
            out_path, sha = self._save_bridge_artifact(
                episode_id=request.episode_id,
                filename=f"{request.shot_id}_keyframe.png",
                data=res,
            )
            return MediaArtifactResult(
                status=JobStatus.COMPLETED,
                asset_path=str(out_path),
                asset_sha256=sha,
                remote_job_id=str(res.get("job_id") or f"flow_mcp:kf:{request.shot_id}"),
                cost_usd=0.0,
                model_id="flow-mcp-still",
            )
        except Exception as exc:
            fb = self._select_fallback_adapter(
                episode_id=request.episode_id,
                estimated_duration_sec=1.0,
            )
            self._trip_circuit_breaker(
                episode_id=request.episode_id,
                reason=str(exc),
                fallback_mode=fb.mode,
            )
            return fb.generate_keyframe(request)

    def generate_video(self, request: VideoShotRequest) -> MediaArtifactResult:
        if self.circuit_breaker_tripped:
            fb = self._select_fallback_adapter(
                episode_id=request.episode_id,
                estimated_duration_sec=request.duration_sec,
            )
            return fb.generate_video(request)

        try:
            res = self._post_bridge(
                "/v1/videos",
                {
                    "episode_id": request.episode_id,
                    "shot_id": request.shot_id,
                    "idempotency_key": request.idempotency_key,
                    "prompt": request.prompt,
                    "duration_sec": request.duration_sec,
                    "keyframe_uri": request.keyframe_uri,
                    "reference_uris": request.reference_uris,
                    "seed": request.seed,
                },
            )
            out_path, sha = self._save_bridge_artifact(
                episode_id=request.episode_id,
                filename=f"{request.shot_id}.mp4",
                data=res,
            )
            return MediaArtifactResult(
                status=JobStatus.COMPLETED,
                asset_path=str(out_path),
                asset_sha256=sha,
                remote_job_id=str(res.get("job_id") or f"flow_mcp:vid:{request.shot_id}"),
                cost_usd=0.0,
                model_id="flow-mcp-video",
            )
        except Exception as exc:
            fb = self._select_fallback_adapter(
                episode_id=request.episode_id,
                estimated_duration_sec=request.duration_sec,
            )
            self._trip_circuit_breaker(
                episode_id=request.episode_id,
                reason=str(exc),
                fallback_mode=fb.mode,
            )
            return fb.generate_video(request)

    def reconcile_job(
        self,
        *,
        episode_id: str,
        shot_id: str,
        idempotency_key: str,
        remote_job_id: str | None,
    ) -> MediaArtifactResult:
        fb = self._select_fallback_adapter(episode_id=episode_id)
        return fb.reconcile_job(
            episode_id=episode_id,
            shot_id=shot_id,
            idempotency_key=idempotency_key,
            remote_job_id=remote_job_id,
        )

    def conversational_edit(self, request: ConversationalEditRequest) -> MediaArtifactResult:
        raise NotImplementedError(
            f"CONVERSATIONAL_EDIT não é suportado em {self.mode.value} (shot={request.shot_id})."
        )
