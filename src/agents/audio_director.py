"""`Agent_Audio_Director` (`#37..#43` — `M6` / `D-20`): Sonic Bible, trilha G-05 e mix recipe."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.agents.llm_factory import AgentRole, LLMSettings
from src.agents.prompts import audio_director as audio_prompts
from src.agents.runtime import StructuredAgentRuntime, StructuredRunResult, TokenPricing
from src.domain.enums import CoQCategory, EndingStrategy
from src.finops.engine import FinOpsEngine
from src.orchestrator.state import PipelineEnvelope

_FORBIDDEN_LICENSE_TERMS: tuple[str, ...] = (
    "free",
    "gratis",
    "gratuito",
    "unlicensed",
    "sem licenca",
    "sem licença",
    "pirata",
)


class SFXSpotCue(BaseModel):
    """Marcação de efeito sonoro (Foley/SFX `#42`) sincronizada a um beat de `D-53B`."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=2)
    time_sec: float = Field(ge=0.0)
    sfx_type: str = Field(min_length=3)
    gain_db: float = Field(default=-12.0, ge=-30.0, le=0.0)
    license_ref: str = Field(default="G-05#SFX-COMMERCIAL", min_length=3)


class MixingRecipe(BaseModel):
    """Receita paramétrica determinística consumida por `mix_social_audio` (`FFmpeg`)."""

    model_config = ConfigDict(extra="forbid")

    music_gain_db: float = Field(default=-16.0, ge=-28.0, le=-8.0)
    ducking_threshold: float = Field(default=0.03, ge=0.005, le=0.25)
    ducking_ratio: float = Field(default=6.0, ge=2.0, le=12.0)
    ducking_attack_ms: float = Field(default=25.0, ge=5.0, le=80.0)
    ducking_release_ms: float = Field(default=250.0, ge=80.0, le=600.0)
    vocal_highpass_hz: int = Field(default=80, ge=60, le=140)
    target_lufs: float = Field(default=-14.0, ge=-14.8, le=-13.2)
    true_peak_dbtp: float = Field(default=-1.0, ge=-2.5, le=-1.0)
    ending_strategy: EndingStrategy = Field(default=EndingStrategy.SERIAL_CLIFFHANGER)


class SonicBibleSpec(BaseModel):
    """Artefato `D-20` (*Sonic Bible / Spotting*) com validação comercial `G-05`."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["D-20"] = "D-20"
    episode_id: str = Field(min_length=2)
    voice_id: str = Field(default="Kore", min_length=2)
    voice_direction_style: str = Field(
        default="narração culinária PT-BR calorosa, ritmo vivo e dicção clara",
        min_length=5,
    )
    music_track_id: str = Field(default="warm_kitchen_acoustic_01", min_length=3)
    music_mood: str = Field(default="aconchegante, rítmico e curioso", min_length=3)
    music_license_ref: str = Field(min_length=3)
    sfx_cues: list[SFXSpotCue] = Field(default_factory=list)
    mixing_recipe: MixingRecipe = Field(default_factory=MixingRecipe)

    @field_validator("music_license_ref")
    @classmethod
    def _validate_commercial_license_ref(cls, value: str) -> str:
        cleaned = value.strip()
        lowered = cleaned.lower()
        if not cleaned:
            raise ValueError("music_license_ref é obrigatório (G-05).")
        for forbidden in _FORBIDDEN_LICENSE_TERMS:
            if forbidden in lowered:
                raise ValueError(
                    f"Licença musical inválida para uso comercial ({value!r}): "
                    "faixas gratuitas ou sem licença comercial são proibidas (G-05)."
                )
        return cleaned


@dataclass(frozen=True, slots=True)
class AudioDirectorOutput:
    """Saída estruturada do `AgentAudioDirector` (`D-20` + custo FinOps)."""

    sonic_bible: SonicBibleSpec
    cost_usd: float = 0.0


def build_default_sonic_bible(
    env: PipelineEnvelope,
    *,
    voice_id: str = "Kore",
) -> SonicBibleSpec:
    """Gera `D-20` determinístico válido a partir de `D-53B` e `G-05` (dry-run / fallback)."""
    ep = env.episode_input
    cues: list[SFXSpotCue] = []
    if env.retention_blueprint is not None:
        for beat in env.retention_blueprint.beats[:4]:
            cues.append(
                SFXSpotCue(
                    beat_id=beat.beat_id,
                    time_sec=beat.start_sec,
                    sfx_type=f"culinary_foley_{beat.component.value.lower()}",
                    gain_db=-14.0,
                    license_ref=ep.audio_commercial_license_ref,
                )
            )
    return SonicBibleSpec(
        episode_id=ep.episode_id,
        voice_id=voice_id,
        voice_direction_style="narração PT-BR expressiva, tom acolhedor e ritmo ágil de Reels",
        music_track_id="culinary_bistro_groove_01",
        music_mood="caloroso, leve e envolvente",
        music_license_ref=ep.audio_commercial_license_ref,
        sfx_cues=cues,
        mixing_recipe=MixingRecipe(ending_strategy=ep.ending_strategy),
    )


class AgentAudioDirector:
    """Implementação real do `Agent_Audio_Director` (`#37..#43`) com saída Pydantic `D-20`."""

    prompt_version: str = audio_prompts.PROMPT_VERSION

    def __init__(
        self,
        *,
        settings: LLMSettings | None = None,
        model: Any | None = None,
        pricing_table: dict[str, TokenPricing] | None = None,
        finops: FinOpsEngine | None = None,
        max_repair_retries: int = 2,
    ) -> None:
        self.runtime = StructuredAgentRuntime(
            AgentRole.AUDIO_DIRECTOR,
            settings=settings,
            model=model,
            pricing_table=pricing_table,
            max_repair_retries=max_repair_retries,
        )
        self.finops = finops
        self.last_run: StructuredRunResult[SonicBibleSpec] | None = None

    @classmethod
    def prompt_fingerprint(cls) -> str:
        """Hash SHA-256 curto do prompt versionado para `ConfigFingerprint`."""
        return audio_prompts.prompt_fingerprint()

    def plan_sonic_bible(self, env: PipelineEnvelope) -> AudioDirectorOutput:
        """Gera `D-20` (*Sonic Bible/Spotting*) e receita paramétrica de mixagem/ducking."""
        ep = env.episode_input
        blueprint_json = (
            env.retention_blueprint.model_dump_json(indent=2)
            if env.retention_blueprint is not None
            else "{}"
        )
        user_prompt = audio_prompts.USER_TEMPLATE.format(
            episode_id=ep.episode_id,
            ending_strategy=ep.ending_strategy.value,
            duration_target_sec=ep.duration_target_sec,
            audio_license_ref=ep.audio_commercial_license_ref,
            blueprint_json=blueprint_json,
            fountain_script=env.fountain_script or "",
        )

        def _validate_sonic_bible(spec: SonicBibleSpec) -> list[str]:
            errors: list[str] = []
            if spec.episode_id != ep.episode_id:
                errors.append(
                    f"episode_id divergente: esperado {ep.episode_id!r}, "
                    f"recebido {spec.episode_id!r}."
                )
            if spec.mixing_recipe.ending_strategy is not ep.ending_strategy:
                errors.append(
                    f"ending_strategy deve ser {ep.ending_strategy.value}, "
                    f"recebido {spec.mixing_recipe.ending_strategy.value}."
                )
            return errors

        run = self.runtime.invoke_structured(
            SonicBibleSpec,
            system_prompt=audio_prompts.SYSTEM_PROMPT,
            user_prompt=user_prompt,
            validator=_validate_sonic_bible,
            finops=self.finops,
            episode_id=ep.episode_id,
            media_provider_mode=ep.media_provider,
            base_coq_category=CoQCategory.FIRST_PASS,
            config_fingerprint=env.config_fingerprint,
            earned_progress_ratio=0.75,
        )
        self.last_run = run
        unrecorded_cost = 0.0 if run.recorded_in_finops else run.total_cost_usd
        return AudioDirectorOutput(sonic_bible=run.parsed, cost_usd=unrecorded_cost)
