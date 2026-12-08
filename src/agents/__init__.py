"""Camada 2: 7 Agentes Cognitivos especializados e factory tipada de LLMs por papel."""

from src.agents.llm_factory import (
    AgentRole,
    GoogleBackend,
    LLMProvider,
    LLMSettings,
    ModelTier,
    RoleModelSpec,
    create_chat_model,
    create_genai_client,
    resolve_role_spec,
)

__all__ = [
    "AgentRole",
    "GoogleBackend",
    "LLMProvider",
    "LLMSettings",
    "ModelTier",
    "RoleModelSpec",
    "create_chat_model",
    "create_genai_client",
    "resolve_role_spec",
]
