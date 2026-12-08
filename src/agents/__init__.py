"""Camada 2: Agentes Cognitivos especializados, runtime estruturado e factory tipada de LLMs."""

from __future__ import annotations

from src.agents.audio_director import (
    AgentAudioDirector,
    AudioDirectorOutput,
    MixingRecipe,
    SFXSpotCue,
    SonicBibleSpec,
    build_default_sonic_bible,
)
from src.agents.comp_color_director import (
    AgentCompColorDirector,
    ColorGradeSpec,
    CompColorOutput,
    build_default_color_grade,
)
from src.agents.continuity_qa import (
    QA_PASS_THRESHOLD,
    QA_TIEBREAKER_CONFIDENCE_THRESHOLD,
    AgentContinuityQAGuardian,
    AttributeRubricScores,
    ContinuityQALLMResponse,
    QADetailedResult,
    decide_recovery_action,
)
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
from src.agents.runtime import (
    DEFAULT_LLM_PRICING_USD_PER_1M,
    AgentValidationError,
    StructuredAgentRuntime,
    StructuredRunResult,
    TokenPricing,
    build_multimodal_image_blocks,
    estimate_llm_cost_usd,
    extract_token_usage,
    resolve_token_pricing,
)
from src.agents.screenwriter import (
    AgentCanonScreenwriter,
    RetentionLessonEntry,
    RetentionLessonsLedger,
    ScreenwriterLLMResponse,
)
from src.agents.showrunner_critic import (
    AgentShowrunnerCritic,
    CriticDetailedResult,
    CriticRevisionItemSpec,
    ShowrunnerCriticLLMResponse,
)
from src.agents.visual_director import (
    MAX_REFERENCES_PER_SHOT,
    AgentVisualDirector,
    VisualDirectorLLMResponse,
    VisualShotPlan,
    sanitize_culinary_prompt,
)

__all__ = [
    "AgentAudioDirector",
    "AgentCanonScreenwriter",
    "AgentCompColorDirector",
    "AgentContinuityQAGuardian",
    "AgentRole",
    "AgentShowrunnerCritic",
    "AgentValidationError",
    "AgentVisualDirector",
    "AttributeRubricScores",
    "AudioDirectorOutput",
    "ColorGradeSpec",
    "CompColorOutput",
    "ContinuityQALLMResponse",
    "CriticDetailedResult",
    "CriticRevisionItemSpec",
    "DEFAULT_LLM_PRICING_USD_PER_1M",
    "GoogleBackend",
    "LLMProvider",
    "LLMSettings",
    "MAX_REFERENCES_PER_SHOT",
    "MixingRecipe",
    "ModelTier",
    "QADetailedResult",
    "QA_PASS_THRESHOLD",
    "QA_TIEBREAKER_CONFIDENCE_THRESHOLD",
    "RetentionLessonEntry",
    "RetentionLessonsLedger",
    "RoleModelSpec",
    "SFXSpotCue",
    "ScreenwriterLLMResponse",
    "ShowrunnerCriticLLMResponse",
    "SonicBibleSpec",
    "StructuredAgentRuntime",
    "StructuredRunResult",
    "TokenPricing",
    "VisualDirectorLLMResponse",
    "VisualShotPlan",
    "build_default_color_grade",
    "build_default_sonic_bible",
    "build_multimodal_image_blocks",
    "create_chat_model",
    "create_genai_client",
    "decide_recovery_action",
    "estimate_llm_cost_usd",
    "extract_token_usage",
    "resolve_role_spec",
    "resolve_token_pricing",
    "sanitize_culinary_prompt",
]
