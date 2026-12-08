"""Schema `D-48B` (`DistributionHandoverPack`) com trava obrigatória `is_ai_generated: true`."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.domain.governance import ConfigFingerprint

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_HASHTAG_RE = re.compile(r"^#[A-Za-z0-9À-ÖØ-öø-ÿ_]+$")


class AIDisclosure(BaseModel):
    """Declaração nativa obrigatória de mídia sintética (Doc 08 Seção 6.1 & AGENTS.md)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    is_ai_generated: Literal[True] = True
    reason: str = Field(
        default="realistic_ai_voiceover_and_synthetic_3d_visuals",
        min_length=5,
    )
    policy: Literal["ALWAYS_DECLARE_NATIVELY"] = "ALWAYS_DECLARE_NATIVELY"


class CoverFrames(BaseModel):
    """Capas obrigatórias de publicação (`9:16` e recorte `4:5` de grade de perfil)."""

    model_config = ConfigDict(extra="forbid")

    frame_9x16_uri: str = Field(min_length=3)
    crop_4x5_uri: str = Field(min_length=3)
    text_safe_verified: bool = True


class DistributionHandoverPack(BaseModel):
    """`D-48B` — Pacote de Handover Operacional emitido em `T-31` junto ao MP4 master (`D-48`)."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["D-48B"] = "D-48B"
    episode_id: str = Field(min_length=2)
    master_video_uri: str = Field(min_length=3)
    master_sha256: str
    title_hook: str = Field(min_length=3, max_length=120)
    cover_frames: CoverFrames
    caption_copy: str = Field(min_length=5)
    hashtags: list[str] = Field(min_length=1)
    episode_chain_ref: str = Field(min_length=2)
    ai_disclosure: AIDisclosure = Field(default_factory=AIDisclosure)
    audio_license_ref: str = Field(min_length=3)
    config_fingerprint: ConfigFingerprint | None = None

    @field_validator("master_sha256")
    @classmethod
    def _validate_sha256(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not _SHA256_RE.match(normalized):
            raise ValueError("master_sha256 deve ser um hash SHA-256 hexadecimal de 64 caracteres.")
        return normalized

    @field_validator("hashtags")
    @classmethod
    def _validate_hashtags(cls, tags: list[str]) -> list[str]:
        cleaned_tags: list[str] = []
        for tag in tags:
            stripped = tag.strip()
            if not _HASHTAG_RE.match(stripped):
                raise ValueError(
                    f"Hashtag inválida: {tag!r}. Deve iniciar com '#' e não conter espaços."
                )
            cleaned_tags.append(stripped)
        return cleaned_tags
