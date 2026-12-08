"""Templates versionados (`PROMPT_VERSION` + `prompt_fingerprint`) dos agentes cognitivos."""

from src.agents.prompts import (
    audio_director,
    comp_color_director,
    continuity_qa,
    screenwriter,
    showrunner_critic,
    visual_director,
)

__all__ = [
    "audio_director",
    "comp_color_director",
    "continuity_qa",
    "screenwriter",
    "showrunner_critic",
    "visual_director",
]
