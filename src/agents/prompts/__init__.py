"""Templates versionados (`PROMPT_VERSION` + `prompt_fingerprint`) dos 4 agentes cognitivos."""

from src.agents.prompts import (
    continuity_qa,
    screenwriter,
    showrunner_critic,
    visual_director,
)

__all__ = [
    "continuity_qa",
    "screenwriter",
    "showrunner_critic",
    "visual_director",
]
