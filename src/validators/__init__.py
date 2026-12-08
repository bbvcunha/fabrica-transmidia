"""Validadores determinísticos zero-LLM G-03 (D-53B, Pacing G-01-R2, 9:16, Áudio, Prompt)."""

from src.validators.g03_checks import (
    MANDATORY_VIDEO_PROMPT_SUFFIX,
    MAX_VISUAL_STATE_WINDOW_SEC,
    BoundingBox,
    CaptionBlockSpec,
    PacingGateInput,
    PacingShotInput,
    SocialAudioInput,
    VideoSafeZoneInput,
    compute_wcag_contrast_ratio,
    validate_canon_referential_integrity,
    validate_pacing_g01_r2,
    validate_safe_zone_9x16,
    validate_social_audio,
    validate_visual_prompt,
)

__all__ = [
    "BoundingBox",
    "CaptionBlockSpec",
    "MANDATORY_VIDEO_PROMPT_SUFFIX",
    "MAX_VISUAL_STATE_WINDOW_SEC",
    "PacingGateInput",
    "PacingShotInput",
    "SocialAudioInput",
    "VideoSafeZoneInput",
    "compute_wcag_contrast_ratio",
    "validate_canon_referential_integrity",
    "validate_pacing_g01_r2",
    "validate_safe_zone_9x16",
    "validate_social_audio",
    "validate_visual_prompt",
]
