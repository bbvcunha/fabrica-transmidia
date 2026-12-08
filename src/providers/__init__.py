"""MediaProviderAdapter: conectores de mídia (`flow_dropzone`, `gemini_api`, `flow_mcp_bridge`)."""

from __future__ import annotations

from pathlib import Path

from src.domain.enums import MediaProviderMode
from src.domain.governance import ConfigFingerprint
from src.finops.engine import FinOpsEngine
from src.notifications.hitl import NotificationChannel
from src.orchestrator.db import OrchestratorDB
from src.providers.base import (
    ConversationalEditRequest,
    DropzonePendingError,
    KeyframeRequest,
    MediaArtifactResult,
    MediaProviderAdapter,
    ProviderTimeoutError,
    VideoShotRequest,
    compute_file_sha256,
)
from src.providers.flow_dropzone import FlowDropzoneAdapter
from src.providers.flow_mcp_bridge import (
    FlowMcpAccountIsolationError,
    FlowMcpBridgeAdapter,
    FlowMcpBridgeSettings,
)
from src.providers.gemini_api import GeminiApiAdapter, GeminiMediaSettings


class RoutingMediaProviderAdapter(MediaProviderAdapter):
    """Roteia chamadas por episódio conforme `media_provider` selecionado em `D-00B`."""

    def __init__(
        self,
        *,
        db: OrchestratorDB,
        finops: FinOpsEngine | None = None,
        notifier: NotificationChannel | None = None,
        jobs_base_dir: str | Path = "./jobs",
        default_mode: MediaProviderMode = MediaProviderMode.FLOW_DROPZONE,
        dropzone: MediaProviderAdapter | None = None,
        gemini: MediaProviderAdapter | None = None,
        flow_mcp: MediaProviderAdapter | None = None,
    ) -> None:
        self.db = db
        self.finops = finops
        self.notifier = notifier
        self.jobs_base_dir = Path(jobs_base_dir)
        self._default_mode = default_mode
        self._dropzone: MediaProviderAdapter = dropzone or FlowDropzoneAdapter(
            jobs_base_dir=self.jobs_base_dir
        )
        self._gemini: MediaProviderAdapter = gemini or GeminiApiAdapter(
            jobs_base_dir=self.jobs_base_dir,
            finops=self.finops,
        )
        self._flow_mcp = flow_mcp

    @property
    def mode(self) -> MediaProviderMode:
        return self._default_mode

    @property
    def supports_conversational_edit(self) -> bool:
        return True

    def adapter_for_mode(self, mode: MediaProviderMode) -> MediaProviderAdapter:
        """Retorna (ou instancia sob demanda) o `MediaProviderAdapter` para `mode`."""
        if mode is MediaProviderMode.FLOW_DROPZONE:
            return self._dropzone
        if mode is MediaProviderMode.GEMINI_API:
            return self._gemini
        if self._flow_mcp is None:
            self._flow_mcp = FlowMcpBridgeAdapter(
                jobs_base_dir=self.jobs_base_dir,
                db=self.db,
                finops=self.finops,
                notifier=self.notifier,
                dropzone_fallback=self._dropzone,
                gemini_fallback=self._gemini,
            )
        return self._flow_mcp

    def _adapter_for_episode(self, episode_id: str) -> MediaProviderAdapter:
        row = self.db.get_episode(episode_id)
        if row is None:
            return self.adapter_for_mode(self._default_mode)
        return self.adapter_for_mode(MediaProviderMode(str(row["media_provider"])))

    def generate_keyframe(self, request: KeyframeRequest) -> MediaArtifactResult:
        return self._adapter_for_episode(request.episode_id).generate_keyframe(request)

    def generate_video(self, request: VideoShotRequest) -> MediaArtifactResult:
        return self._adapter_for_episode(request.episode_id).generate_video(request)

    def reconcile_job(
        self,
        *,
        episode_id: str,
        shot_id: str,
        idempotency_key: str,
        remote_job_id: str | None,
    ) -> MediaArtifactResult:
        return self._adapter_for_episode(episode_id).reconcile_job(
            episode_id=episode_id,
            shot_id=shot_id,
            idempotency_key=idempotency_key,
            remote_job_id=remote_job_id,
        )

    def conversational_edit(self, request: ConversationalEditRequest) -> MediaArtifactResult:
        return self._adapter_for_episode(request.episode_id).conversational_edit(request)


def create_media_provider(
    mode: MediaProviderMode = MediaProviderMode.FLOW_DROPZONE,
    *,
    jobs_base_dir: str | Path = "./jobs",
    db: OrchestratorDB | None = None,
    finops: FinOpsEngine | None = None,
    config_fingerprint: ConfigFingerprint | None = None,
    notifier: NotificationChannel | None = None,
) -> MediaProviderAdapter:
    """Factory tipada de `MediaProviderAdapter` conforme `D-00B` / `.env`."""
    if mode is MediaProviderMode.FLOW_DROPZONE:
        return FlowDropzoneAdapter(jobs_base_dir=jobs_base_dir)
    if mode is MediaProviderMode.GEMINI_API:
        return GeminiApiAdapter(
            jobs_base_dir=jobs_base_dir,
            finops=finops,
            config_fingerprint=config_fingerprint,
        )
    return FlowMcpBridgeAdapter(
        jobs_base_dir=jobs_base_dir,
        db=db,
        finops=finops,
        config_fingerprint=config_fingerprint,
        notifier=notifier,
    )


__all__ = [
    "ConversationalEditRequest",
    "DropzonePendingError",
    "FlowDropzoneAdapter",
    "FlowMcpAccountIsolationError",
    "FlowMcpBridgeAdapter",
    "FlowMcpBridgeSettings",
    "GeminiApiAdapter",
    "GeminiMediaSettings",
    "KeyframeRequest",
    "MediaArtifactResult",
    "MediaProviderAdapter",
    "ProviderTimeoutError",
    "RoutingMediaProviderAdapter",
    "VideoShotRequest",
    "compute_file_sha256",
    "create_media_provider",
]
