"""Interface agnóstica `MediaProviderAdapter` e contratos de geração/reconciliação de mídia."""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from src.domain.enums import JobStatus, MediaProviderMode


class ProviderTimeoutError(TimeoutError):
    """Sinaliza timeout na geração remota — deve marcar estado `UNKNOWN`, jamais retry cego."""

    def __init__(self, message: str, *, remote_job_id: str | None = None) -> None:
        super().__init__(message)
        self.remote_job_id = remote_job_id


class DropzonePendingError(RuntimeError):
    """Sinaliza que o artefato ainda aguarda depósito humano em `inbox_flow/`."""


def compute_file_sha256(path: str | Path) -> str:
    """Calcula hash SHA-256 hexadecimal em streaming de um arquivo em disco."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class KeyframeRequest:
    """Pedido determinístico de geração/ingestão de keyframe (`M3`)."""

    episode_id: str
    shot_id: str
    idempotency_key: str
    prompt: str
    reference_uris: list[str]
    seed: int | None = None


@dataclass(frozen=True, slots=True)
class VideoShotRequest:
    """Pedido determinístico de geração/ingestão de clipe de vídeo (`M4`)."""

    episode_id: str
    shot_id: str
    idempotency_key: str
    prompt: str
    duration_sec: float
    keyframe_uri: str | None
    reference_uris: list[str]
    seed: int | None = None


@dataclass(frozen=True, slots=True)
class ConversationalEditRequest:
    """Pedido de edição cirúrgica multi-turno via `previous_interaction_id` (`M5`)."""

    episode_id: str
    shot_id: str
    idempotency_key: str
    previous_interaction_id: str
    corrective_instruction: str


@dataclass(frozen=True, slots=True)
class MediaArtifactResult:
    """Artefato resultante de geração, ingestão ou reconciliação no `MediaProviderAdapter`."""

    status: JobStatus
    asset_path: str | None
    asset_sha256: str | None
    remote_job_id: str | None = None
    interaction_id: str | None = None
    cost_usd: float = 0.0
    model_id: str = "flow-manual"
    recorded_in_finops: bool = False


class MediaProviderAdapter(ABC):
    """Contrato único dos provedores de mídia (`flow_dropzone`, `gemini_api`, `flow_mcp_bridge`)."""

    @property
    @abstractmethod
    def mode(self) -> MediaProviderMode:
        """Retorna o modo ativo do provedor."""

    @property
    def supports_conversational_edit(self) -> bool:
        """Indica se o provedor suporta `CONVERSATIONAL_EDIT` multi-turno."""
        return False

    @abstractmethod
    def generate_keyframe(self, request: KeyframeRequest) -> MediaArtifactResult:
        """Gera ou ingere o keyframe estático de um plano (`M3`)."""

    @abstractmethod
    def generate_video(self, request: VideoShotRequest) -> MediaArtifactResult:
        """Gera ou ingere o clipe animado 9:16 a partir do keyframe aprovado (`M4`)."""

    @abstractmethod
    def reconcile_job(
        self,
        *,
        episode_id: str,
        shot_id: str,
        idempotency_key: str,
        remote_job_id: str | None,
    ) -> MediaArtifactResult:
        """Reconcilia no provedor remoto uma chamada que ficou em estado `UNKNOWN`."""

    @abstractmethod
    def conversational_edit(self, request: ConversationalEditRequest) -> MediaArtifactResult:
        """Executa 1 tentativa cirúrgica de edição conversacional (`gemini_api`)."""
