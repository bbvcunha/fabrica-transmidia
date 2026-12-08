"""MediaProviderAdapter: conectores de mídia (`flow_dropzone`, `gemini_api`, `flow_mcp_bridge`)."""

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

__all__ = [
    "ConversationalEditRequest",
    "DropzonePendingError",
    "FlowDropzoneAdapter",
    "KeyframeRequest",
    "MediaArtifactResult",
    "MediaProviderAdapter",
    "ProviderTimeoutError",
    "VideoShotRequest",
    "compute_file_sha256",
]
