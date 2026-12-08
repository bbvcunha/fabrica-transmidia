"""Validadores determinísticos zero-LLM G-03 (D-53B, Safe Zones 9:16, Loudness/Tail, Prompt)."""

from src.validators.g03_checks import (
    MANDATORY_VIDEO_PROMPT_SUFFIX,
    BoundingBox,
    CaptionBlockSpec,
    SocialAudioInput,
    VideoSafeZoneInput,
    compute_wcag_contrast_ratio,
    validate_canon_referential_integrity,
    validate_safe_zone_9x16,
    validate_social_audio,
    validate_visual_prompt,
)

__all__ = [
    "BoundingBox",
    "CaptionBlockSpec",
    "MANDATORY_VIDEO_PROMPT_SUFFIX",
    "SocialAudioInput",
    "VideoSafeZoneInput",
    "compute_wcag_contrast_ratio",
    "validate_canon_referential_integrity",
    "validate_safe_zone_9x16",
    "validate_social_audio",
    "validate_visual_prompt",
]
