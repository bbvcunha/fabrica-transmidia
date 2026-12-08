"""Testes 100% offline da Sprint 5: motores locais (`src/engines/`), agentes Audio/Color e E2E."""

from __future__ import annotations

import base64
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from langchain_core.messages import AIMessage
from PIL import Image
from pydantic import SecretStr

from scripts.run_pilot_episode import main as pilot_main
from scripts.run_pilot_episode import resume_pilot_episode, run_pilot_episode
from src.agents.audio_director import (
    AgentAudioDirector,
    MixingRecipe,
    SFXSpotCue,
    SonicBibleSpec,
)
from src.agents.comp_color_director import AgentCompColorDirector, ColorGradeSpec
from src.domain.enums import (
    AutonomyStage,
    CoQCategory,
    EndingStrategy,
    JobStatus,
    MediaProviderMode,
    ShotRecoveryAction,
)
from src.domain.governance import AutonomyPolicy, ConfigFingerprint
from src.domain.handover import DistributionHandoverPack
from src.engines.alignment import ForcedAligner, WordTimestamp
from src.engines.captions import (
    CaptionStyleConfig,
    EndCardConfig,
    FFmpegEndCardRenderer,
    RemotionEndCardExporter,
    generate_kinetic_ass,
    group_words_into_blocks,
)
from src.engines.ffmpeg_master import (
    assemble_final_master,
    compute_file_sha256,
    generate_licensed_ambient_bed_wav,
    mix_social_audio,
    normalize_and_upscale_clip,
    render_fallback_25d,
    trim_tail,
)
from src.engines.media_inspector import (
    detect_black_and_freeze,
    inspect_audio_metrics,
    inspect_video_safe_zone,
    inspect_video_stream,
    probe_media_duration_sec,
)
from src.engines.perceptual_filter import (
    LocalPerceptualFilter,
    cosine_similarity,
    extract_clip_frames,
)
from src.engines.pipeline_engines import (
    LocalAudioMasteringEngine,
    LocalEditorialMasteringEngine,
)
from src.engines.tts import (
    ElevenLabsTTSProvider,
    GeminiTTSProvider,
    OfflineDeterministicTTSProvider,
    TTSProviderMode,
    TTSSettings,
    TTSSynthesisRequest,
    build_synthetic_speech_wav_bytes,
    create_tts_provider,
)
from src.finops.engine import FinOpsEngine
from src.notifications.hitl import InMemoryNotifier
from src.orchestrator.db import OrchestratorDB
from src.orchestrator.graph import CoreDAGOrchestrator
from src.orchestrator.nodes.common import (
    OrchestratorDependencies,
    PublishResult,
    QAEvaluation,
    ScreenwriterOutput,
    ShadowCriticVerdict,
    StoryboardOutput,
)
from src.orchestrator.state import EpisodeInput, PipelineEnvelope, ShotState, build_idempotency_key
from src.providers.flow_dropzone import FlowDropzoneAdapter
from src.validators.g03_checks import (
    TARGET_HEIGHT_PX,
    TARGET_WIDTH_PX,
    validate_safe_zone_9x16,
    validate_social_audio,
)
from tests.test_domain import _build_valid_blueprint, _build_valid_canon

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
requires_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg/ffprobe indisponível no host")


# ---------------------------------------------------------------------------
# Helpers sintéticos (100% offline em tmp_path)
# ---------------------------------------------------------------------------


def _make_synthetic_clip(
    output_path: Path,
    *,
    width: int = 720,
    height: int = 1280,
    duration_sec: float = 3.0,
    fps: int = 30,
    color_hex: str = "0xC68048",
    freq_hz: int = 320,
) -> Path:
    """Cria clipe sintético determinístico via FFmpeg com movimento visual e áudio."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Fundo colorido com barra animada em movimento (evita falso freezedetect)
    vf = (
        f"drawbox=x='mod(t*180,{width - 120})':y={height // 3}:w=120:h=120:"
        "color=0xFFE6A0@0.9:t=fill,format=yuv420p"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color_hex}:s={width}x{height}:d={duration_sec:.2f}:r={fps}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency={freq_hz}:sample_rate=48000:duration={duration_sec:.2f}",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"Erro ao criar clipe sintético: {proc.stderr[-400:]}"
    return output_path


def _make_solid_png(output_path: Path, *, rgb: tuple[int, int, int] = (198, 128, 72)) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (540, 960), color=rgb)
    img.save(output_path, format="PNG")
    return output_path


def _write_identity_cube_lut(path: Path) -> Path:
    """Gera arquivo `.cube` 3D LUT 2x2x2 válido (Rec.709 identity com leve aquecimento)."""
    lines = [
        'TITLE "ShowLUT_Warm_Test"',
        "LUT_3D_SIZE 2",
        "0.000000 0.000000 0.000000",
        "1.000000 0.020000 0.000000",
        "0.000000 1.000000 0.000000",
        "1.000000 1.000000 0.000000",
        "0.000000 0.000000 0.960000",
        "1.000000 0.020000 0.960000",
        "0.000000 1.000000 0.960000",
        "1.000000 1.000000 0.980000",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


class _FakeStructuredLLM:
    """Fake chat model determinístico para testar agentes cognitivos offline."""

    def __init__(self, responses: list[Any]) -> None:
        self._responses = list(responses)
        self.calls: list[Any] = []

    def with_structured_output(self, schema: Any, *, include_raw: bool = True) -> Any:
        del schema, include_raw
        parent = self

        class _Runnable:
            def invoke(self, messages: Any) -> dict[str, Any]:
                parent.calls.append(messages)
                parsed = parent._responses.pop(0)
                raw = AIMessage(
                    content="ok",
                    usage_metadata={
                        "input_tokens": 500,
                        "output_tokens": 250,
                        "total_tokens": 750,
                    },
                )
                return {"raw": raw, "parsed": parsed, "parsing_error": None}

        return _Runnable()


def _make_test_envelope(episode_id: str = "EP_S5") -> PipelineEnvelope:
    canon = _build_valid_canon()
    bp = _build_valid_blueprint()
    return PipelineEnvelope(
        episode_input=EpisodeInput(
            program_id=canon.program_id,
            episode_id=episode_id,
            source_text_path="inputs/cap01.md",
            media_provider=MediaProviderMode.FLOW_DROPZONE,
            ending_strategy=EndingStrategy.SERIAL_CLIFFHANGER,
            duration_target_sec=32,
        ),
        config_fingerprint=ConfigFingerprint(
            git_commit="sprint5test",
            prompt_template_version="2.0.0",
            llm_model_id="gemini-2.5-flash",
            media_provider_mode=MediaProviderMode.FLOW_DROPZONE,
            media_model_id="google-flow-manual",
            seed=42,
            ffmpeg_version="6.1.1",
        ),
        canon_ledger=canon,
        retention_blueprint=bp,
        fountain_script="INT. COZINHA - DIA\nOlha o ponto do molho na panela.",
    )


def _register_test_episode(db: OrchestratorDB, episode_id: str) -> None:
    db.register_or_activate_episode(
        episode_id=episode_id,
        program_id="prog_test_s5",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.FLOW_DROPZONE,
    )


# ---------------------------------------------------------------------------
# 1. Provedores TTS PT-BR (GeminiTTSProvider + ElevenLabsTTSProvider + Factory)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_gemini_tts_provider_mock_client_and_finops_coq(tmp_path: Path) -> None:
    db = OrchestratorDB(tmp_path / "tts_gemini.db")
    _register_test_episode(db, "EP_TTS_01")
    finops = FinOpsEngine(db)
    wav_bytes = build_synthetic_speech_wav_bytes("Olha o ponto exato do molho dourado.")
    captured_kwargs: dict[str, Any] = {}

    class _FakeInteractions:
        def create(self, **kwargs: Any) -> Any:
            captured_kwargs.update(kwargs)
            return SimpleNamespace(
                output_audio=SimpleNamespace(
                    data=base64.b64encode(wav_bytes).decode("ascii"),
                    mime_type="audio/wav",
                )
            )

    fake_client = SimpleNamespace(interactions=_FakeInteractions())
    provider = GeminiTTSProvider(
        model_id="gemini-3.8-flash-tts",
        voice_id="Kore",
        client=fake_client,
    )
    out_wav = tmp_path / "gemini_out.wav"
    res = provider.synthesize(
        TTSSynthesisRequest(
            episode_id="EP_TTS_01",
            text="Olha o ponto exato do molho dourado.",
            output_path=out_wav,
            coq_category=CoQCategory.FIRST_PASS,
        ),
        finops=finops,
    )

    assert out_wav.is_file()
    assert res.provider == "gemini_tts"
    assert res.voice_id == "Kore"
    assert res.duration_sec >= 2.5
    assert res.recorded_in_finops is True
    assert res.cost_usd > 0.0
    assert captured_kwargs["model"] == "gemini-3.8-flash-tts"
    assert captured_kwargs["generation_config"]["speech_config"] == [{"voice": "Kore"}]

    spent_usd, _ = db.get_episode_spend_totals("EP_TTS_01")
    assert spent_usd == pytest.approx(res.cost_usd)
    db.close()


@pytest.mark.unit
def test_elevenlabs_tts_provider_http_mock_and_commercial_tier_guard(tmp_path: Path) -> None:
    # Plano grátis é estritamente proibido comercialmente
    with pytest.raises(ValueError, match="Plano gratuito"):
        ElevenLabsTTSProvider(
            api_key="test-key",
            voice_id="voice_br_01",
            commercial_tier="free",
        )

    db = OrchestratorDB(tmp_path / "tts_eleven.db")
    _register_test_episode(db, "EP_TTS_02")
    finops = FinOpsEngine(db)
    raw_pcm = b"\x10\x05\xf0\xfa" * 12000  # 24000 amostras = 1.0s em 24kHz mono PCM16
    seen_requests: list[httpx.Request] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        return httpx.Response(200, content=raw_pcm)

    client = httpx.Client(transport=httpx.MockTransport(_handler))
    provider = ElevenLabsTTSProvider(
        api_key="el_commercial_key",
        voice_id="voice_chef_ptbr",
        commercial_tier="starter",
        http_client=client,
    )
    out_wav = tmp_path / "eleven_out.wav"
    res = provider.synthesize(
        TTSSynthesisRequest(
            episode_id="EP_TTS_02",
            text="Manteiga fria fora do fogo transforma a textura do molho.",
            output_path=out_wav,
            coq_category=CoQCategory.FIRST_PASS,
        ),
        finops=finops,
    )
    client.close()

    assert out_wav.is_file()
    assert res.provider == "elevenlabs"
    assert res.voice_id == "voice_chef_ptbr"
    assert res.sample_rate_hz == 24000
    assert res.duration_sec == pytest.approx(1.0, abs=0.05)
    assert res.recorded_in_finops is True
    assert len(seen_requests) == 1
    assert seen_requests[0].headers["xi-api-key"] == "el_commercial_key"
    assert "/v1/text-to-speech/voice_chef_ptbr" in str(seen_requests[0].url)
    db.close()


@pytest.mark.unit
def test_create_tts_provider_selects_from_settings() -> None:
    gemini_cfg = TTSSettings(
        tts_provider=TTSProviderMode.GEMINI_TTS,
        gemini_api_key=SecretStr("fake-gemini-key"),
        gemini_tts_voice_id="Puck",
    )
    p1 = create_tts_provider(gemini_cfg)
    assert isinstance(p1, GeminiTTSProvider)
    assert p1.voice_id == "Puck"

    el_cfg = TTSSettings(
        tts_provider=TTSProviderMode.ELEVENLABS,
        elevenlabs_api_key=SecretStr("fake-el-key"),
        elevenlabs_voice_id="voice_01",
        elevenlabs_commercial_tier="creator",
    )
    p2 = create_tts_provider(el_cfg)
    assert isinstance(p2, ElevenLabsTTSProvider)
    assert p2.voice_id == "voice_01"
    assert p2.commercial_tier == "creator"


# ---------------------------------------------------------------------------
# 2. Alinhamento Forçado (`D-23`) e Legendas Cinéticas (`D-43B` + `G-03-R3`)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_forced_alignment_exact_script_and_whisperx_mock_no_transcribe(tmp_path: Path) -> None:
    wav_path = tmp_path / "voice.wav"
    script = "Olha o ponto do pé-de-moleque, tá brilhando na panela!"
    wav_path.write_bytes(build_synthetic_speech_wav_bytes(script))

    # Fallback determinístico proporcional preserva 100% do vocabulário culinário
    aligner = ForcedAligner(prefer_whisperx=False)
    d23_json = tmp_path / "alignment_d23.json"
    art = aligner.align(
        wav_path,
        episode_id="EP_ALIGN_01",
        script_text=script,
        output_json_path=d23_json,
    )
    assert art.engine == "deterministic_proportional"
    assert d23_json.is_file()
    assert [w.word for w in art.words] == [
        "Olha",
        "o",
        "ponto",
        "do",
        "pé-de-moleque,",
        "tá",
        "brilhando",
        "na",
        "panela!",
    ]
    for prev, nxt in zip(art.words, art.words[1:], strict=False):
        assert prev.end_sec <= nxt.start_sec + 1e-4

    # Mock de WhisperX comprovando alinhamento forçado (NUNCA chama transcribe)
    called_align: dict[str, Any] = {}

    class _FakeWhisperX:
        def transcribe(self, *args: Any, **kwargs: Any) -> Any:
            raise AssertionError("Proibido usar transcrição aberta; usar apenas align().")

        def load_audio(self, path: str) -> list[float]:
            assert Path(path) == wav_path
            return [0.0, 0.1]

        def load_align_model(
            self,
            *,
            language_code: str,
            device: str,
        ) -> tuple[str, dict[str, str]]:
            assert language_code == "pt"
            return "mock_model", {"device": device}

        def align(
            self,
            segments: list[dict[str, Any]],
            model: Any,
            metadata: Any,
            audio: Any,
            device: str,
            return_char_alignments: bool = False,
        ) -> dict[str, Any]:
            del model, metadata, audio, device, return_char_alignments
            called_align["segments"] = segments
            return {
                "segments": [
                    {
                        "words": [
                            {"word": "Olha", "start": 0.0, "end": 0.3, "score": 0.96},
                            {"word": "o", "start": 0.3, "end": 0.45, "score": 0.92},
                        ]
                    }
                ]
            }

    wx_aligner = ForcedAligner(prefer_whisperx=True, whisperx_module=_FakeWhisperX())
    wx_art = wx_aligner.align(wav_path, episode_id="EP_ALIGN_01", script_text=script)
    assert wx_art.engine == "whisperx"
    assert called_align["segments"][0]["text"] == script
    assert len(wx_art.words) == 9
    assert wx_art.words[4].word == "pé-de-moleque,"


@pytest.mark.unit
def test_kinetic_captions_ass_passes_g03_r3_safe_zone_and_contrast(tmp_path: Path) -> None:
    # Testa redistribuição para nunca gerar bloco órfão de 1 palavra (5, 7, 10 palavras)
    for n_words in (2, 3, 4, 5, 7, 10):
        words = [
            WordTimestamp(word=f"palavra{i}", start_sec=i * 0.4, end_sec=(i + 1) * 0.4)
            for i in range(n_words)
        ]
        blocks = group_words_into_blocks(words, words_per_block=3)
        assert all(2 <= len(b) <= 4 for b in blocks), f"Falha para n_words={n_words}: {blocks}"

    # Rejeita contraste insuficiente WCAG AA
    with pytest.raises(ValueError, match="Contraste"):
        CaptionStyleConfig(fg_hex="#777777", bg_hex="#666666")

    wav_path = tmp_path / "vox.wav"
    script = "Olha o segredo simples que salva a emulsão cremosa na cozinha."
    wav_path.write_bytes(build_synthetic_speech_wav_bytes(script))
    alignment = ForcedAligner(prefer_whisperx=False).align(
        wav_path, episode_id="EP_CAP_01", script_text=script
    )

    ass_path = tmp_path / "captions_d43b.ass"
    captions = generate_kinetic_ass(alignment, ass_path, episode_id="EP_CAP_01")
    assert ass_path.is_file()
    ass_text = ass_path.read_text(encoding="utf-8")
    assert "PlayResX: 1080" in ass_text
    assert "PlayResY: 1920" in ass_text
    assert "Dialogue: 0," in ass_text

    # Validação determinística G-03-R3 sobre os blocos gerados
    from src.validators.g03_checks import VideoSafeZoneInput

    r3_log = validate_safe_zone_9x16(
        VideoSafeZoneInput(
            target_artifact=str(ass_path),
            width=TARGET_WIDTH_PX,
            height=TARGET_HEIGHT_PX,
            codec="h264",
            pix_fmt="yuv420p",
            fps=30.0,
            faststart=True,
            caption_blocks=captions.to_caption_block_specs(),
        )
    )
    assert r3_log.pass_fail is True, f"Erros G-03-R3: {r3_log.errors}"


# ---------------------------------------------------------------------------
# 3. FFmpeg Mastering, Cartão Final Animado & Media Inspector (`G-03-R3`/`R4`)
# ---------------------------------------------------------------------------


@requires_ffmpeg
@pytest.mark.integration
def test_ffmpeg_trim_tail_fallback_25d_upscale_lut_and_end_card(tmp_path: Path) -> None:
    clip_720 = _make_synthetic_clip(
        tmp_path / "clip_720.mp4", width=720, height=1280, duration_sec=4.0, fps=30
    )

    # 1. TRIM_TAIL (US$ 0) mantendo >= 2.0s
    trimmed = trim_tail(clip_720, trim_sec=1.0, min_duration_sec=2.0)
    assert trimmed.is_file()
    assert probe_media_duration_sec(trimmed) == pytest.approx(3.0, abs=0.25)

    with pytest.raises(ValueError, match="mínimo obrigatório"):
        trim_tail(clip_720, trim_sec=2.5, min_duration_sec=2.0)

    # 2. FALLBACK_25D sobre keyframe PNG aprovado
    keyframe_png = _make_solid_png(tmp_path / "kf_01.png")
    fb_mp4 = render_fallback_25d(keyframe_png, duration_sec=2.5, output_path=tmp_path / "fb.mp4")
    fb_probe = inspect_video_stream(fb_mp4)
    assert (fb_probe.width, fb_probe.height) == (1080, 1920)
    assert fb_probe.codec == "h264"
    assert fb_probe.pix_fmt == "yuv420p"
    assert fb_probe.faststart is True
    assert fb_probe.duration_sec == pytest.approx(2.5, abs=0.25)

    # 3. Upscale 720p -> 1080p Lanczos + Rec.709 + Show LUT (.cube)
    lut_file = _write_identity_cube_lut(tmp_path / "show_lut.cube")
    upscaled = normalize_and_upscale_clip(
        clip_720,
        tmp_path / "upscaled_1080.mp4",
        lut_cube_path=lut_file,
        contrast=1.04,
        saturation=1.05,
    )
    up_probe = inspect_video_stream(upscaled)
    assert (up_probe.width, up_probe.height) == (1080, 1920)
    assert up_probe.codec == "h264"
    assert up_probe.faststart is True

    # 4. Cartão Final Animado (3–4s) via FFmpeg + exportador Remotion plugável
    ec_cfg = EndCardConfig(
        episode_id="EP_EC_01",
        title_text="Qual ingrediente muda tudo?",
        cta_text="SALVE O EPISÓDIO",
        duration_sec=3.5,
        fps=30,
    )
    remotion_exporter = RemotionEndCardExporter(fallback_renderer=FFmpegEndCardRenderer())
    endcard_mp4 = remotion_exporter.render(
        ec_cfg,
        tmp_path / "endcard.mp4",
        cover_image_path=keyframe_png,
    )
    assert endcard_mp4.with_suffix(".remotion_props.json").is_file()
    ec_probe = inspect_video_stream(endcard_mp4)
    assert (ec_probe.width, ec_probe.height) == (1080, 1920)
    assert 3.0 <= ec_probe.duration_sec <= 4.1
    assert ec_probe.faststart is True


@requires_ffmpeg
@pytest.mark.integration
def test_mix_social_audio_and_assemble_final_master_pass_g03_r3_and_r4(tmp_path: Path) -> None:
    script = (
        "Olha o ponto exato do molho dourado. "
        "Fora do fogo a manteiga firma rápido e o prato brilha no final."
    )
    voice_wav = tmp_path / "voice.wav"
    voice_wav.write_bytes(build_synthetic_speech_wav_bytes(script, min_duration_sec=4.5))
    bed_wav = generate_licensed_ambient_bed_wav(tmp_path / "bed.wav", duration_sec=8.5)

    # Mixagem social padrão (SERIAL_CLIFFHANGER): -14 LUFS, <= -1 dBTP, cauda <= 150ms
    mixed_wav = mix_social_audio(
        voice_wav,
        tmp_path / "mix_serial.wav",
        music_bed_path=bed_wav,
        ending_strategy=EndingStrategy.SERIAL_CLIFFHANGER,
        target_duration_sec=7.5,
    )
    audio_metrics = inspect_audio_metrics(
        mixed_wav, ending_strategy=EndingStrategy.SERIAL_CLIFFHANGER
    )
    r4_log = validate_social_audio(audio_metrics)
    assert r4_log.pass_fail is True, f"Falha G-03-R4 (serial): {r4_log.errors} | {audio_metrics}"

    # Mixagem SEAMLESS_LOOP: cauda <= 80ms sem clique
    mixed_loop = mix_social_audio(
        voice_wav,
        tmp_path / "mix_loop.wav",
        music_bed_path=bed_wav,
        ending_strategy=EndingStrategy.SEAMLESS_LOOP,
    )
    loop_metrics = inspect_audio_metrics(
        mixed_loop, ending_strategy=EndingStrategy.SEAMLESS_LOOP
    )
    r4_loop = validate_social_audio(loop_metrics)
    assert r4_loop.pass_fail is True, f"Falha G-03-R4 (loop): {r4_loop.errors} | {loop_metrics}"

    # Montagem final completa: 2 clipes 720p + legendas .ass + cartão final 3.5s + áudio mixado
    c1 = _make_synthetic_clip(tmp_path / "sh01.mp4", duration_sec=2.5, color_hex="0xB87040")
    c2 = _make_synthetic_clip(tmp_path / "sh02.mp4", duration_sec=2.5, color_hex="0xD28A52")
    alignment = ForcedAligner(prefer_whisperx=False).align(
        voice_wav, episode_id="EP_MASTER", script_text=script
    )
    captions = generate_kinetic_ass(alignment, tmp_path / "caps.ass", episode_id="EP_MASTER")
    end_card = FFmpegEndCardRenderer().render(
        EndCardConfig(episode_id="EP_MASTER", duration_sec=3.0),
        tmp_path / "end_card.mp4",
    )

    master_out = tmp_path / "master_1080x1920.mp4"
    res = assemble_final_master(
        [c1, c2],
        mixed_wav,
        master_out,
        episode_id="EP_MASTER",
        ass_captions_path=Path(captions.ass_path),
        end_card_path=end_card,
        fps=30,
    )

    assert Path(res.master_video_path).is_file()
    assert res.master_sha256 == compute_file_sha256(master_out)
    assert Path(res.cover_9x16_path).is_file()
    assert Path(res.cover_4x5_path).is_file()
    assert res.timeline_otio_path and Path(res.timeline_otio_path).is_file()

    with Image.open(res.cover_4x5_path) as cov45:
        assert cov45.size == (1080, 1350)

    # Validação real G-03-R3 + G-03-R4 + blackdetect/freezedetect no MP4 entregue
    safe_zone = inspect_video_safe_zone(
        master_out,
        caption_blocks=captions.to_caption_block_specs(),
    )
    r3_log = validate_safe_zone_9x16(safe_zone)
    assert r3_log.pass_fail is True, f"Falha G-03-R3 no master: {r3_log.errors}"

    master_audio = inspect_audio_metrics(
        master_out, ending_strategy=EndingStrategy.SERIAL_CLIFFHANGER
    )
    r4_master = validate_social_audio(master_audio)
    assert r4_master.pass_fail is True, f"Falha G-03-R4 no master: {r4_master.errors}"

    anomalies = detect_black_and_freeze(master_out)
    assert anomalies.black_intervals == []


# ---------------------------------------------------------------------------
# 4. Pré-Filtro Perceptual Local (`DINOv2`/`CLIP` + fallback determinístico)
# ---------------------------------------------------------------------------


@requires_ffmpeg
@pytest.mark.integration
def test_perceptual_filter_extracts_frames_approves_match_and_rejects_drift(
    tmp_path: Path,
) -> None:
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)

    ref_warm = _make_solid_png(tmp_path / "ref_warm.png", rgb=(210, 125, 55))
    matching_clip = _make_synthetic_clip(
        tmp_path / "warm_clip.mp4", duration_sec=2.5, color_hex="0xD27D37"
    )
    drifting_clip = _make_synthetic_clip(
        tmp_path / "cold_blue_clip.mp4", duration_sec=2.5, color_hex="0x0A1590"
    )

    frames = extract_clip_frames(matching_clip, tmp_path / "frames_extract", num_frames=5)
    assert len(frames) == 5
    assert all(f.is_file() for f in frames)

    pf = LocalPerceptualFilter(threshold=0.55, min_frame_threshold=0.45, num_frames=5)
    ok_res = pf.evaluate_clip(matching_clip, [ref_warm], work_dir=tmp_path / "pf_ok")
    bad_res = pf.evaluate_clip(drifting_clip, [ref_warm], work_dir=tmp_path / "pf_bad")

    assert ok_res.passed is True
    assert ok_res.rejected_early is False
    assert ok_res.mean_similarity > bad_res.mean_similarity
    assert bad_res.passed is False
    assert bad_res.rejected_early is True


# ---------------------------------------------------------------------------
# 5. Agentes Cognitivos Finais (`AgentAudioDirector` e `AgentCompColorDirector`)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_audio_director_and_comp_color_director_structured_output_and_finops(
    tmp_path: Path,
) -> None:
    db = OrchestratorDB(tmp_path / "agents_s5.db")
    _register_test_episode(db, "EP_AGENTS_S5")
    finops = FinOpsEngine(db)
    env = _make_test_envelope("EP_AGENTS_S5")

    # Validação comercial G-05 no schema D-20 bloqueia licença gratuita
    with pytest.raises(ValueError, match="Licença musical inválida"):
        SonicBibleSpec(
            episode_id="EP_AGENTS_S5",
            music_license_ref="free_music_archive",
        )

    valid_d20 = SonicBibleSpec(
        episode_id="EP_AGENTS_S5",
        voice_id="Kore",
        music_track_id="epidemic_kitchen_groove_12",
        music_license_ref="G-05#EPIDEMIC-PRO-2026",
        sfx_cues=[SFXSpotCue(beat_id="B01", time_sec=0.2, sfx_type="pan_sizzle", gain_db=-12.0)],
        mixing_recipe=MixingRecipe(ending_strategy=EndingStrategy.SERIAL_CLIFFHANGER),
    )
    audio_agent = AgentAudioDirector(
        model=_FakeStructuredLLM([valid_d20]),
        finops=finops,
    )
    audio_out = audio_agent.plan_sonic_bible(env)
    assert audio_out.sonic_bible.artifact_id == "D-20"
    assert audio_out.sonic_bible.music_license_ref == "G-05#EPIDEMIC-PRO-2026"
    assert audio_agent.last_run is not None
    assert audio_agent.last_run.recorded_in_finops is True

    valid_d60 = ColorGradeSpec(
        episode_id="EP_AGENTS_S5",
        show_lut_name="kitchen_golden_rec709",
        contrast=1.04,
        saturation=1.08,
        sharpen_strength=0.4,
    )
    color_agent = AgentCompColorDirector(
        model=_FakeStructuredLLM([valid_d60]),
        finops=finops,
    )
    color_out = color_agent.plan_color_grade(env)
    assert color_out.color_grade.artifact_id == "D-60"
    assert color_out.color_grade.color_space == "Rec.709"
    assert color_agent.last_run is not None
    assert color_agent.last_run.recorded_in_finops is True

    total_usd, _ = db.get_episode_spend_totals("EP_AGENTS_S5")
    assert total_usd > 0.0
    db.close()


# ---------------------------------------------------------------------------
# 6. Fluxo Completo `inbox_flow/ -> M5 (TRIM_TAIL / 2.5D / Pre-Filter) -> M6 -> M7 -> MP4 + D-48B`
# ---------------------------------------------------------------------------


@requires_ffmpeg
@pytest.mark.integration
def test_e2e_inbox_flow_to_final_mp4_and_d48b_via_pilot_resume(tmp_path: Path) -> None:
    source_md = tmp_path / "cap01.md"
    source_md.write_text(
        "# Capítulo 1\nNa cozinha, a manteiga fria fora do fogo salva o molho brilhante.",
        encoding="utf-8",
    )
    canon_json = tmp_path / "canon.json"
    canon_json.write_text(_build_valid_canon().model_dump_json(indent=2), encoding="utf-8")
    jobs_dir = tmp_path / "jobs"

    # Fase 1: gera outbox_flow/shot_manifest.json e pausa em M4/FLOW_DROPZONE_VIDEOS
    start_res = run_pilot_episode(
        source_path=source_md,
        canon_path=canon_json,
        episode_id="EP_E2E_S5",
        jobs_dir=jobs_dir,
        live=False,
    )
    assert "M4/FLOW_DROPZONE_VIDEOS" in start_res.pending_gates

    # Fase 2: solta clipes .mp4 em jobs/EP_E2E_S5/inbox_flow/ (mesma paleta quente dos keyframes)
    inbox_dir = jobs_dir / "EP_E2E_S5" / "inbox_flow"
    for shot_id, dur in (("SH-01", 3.0), ("SH-02", 3.0), ("SH-03", 3.5)):
        clip_path = _make_synthetic_clip(
            inbox_dir / f"{shot_id}.mp4",
            width=720,
            height=1280,
            duration_sec=dur,
            color_hex="0xC68048",
        )
        (inbox_dir / f"{shot_id}.mp4.sha256").write_text(
            compute_file_sha256(clip_path), encoding="utf-8"
        )

    # Fase 3: executa resume (M4 ingest -> M5 pre-filter/QA -> M6 TTS/WhisperX/mix -> M7 MP4+D-48B)
    resume_res = resume_pilot_episode(
        episode_id="EP_E2E_S5",
        jobs_dir=jobs_dir,
        live=False,
        auto_approve_hitl=True,
    )
    assert resume_res.job_status == JobStatus.COMPLETED.value
    assert {"M5", "M6", "M7"}.issubset(set(resume_res.completed_stages))
    assert resume_res.g03_r3_passed is True
    assert resume_res.g03_r4_passed is True
    assert resume_res.master_video_uri is not None
    master_mp4 = Path(resume_res.master_video_uri)
    assert master_mp4.is_file()
    assert resume_res.master_video_sha256 == compute_file_sha256(master_mp4)

    probe = inspect_video_stream(master_mp4)
    assert (probe.width, probe.height) == (1080, 1920)
    assert probe.codec == "h264"
    assert probe.pix_fmt == "yuv420p"
    assert probe.faststart is True

    assert resume_res.handover_pack_path is not None
    d48b = DistributionHandoverPack.model_validate_json(
        Path(resume_res.handover_pack_path).read_text(encoding="utf-8")
    )
    assert d48b.ai_disclosure.is_ai_generated is True
    assert d48b.master_sha256 == resume_res.master_video_sha256
    assert Path(d48b.cover_frames.frame_9x16_uri).is_file()
    assert Path(d48b.cover_frames.crop_4x5_uri).is_file()

    # Verifica também invocação direta do subcomando CLI `resume`
    start_cli = run_pilot_episode(
        source_path=source_md,
        canon_path=canon_json,
        episode_id="EP_CLI_RES",
        jobs_dir=jobs_dir,
        live=False,
    )
    assert "M4/FLOW_DROPZONE_VIDEOS" in start_cli.pending_gates
    cli_inbox = jobs_dir / "EP_CLI_RES" / "inbox_flow"
    for shot_id in ("SH-01", "SH-02", "SH-03"):
        _make_synthetic_clip(cli_inbox / f"{shot_id}.mp4", duration_sec=2.5, color_hex="0xC68048")

    exit_code = pilot_main(
        ["resume", "--episode-id", "EP_CLI_RES", "--jobs-dir", str(jobs_dir), "--dry-run"]
    )
    assert exit_code == 0
    assert (jobs_dir / "EP_CLI_RES" / "master" / "D-48B.json").is_file()


@requires_ffmpeg
@pytest.mark.integration
def test_m5_executes_real_trim_tail_and_fallback_25d_into_m6_m7_master(tmp_path: Path) -> None:
    """Valida que M5 aciona FFmpeg real em TRIM_TAIL e FALLBACK_25D e entrega MP4 validado."""
    jobs_dir = tmp_path / "jobs"
    db = OrchestratorDB(tmp_path / "m5_recovery.db")
    finops = FinOpsEngine(db)
    dropzone = FlowDropzoneAdapter(jobs_base_dir=jobs_dir)
    canon = _build_valid_canon()
    bp = _build_valid_blueprint()
    ep_id = "EP_M5_REAL"

    inbox = dropzone.episode_inbox_dir(ep_id)
    inbox.mkdir(parents=True, exist_ok=True)
    kf1 = _make_solid_png(inbox / "SH-01_keyframe.png", rgb=(198, 128, 72))
    kf2 = _make_solid_png(inbox / "SH-02_keyframe.png", rgb=(188, 120, 68))
    _make_synthetic_clip(inbox / "SH-01.mp4", duration_sec=4.0, color_hex="0xC68048")
    _make_synthetic_clip(inbox / "SH-02.mp4", duration_sec=3.0, color_hex="0xBC7844")

    class _SW:
        def generate(self, env: PipelineEnvelope, *, attempt: int) -> ScreenwriterOutput:
            del env, attempt
            return ScreenwriterOutput(
                canon_ledger=canon,
                retention_blueprint=bp,
                fountain_script="INT. COZINHA - DIA\nAção direta.",
                cost_usd=0.0,
            )

    class _Critic:
        def evaluate_gate(self, env: PipelineEnvelope, *, gate_id: str) -> ShadowCriticVerdict:
            del env, gate_id
            from src.domain.enums import GateDecision

            return ShadowCriticVerdict(
                decision=GateDecision.APROVADO,
                rationale="Aprovado no teste M5.",
                cost_usd=0.0,
            )

    class _VD:
        def plan_storyboard(self, env: PipelineEnvelope) -> StoryboardOutput:
            del env
            from src.validators.g03_checks import MANDATORY_VIDEO_PROMPT_SUFFIX

            return StoryboardOutput(
                shots=[
                    ShotState(
                        shot_id="SH-01",
                        idempotency_key=build_idempotency_key(ep_id, "SH-01", "M4", 1),
                        duration_sec=4.0,
                        prompt=f"Stylized 3D pan sizzling sauce, {MANDATORY_VIDEO_PROMPT_SUFFIX}",
                        keyframe_uri=str(kf1),
                        keyframe_approved=True,
                    ),
                    ShotState(
                        shot_id="SH-02",
                        idempotency_key=build_idempotency_key(ep_id, "SH-02", "M4", 1),
                        duration_sec=3.0,
                        prompt=f"Stylized 3D chef plating dish, {MANDATORY_VIDEO_PROMPT_SUFFIX}",
                        keyframe_uri=str(kf2),
                        keyframe_approved=True,
                    ),
                ],
                cost_usd=0.0,
            )

    class _RecoveryQA:
        def evaluate_shot(self, shot: ShotState, env: PipelineEnvelope) -> QAEvaluation:
            del env
            # SH-01: falha apenas na cauda na 1ª tentativa -> TRIM_TAIL real via FFmpeg
            if shot.shot_id == "SH-01" and not shot.trim_tail_applied:
                return QAEvaluation(
                    score=0.60,
                    tail_only_defect=True,
                    error_code="TAIL_FOOD_MUTATION",
                    cost_usd=0.0,
                )
            # SH-02: falha sempre -> esgota 2x REGENERATE -> cai em FALLBACK_25D real via FFmpeg
            if shot.shot_id == "SH-02":
                return QAEvaluation(
                    score=0.40,
                    critical_zero=True,
                    error_code="HAND_DRIFT",
                    cost_usd=0.0,
                )
            return QAEvaluation(score=0.96, cost_usd=0.0)

    class _Pub:
        def publish_resumable(
            self, *, episode_id: str, idempotency_key: str, handover: DistributionHandoverPack
        ) -> PublishResult:
            del idempotency_key, handover
            return PublishResult(published_media_id=f"ig_{episode_id}", remote_job_id="rem_1")

        def reconcile_publish(
            self, *, episode_id: str, idempotency_key: str, remote_job_id: str | None
        ) -> PublishResult | None:
            del episode_id, idempotency_key, remote_job_id
            return None

    deps = OrchestratorDependencies(
        db=db,
        finops=finops,
        media_provider=dropzone,
        screenwriter=_SW(),
        critic=_Critic(),
        visual_director=_VD(),
        qa_guardian=_RecoveryQA(),
        perceptual_filter=LocalPerceptualFilter(threshold=0.50),
        audio_engine=LocalAudioMasteringEngine(
            jobs_base_dir=jobs_dir,
            tts_provider=OfflineDeterministicTTSProvider(),
        ),
        mastering_engine=LocalEditorialMasteringEngine(jobs_base_dir=jobs_dir, fps=30),
        publisher=_Pub(),
        notifier=InMemoryNotifier(),
    )
    orch = CoreDAGOrchestrator(deps)
    env = orch.start_episode(
        episode_input=EpisodeInput(
            program_id=canon.program_id,
            episode_id=ep_id,
            source_text_path="inputs/cap01.md",
            media_provider=MediaProviderMode.FLOW_DROPZONE,
            ending_strategy=EndingStrategy.SERIAL_CLIFFHANGER,
            duration_target_sec=32,
        ),
        config_fingerprint=ConfigFingerprint(
            git_commit="s5_m5_real",
            prompt_template_version="2.0.0",
            llm_model_id="fake",
            media_provider_mode=MediaProviderMode.FLOW_DROPZONE,
            media_model_id="flow",
            seed=7,
            ffmpeg_version="6.1.1",
        ),
        autonomy_policy=AutonomyPolicy(current_stage=AutonomyStage.STAGE_3_FULL_AUTO),
    )

    assert env.job_status is JobStatus.COMPLETED
    sh01 = next(s for s in env.shots if s.shot_id == "SH-01")
    sh02 = next(s for s in env.shots if s.shot_id == "SH-02")

    assert sh01.recovery_action is ShotRecoveryAction.TRIM_TAIL
    assert sh01.trim_tail_applied is True
    assert sh01.asset_path and "_trimmed.mp4" in sh01.asset_path
    assert Path(sh01.asset_path).is_file()
    assert probe_media_duration_sec(Path(sh01.asset_path)) == pytest.approx(3.0, abs=0.25)

    assert sh02.recovery_action is ShotRecoveryAction.FALLBACK_25D
    assert sh02.fallback_25d_used is True
    assert sh02.asset_path and "_fallback_25d.mp4" in sh02.asset_path
    assert Path(sh02.asset_path).is_file()

    assert env.master_video_uri and Path(env.master_video_uri).is_file()
    assert env.handover_pack is not None
    assert env.handover_pack.ai_disclosure.is_ai_generated is True
    db.close()


# ---------------------------------------------------------------------------
# 7. Auditoria de Resiliência em Produção (Escape FFmpeg, PCM->WAV e R-05)
# ---------------------------------------------------------------------------


@requires_ffmpeg
@pytest.mark.integration
def test_ffmpeg_filter_path_escaping_with_spaces_colons_and_apostrophe(tmp_path: Path) -> None:
    """Garante escape seguro para `ass=...` e `lut3d=...` em pastas com espaços, `:` e `'`."""
    tricky_dir = tmp_path / "pasta com espacos & chef's:v1"
    tricky_dir.mkdir(parents=True)

    clip = _make_synthetic_clip(tricky_dir / "clipe entrada.mp4", duration_sec=2.2)
    lut = _write_identity_cube_lut(tricky_dir / "show lut quente.cube")
    script = "Olha o molho brilhando na panela quente."
    voice = tricky_dir / "voz ptbr.wav"
    voice.write_bytes(build_synthetic_speech_wav_bytes(script, min_duration_sec=2.5))
    mixed = mix_social_audio(voice, tricky_dir / "mix final.wav")

    alignment = ForcedAligner(prefer_whisperx=False).align(
        voice, episode_id="EP_ESC", script_text=script
    )
    caps = generate_kinetic_ass(alignment, tricky_dir / "legendas finais.ass", episode_id="EP_ESC")

    master_out = tricky_dir / "master final 1080x1920.mp4"
    res = assemble_final_master(
        [clip],
        mixed,
        master_out,
        episode_id="EP_ESC",
        ass_captions_path=Path(caps.ass_path),
        lut_cube_path=lut,
        fps=30,
    )
    probe = inspect_video_stream(Path(res.master_video_path))
    assert (probe.width, probe.height) == (1080, 1920)
    assert probe.codec == "h264"
    assert probe.faststart is True


@requires_ffmpeg
@pytest.mark.integration
def test_gemini_tts_wraps_raw_pcm_l16_into_valid_wav_for_ffmpeg(tmp_path: Path) -> None:
    """Confirma encapsulamento automático de PCM bruto (`audio/L16` / `audio/pcm`) em WAV 24kHz."""
    import struct
    import wave

    # Gera 1.0s de PCM16 24kHz mono puro (sem cabeçalho RIFF/WAVE)
    raw_pcm = struct.pack("<24000h", *[int(12000 * ((i % 48) / 48.0 - 0.5)) for i in range(24000)])

    for idx, mime in enumerate(("audio/L16;codec=pcm;rate=24000", "audio/pcm")):
        fake_client = SimpleNamespace(
            interactions=SimpleNamespace(
                create=lambda *_a, _m=mime, **_kw: SimpleNamespace(
                    output_audio=SimpleNamespace(
                        data=base64.b64encode(raw_pcm).decode("ascii"),
                        mime_type=_m,
                    )
                )
            )
        )
        provider = GeminiTTSProvider(voice_id="Kore", client=fake_client)
        out_wav = tmp_path / f"gemini_pcm_{idx}.wav"
        res = provider.synthesize(
            TTSSynthesisRequest(
                episode_id=f"EP_PCM_{idx}",
                text="Teste de encapsulamento PCM para WAV.",
                output_path=out_wav,
            )
        )

        raw_header = out_wav.read_bytes()[:12]
        assert raw_header[:4] == b"RIFF"
        assert raw_header[8:12] == b"WAVE"
        assert res.sample_rate_hz == 24000
        assert res.duration_sec == pytest.approx(1.0, abs=0.05)

        with wave.open(str(out_wav), "rb") as wf:
            assert wf.getframerate() == 24000
            assert wf.getsampwidth() == 2
            assert wf.getnchannels() == 1

        # Confirma leitura sem erro pelo ffprobe real
        assert probe_media_duration_sec(out_wav) == pytest.approx(1.0, abs=0.05)


@pytest.mark.unit
def test_heavy_job_semaphore_serializes_wip2_and_all_subprocess_have_timeout() -> None:
    """Valida R-05 (`max_concurrent_heavy_jobs = 1`), reentrância e timeout em todo subprocess."""
    import ast
    import threading
    import time

    from src.engines.concurrency import HeavyJobLimiter, get_heavy_job_limiter
    from src.engines.ffmpeg_master import _run_ffmpeg

    # 1. Semáforo global padrão tem limite 1 (R-05)
    assert get_heavy_job_limiter().max_concurrent == 1

    # 2. Duas threads concorrentes (WIP = 2) são estritamente serializadas (peak == 1)
    limiter = HeavyJobLimiter(max_concurrent=1)
    overlap_detected = False

    def _worker(idx: int) -> None:
        nonlocal overlap_detected
        # Reentrância na mesma thread não deve causar deadlock
        with (
            limiter.acquire(f"heavy_ep_{idx}"),
            limiter.acquire(f"heavy_ep_{idx}_nested"),
        ):
            if limiter.active_count > 1:
                overlap_detected = True
            time.sleep(0.08)

    t1 = threading.Thread(target=_worker, args=(1,))
    t2 = threading.Thread(target=_worker, args=(2,))
    t1.start()
    t2.start()
    t1.join(timeout=5.0)
    t2.join(timeout=5.0)

    assert overlap_detected is False
    assert limiter.peak_concurrent == 1
    assert limiter.active_count == 0
    assert limiter.total_acquisitions == 2

    # 3. Timeout explícito em subprocess libera o semáforo global mesmo em caso de TimeoutExpired
    with pytest.raises(subprocess.TimeoutExpired):
        _run_ffmpeg(
            ["python3", "-c", "import time; time.sleep(2)"],
            timeout_sec=0.05,
            job_name="timeout_probe",
        )
    assert get_heavy_job_limiter().active_count == 0

    # 4. Auditoria AST: 100% dos `subprocess.run` em `src/` possuem argumento explícito `timeout=`
    missing_timeout: list[str] = []
    for py_file in sorted(Path("src").rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "run"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "subprocess"
            ):
                kw_names = {kw.arg for kw in node.keywords}
                if "timeout" not in kw_names:
                    missing_timeout.append(f"{py_file}:{node.lineno}")
    assert missing_timeout == [], f"subprocess.run sem timeout explícito: {missing_timeout}"
