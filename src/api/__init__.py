"""Interface FastAPI local (`127.0.0.1`) para revisão HITL (`M-05`) e Webhooks Telegram/WhatsApp."""

from src.api.app import (
    ALLOWED_LOOPBACK_HOSTS,
    APISettings,
    CreateEpisodeRequest,
    GateDecisionRequest,
    TimecodeNoteInput,
    build_default_dependencies,
    create_app,
    run_server,
    validate_bind_host,
)
from src.api.templates import render_episode_hitl_html

__all__ = [
    "ALLOWED_LOOPBACK_HOSTS",
    "APISettings",
    "CreateEpisodeRequest",
    "GateDecisionRequest",
    "TimecodeNoteInput",
    "build_default_dependencies",
    "create_app",
    "render_episode_hitl_html",
    "run_server",
    "validate_bind_host",
]
