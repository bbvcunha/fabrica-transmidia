"""Adaptadores de `M6` (`LocalAudioMasteringEngine`) e `M7` (`LocalEditorialMasteringEngine`).

Conectam os motores determinísticos locais (`src/engines/`) e os agentes cognitivos
(`AgentAudioDirector`, `AgentCompColorDirector`) diretamente às portas `AudioEnginePort` e
`EditorialMasteringPort` do `Core_DAG_Orchestrator`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

from src.agents.audio_director import (
    AudioDirectorOutput,
    SonicBibleSpec,
    build_default_sonic_bible,
)
from src.agents.comp_color_director import (
    ColorGradeSpec,
    CompColorOutput,
    build_default_color_grade,
)
from src.domain.enums import EndingStrategy
from src.domain.handover import AIDisclosure, CoverFrames, DistributionHandoverPack
from src.engines.alignment import (
    ForcedAligner,
    ForcedAlignmentArtifact,
    extract_spoken_beats,
)
from src.engines.captions import (
    CaptionStyleConfig,
    EndCardConfig,
    EndCardRenderer,
    FFmpegEndCardRenderer,
    generate_kinetic_ass,
)
from src.engines.ffmpeg_master import (
    assemble_final_master,
    generate_licensed_ambient_bed_wav,
    mix_social_audio,
    render_fallback_25d,
)
from src.engines.media_inspector import (
    inspect_audio_metrics,
    inspect_video_safe_zone,
    probe_media_duration_sec,
)
from src.engines.tts import (
    OfflineDeterministicTTSProvider,
    TTSProvider,
    TTSSynthesisRequest,
)
from src.finops.engine import FinOpsEngine
from src.orchestrator.nodes.common import AudioMixOutput, MasteringOutput
from src.orchestrator.state import PipelineEnvelope

_IMAGE_SUFFIXES: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp"})
_VIDEO_SUFFIXES: frozenset[str] = frozenset({".mp4", ".mov", ".mkv", ".webm"})


class AudioDirectorLike(Protocol):
    def plan_sonic_bible(self, env: PipelineEnvelope) -> AudioDirectorOutput: ...


class CompColorDirectorLike(Protocol):
    def plan_color_grade(self, env: PipelineEnvelope) -> CompColorOutput: ...


def _estimate_video_timeline_duration_sec(
    env: PipelineEnvelope,
    *,
    end_card_duration_sec: float = 3.5,
) -> float:
    """Estima duração total dos clipes reais em disco + cartão final animado (3–4s)."""
    clips_total = 0.0
    for shot in env.shots:
        if shot.asset_path:
            p = Path(shot.asset_path)
            if p.is_file() and p.suffix.lower() in _VIDEO_SUFFIXES:
                try:
                    clips_total += probe_media_duration_sec(p)
                    continue
                except Exception:
                    clips_total += shot.duration_sec
                    continue
        clips_total += shot.duration_sec

    if env.episode_input.ending_strategy is not EndingStrategy.SEAMLESS_LOOP:
        clips_total += end_card_duration_sec
    return max(3.0, round(clips_total, 3))


class LocalAudioMasteringEngine:
    """Implementação real da porta `AudioEnginePort` para `M6` (`T-10`/`T-11`/`T-28`–`T-30`)."""

    def __init__(
        self,
        *,
        jobs_base_dir: str | Path = "./jobs",
        tts_provider: TTSProvider | None = None,
        aligner: ForcedAligner | None = None,
        audio_director: AudioDirectorLike | None = None,
        music_bed_path: Path | None = None,
        finops: FinOpsEngine | None = None,
        end_card_duration_sec: float = 3.5,
    ) -> None:
        self.jobs_base_dir = Path(jobs_base_dir)
        self.tts_provider = tts_provider or OfflineDeterministicTTSProvider()
        self.aligner = aligner or ForcedAligner(prefer_whisperx=True)
        self.audio_director = audio_director
        self.music_bed_path = music_bed_path
        self.finops = finops
        self.end_card_duration_sec = end_card_duration_sec
        self.last_sonic_bible: SonicBibleSpec | None = None
        self.last_alignment: ForcedAlignmentArtifact | None = None

    def produce_and_mix(self, env: PipelineEnvelope) -> AudioMixOutput:
        """Executa `D-20` -> TTS PT-BR -> Alinhamento `D-23` -> Mix `-14 LUFS` -> `G-03-R4`."""
        ep = env.episode_input
        audio_dir = self.jobs_base_dir / ep.episode_id / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)

        total_cost = 0.0
        if self.audio_director is not None:
            director_out = self.audio_director.plan_sonic_bible(env)
            sonic_bible = director_out.sonic_bible
            total_cost += director_out.cost_usd
        else:
            sonic_bible = build_default_sonic_bible(env, voice_id=self.tts_provider.voice_id)

        self.last_sonic_bible = sonic_bible
        (audio_dir / "sonic_bible_d20.json").write_text(
            sonic_bible.model_dump_json(indent=2),
            encoding="utf-8",
        )

        spoken_beats = extract_spoken_beats(env.retention_blueprint, env.fountain_script)
        full_script = " ".join(line for _, line in spoken_beats)

        voice_wav = audio_dir / "voice_ptbr.wav"
        tts_res = self.tts_provider.synthesize(
            TTSSynthesisRequest(
                episode_id=ep.episode_id,
                text=full_script,
                output_path=voice_wav,
                voice_id=sonic_bible.voice_id,
                style_instruction=sonic_bible.voice_direction_style,
                config_fingerprint=env.config_fingerprint,
            ),
            finops=self.finops,
            media_provider_mode=ep.media_provider,
        )
        if not tts_res.recorded_in_finops:
            total_cost += tts_res.cost_usd

        alignment_path = audio_dir / "alignment_d23.json"
        alignment = self.aligner.align(
            voice_wav,
            episode_id=ep.episode_id,
            beats=spoken_beats,
            output_json_path=alignment_path,
        )
        self.last_alignment = alignment

        target_dur = _estimate_video_timeline_duration_sec(
            env,
            end_card_duration_sec=self.end_card_duration_sec,
        )
        if self.music_bed_path is not None and self.music_bed_path.is_file():
            bed_path = self.music_bed_path
        else:
            bed_path = audio_dir / "music_bed_licensed.wav"
            generate_licensed_ambient_bed_wav(
                bed_path,
                duration_sec=max(target_dur + 1.0, tts_res.duration_sec + 1.0),
            )

        recipe = sonic_bible.mixing_recipe
        mixed_wav = audio_dir / "mix_master.wav"
        mix_social_audio(
            voice_wav,
            mixed_wav,
            music_bed_path=bed_path,
            ending_strategy=ep.ending_strategy,
            music_gain_db=recipe.music_gain_db,
            ducking_threshold=recipe.ducking_threshold,
            ducking_ratio=recipe.ducking_ratio,
            ducking_attack_ms=recipe.ducking_attack_ms,
            ducking_release_ms=recipe.ducking_release_ms,
            vocal_highpass_hz=recipe.vocal_highpass_hz,
            target_lufs=recipe.target_lufs,
            true_peak_dbtp=recipe.true_peak_dbtp,
            target_duration_sec=target_dur,
        )

        audio_metrics = inspect_audio_metrics(
            mixed_wav,
            ending_strategy=ep.ending_strategy,
        )

        return AudioMixOutput(
            voice_track_uri=str(voice_wav),
            mixed_audio_uri=str(mixed_wav),
            audio_metrics=audio_metrics,
            cost_usd=round(total_cost, 6),
        )


class LocalEditorialMasteringEngine:
    """Implementação real da porta `EditorialMasteringPort` para `M7` (`T-26`/`T-27`/`T-31`)."""

    def __init__(
        self,
        *,
        jobs_base_dir: str | Path = "./jobs",
        comp_color_director: CompColorDirectorLike | None = None,
        caption_style: CaptionStyleConfig | None = None,
        end_card_renderer: EndCardRenderer | None = None,
        end_card_duration_sec: float = 3.5,
        fps: int = 30,
        show_lut_path: Path | None = None,
        aligner: ForcedAligner | None = None,
    ) -> None:
        self.jobs_base_dir = Path(jobs_base_dir)
        self.comp_color_director = comp_color_director
        self.caption_style = caption_style or CaptionStyleConfig()
        self.end_card_renderer: EndCardRenderer = end_card_renderer or FFmpegEndCardRenderer()
        self.end_card_duration_sec = end_card_duration_sec
        self.fps = fps
        self.show_lut_path = show_lut_path
        self.aligner = aligner or ForcedAligner(prefer_whisperx=True)
        self.last_color_grade: ColorGradeSpec | None = None

    def _resolve_alignment(self, env: PipelineEnvelope) -> ForcedAlignmentArtifact:
        ep = env.episode_input
        saved_path = self.jobs_base_dir / ep.episode_id / "audio" / "alignment_d23.json"
        if saved_path.is_file():
            return ForcedAlignmentArtifact.model_validate_json(
                saved_path.read_text(encoding="utf-8")
            )
        if not env.voice_track_uri:
            raise FileNotFoundError(
                f"Arquivo D-23 ({saved_path}) e voice_track_uri ausentes para {ep.episode_id}."
            )
        spoken_beats = extract_spoken_beats(env.retention_blueprint, env.fountain_script)
        return self.aligner.align(
            Path(env.voice_track_uri),
            episode_id=ep.episode_id,
            beats=spoken_beats,
            output_json_path=saved_path,
        )

    def _resolve_shot_clips(self, env: PipelineEnvelope, master_dir: Path) -> list[Path]:
        """Resolve clipes de vídeo reais em disco (gerando 2.5D se o shot for keyframe)."""
        clips: list[Path] = []
        for shot in env.shots:
            asset = Path(shot.asset_path) if shot.asset_path else None
            if asset is not None and asset.is_file() and asset.suffix.lower() in _VIDEO_SUFFIXES:
                clips.append(asset)
                continue

            if shot.fallback_25d_used:
                kf = Path(shot.keyframe_uri) if shot.keyframe_uri else asset
                if kf is not None and kf.is_file() and kf.suffix.lower() in _IMAGE_SUFFIXES:
                    rendered_25d = master_dir / f"fallback_25d_{shot.shot_id}.mp4"
                    render_fallback_25d(
                        kf,
                        duration_sec=max(2.0, shot.duration_sec),
                        output_path=rendered_25d,
                        fps=self.fps,
                    )
                    clips.append(rendered_25d)
                    continue

        if not clips:
            ep_id = env.episode_input.episode_id
            raise FileNotFoundError(
                f"Nenhum clipe de vídeo real encontrado para masterização de {ep_id}."
            )
        return clips

    def _find_cover_candidate(self, env: PipelineEnvelope) -> Path | None:
        if env.canon_ledger is not None and env.canon_ledger.hero_dishes:
            hero_path = Path(env.canon_ledger.hero_dishes[0].anchor_image_uri)
            if hero_path.is_file() and hero_path.suffix.lower() in _IMAGE_SUFFIXES:
                return hero_path
        for shot in env.shots:
            if shot.keyframe_uri:
                kf = Path(shot.keyframe_uri)
                if kf.is_file() and kf.suffix.lower() in _IMAGE_SUFFIXES:
                    return kf
        return None

    def master_episode(self, env: PipelineEnvelope) -> MasteringOutput:
        """Executa `D-60` -> `D-43B` -> Cartão Final -> MP4 `1080x1920` -> `G-03-R3` + `D-48B`."""
        ep = env.episode_input
        master_dir = self.jobs_base_dir / ep.episode_id / "master"
        master_dir.mkdir(parents=True, exist_ok=True)

        color_cost = 0.0
        if self.comp_color_director is not None:
            color_out = self.comp_color_director.plan_color_grade(env)
            color_spec = color_out.color_grade
            color_cost = color_out.cost_usd
        else:
            color_spec = build_default_color_grade(
                env,
                show_lut_uri=str(self.show_lut_path) if self.show_lut_path else None,
            )
        self.last_color_grade = color_spec
        (master_dir / "color_grade_d60.json").write_text(
            color_spec.model_dump_json(indent=2),
            encoding="utf-8",
        )

        alignment = self._resolve_alignment(env)
        ass_path = master_dir / "captions_d43b.ass"
        captions_artifact = generate_kinetic_ass(
            alignment,
            ass_path,
            episode_id=ep.episode_id,
            style=self.caption_style,
        )
        (master_dir / "captions_d43b.json").write_text(
            captions_artifact.model_dump_json(indent=2),
            encoding="utf-8",
        )

        clip_paths = self._resolve_shot_clips(env, master_dir)

        end_card_path: Path | None = None
        if ep.ending_strategy is not EndingStrategy.SEAMLESS_LOOP:
            title_hook = (
                env.retention_blueprint.macro_cliffhanger_opened[:85]
                if env.retention_blueprint is not None
                and env.retention_blueprint.macro_cliffhanger_opened
                else f"Continua no próximo episódio ({ep.episode_id})"
            )
            ec_cfg = EndCardConfig(
                episode_id=ep.episode_id,
                title_text=title_hook,
                cta_text="SALVE & SIGA A SÉRIE",
                duration_sec=self.end_card_duration_sec,
                fps=self.fps,
            )
            end_card_path = self.end_card_renderer.render(
                ec_cfg,
                master_dir / "end_card_animated.mp4",
                cover_image_path=self._find_cover_candidate(env),
            )

        if not env.mixed_audio_uri:
            raise FileNotFoundError(
                f"mixed_audio_uri ausente no estado de {ep.episode_id} ao iniciar M7."
            )
        mixed_audio = Path(env.mixed_audio_uri)

        lut_path: Path | None = self.show_lut_path
        if lut_path is None and color_spec.lut_cube_uri:
            candidate_lut = Path(color_spec.lut_cube_uri)
            if candidate_lut.is_file():
                lut_path = candidate_lut

        master_mp4 = master_dir / f"{ep.episode_id}_master_1080x1920.mp4"
        assembly = assemble_final_master(
            clip_paths,
            mixed_audio,
            master_mp4,
            episode_id=ep.episode_id,
            ass_captions_path=ass_path,
            end_card_path=end_card_path,
            fps=self.fps,
            lut_cube_path=lut_path,
            sharpen_strength=color_spec.sharpen_strength,
            contrast=color_spec.contrast,
            brightness=color_spec.brightness,
            saturation=color_spec.saturation,
        )

        safe_zone_metrics = inspect_video_safe_zone(
            master_mp4,
            caption_blocks=captions_artifact.to_caption_block_specs(),
            detect_faces=True,
        )

        bp = env.retention_blueprint
        title_hook_d48b = (
            bp.core_misconception_or_conflict[:115]
            if bp is not None and bp.core_misconception_or_conflict
            else f"Episódio {ep.episode_id} — Segredo na cozinha"
        )
        caption_parts: list[str] = []
        if bp is not None:
            if bp.micro_promise_closed_in_payoff:
                caption_parts.append(bp.micro_promise_closed_in_payoff)
            if bp.macro_cliffhanger_opened:
                caption_parts.append(bp.macro_cliffhanger_opened)
        caption_copy = (
            " ".join(caption_parts).strip()
            or "Fechamento duplo entregue! Salve para acompanhar o próximo episódio."
        )

        handover_pack = DistributionHandoverPack(
            episode_id=ep.episode_id,
            master_video_uri=assembly.master_video_path,
            master_sha256=assembly.master_sha256,
            title_hook=title_hook_d48b,
            cover_frames=CoverFrames(
                frame_9x16_uri=assembly.cover_9x16_path,
                crop_4x5_uri=assembly.cover_4x5_path,
                text_safe_verified=True,
            ),
            caption_copy=caption_copy,
            hashtags=["#culinaria", "#reels916", "#fabricaTransmidia"],
            episode_chain_ref=f"D-09#episode_chain/{ep.episode_id}",
            ai_disclosure=AIDisclosure(is_ai_generated=True),
            audio_license_ref=ep.audio_commercial_license_ref,
            config_fingerprint=env.config_fingerprint,
        )
        (master_dir / "D-48B.json").write_text(
            json.dumps(handover_pack.model_dump(mode="json"), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        return MasteringOutput(
            master_video_uri=assembly.master_video_path,
            master_video_sha256=assembly.master_sha256,
            safe_zone_metrics=safe_zone_metrics,
            handover_pack=handover_pack,
            cost_usd=round(color_cost, 6),
        )
