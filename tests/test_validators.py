"""Testes unitários dos validadores determinísticos zero-LLM `G-03` (`src/validators/`)."""

from __future__ import annotations

import pytest

from src.domain import EndingStrategy
from src.validators import (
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
from tests.test_domain import _build_valid_blueprint, _build_valid_canon

# ---------------------------------------------------------------------------
# 1. Integridade referencial cruzada D-53B -> D-09
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_canon_referential_integrity_passes_when_all_refs_exist() -> None:
    """100% dos `canon_refs` de `D-53B` presentes em `D-09` resulta em `pass_fail=True`."""
    canon = _build_valid_canon()
    blueprint = _build_valid_blueprint()

    log = validate_canon_referential_integrity(blueprint, canon)
    assert log.pass_fail is True
    assert log.errors == []
    assert log.metrics["missing_refs_count"] == 0


@pytest.mark.unit
def test_canon_referential_integrity_fails_on_missing_ref() -> None:
    """Qualquer `canon_ref` ausente em `D-09` (topo ou RTM) deve reprovar o gate."""
    canon = _build_valid_canon()
    bp_data = _build_valid_blueprint().model_dump()
    bp_data["canon_refs"].append("D-09#prop_fantasma")
    bp_data["rtm_traceability"][0]["canon_refs"].append("D-09#char_inexistente")
    blueprint = _build_valid_blueprint().model_validate(bp_data)

    log = validate_canon_referential_integrity(blueprint, canon)
    assert log.pass_fail is False
    assert log.metrics["missing_refs_count"] == 2
    assert any("D-09#prop_fantasma" in err for err in log.errors)
    assert any("D-09#char_inexistente" in err for err in log.errors)


# ---------------------------------------------------------------------------
# 2. Safe Zone 9:16 & Legendas Cinéticas (G-03-R3)
# ---------------------------------------------------------------------------


def _valid_safe_zone_input() -> VideoSafeZoneInput:
    # Y 58%-74% de 1920px => [1113.6, 1420.8]; safe X => [60, 930]; safe Y => [250, 1500]
    return VideoSafeZoneInput(
        target_artifact="jobs/ep_01/master.mp4",
        width=1080,
        height=1920,
        codec="h264",
        pix_fmt="yuv420p",
        fps=30.0,
        faststart=True,
        subject_boxes=[BoundingBox(x=180, y=350, width=600, height=700)],
        face_boxes=[BoundingBox(x=360, y=420, width=260, height=300)],
        caption_blocks=[
            CaptionBlockSpec(
                block_id="CAP-01",
                text="Fogo alto queima",
                box=BoundingBox(x=140, y=1180, width=700, height=120),
                fg_hex="#FFFFFF",
                bg_hex="#111111",
            )
        ],
    )


@pytest.mark.unit
def test_safe_zone_9x16_passes_valid_master() -> None:
    """Vídeo 1080x1920 h264 yuv420p 30fps +faststart com legenda válida passa em G-03-R3."""
    log = validate_safe_zone_9x16(_valid_safe_zone_input())
    assert log.check_id == "G-03-R3"
    assert log.pass_fail is True
    assert log.metrics["min_wcag_contrast"] >= 4.5


@pytest.mark.unit
def test_safe_zone_9x16_rejects_codec_resolution_fps_and_faststart_violations() -> None:
    """Rejeita resolução != 1080x1920, codec != h264, pix_fmt != yuv420p, fps 60 e sem faststart."""
    bad = _valid_safe_zone_input().model_copy(
        update={
            "width": 1920,
            "height": 1080,
            "codec": "hevc",
            "pix_fmt": "yuv444p",
            "fps": 60.0,
            "faststart": False,
        }
    )
    log = validate_safe_zone_9x16(bad)
    assert log.pass_fail is False
    joined = " | ".join(log.errors)
    assert "Resolução inválida" in joined
    assert "Codec inválido" in joined
    assert "Pixel format inválido" in joined
    assert "FPS inválido" in joined
    assert "faststart" in joined


@pytest.mark.unit
def test_safe_zone_9x16_rejects_margins_caption_band_face_overlap_and_low_contrast() -> None:
    """Rejeita invasão de margens, legenda fora de Y 58%-74%, >4 palavras, rosto e baixo WCAG."""
    assert compute_wcag_contrast_ratio("#777777", "#999999") < 4.5

    bad = _valid_safe_zone_input().model_copy(
        update={
            "subject_boxes": [BoundingBox(x=20, y=200, width=960, height=1350)],
            "face_boxes": [BoundingBox(x=150, y=1200, width=300, height=200)],
            "caption_blocks": [
                CaptionBlockSpec(
                    block_id="CAP-BAD",
                    text="Legenda com palavras demais para o bloco cinético",
                    box=BoundingBox(x=140, y=1350, width=700, height=120),  # y2=1470 > 1420.8
                    fg_hex="#777777",
                    bg_hex="#999999",
                )
            ],
        }
    )
    log = validate_safe_zone_9x16(bad)
    assert log.pass_fail is False
    joined = " | ".join(log.errors)
    assert "margem superior violada" in joined
    assert "margem esquerda violada" in joined
    assert "margem direita violada" in joined
    assert "margem inferior violada" in joined
    assert "zona vertical Y 58%-74%" in joined
    assert "contagem de palavras" in joined
    assert "sobreposição detectada com face[0]" in joined
    assert "contraste WCAG AA insuficiente" in joined


# ---------------------------------------------------------------------------
# 3. Áudio Social (G-03-R4)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_social_audio_passes_serial_cliffhanger_and_seamless_loop() -> None:
    """Valida faixas dentro de -14 ± 1 LUFS, <= -1 dBTP, mono-check limpo e cauda no teto."""
    serial_log = validate_social_audio(
        SocialAudioInput(
            target_artifact="jobs/ep_01/mix.wav",
            integrated_lufs=-14.2,
            true_peak_dbtp=-1.1,
            mono_vocal_correlation=0.92,
            tail_silence_ms=140.0,
            ending_strategy=EndingStrategy.SERIAL_CLIFFHANGER,
        )
    )
    assert serial_log.pass_fail is True

    loop_log = validate_social_audio(
        SocialAudioInput(
            target_artifact="jobs/ep_02/mix_loop.wav",
            integrated_lufs=-13.5,
            true_peak_dbtp=-1.0,
            mono_vocal_correlation=0.88,
            tail_silence_ms=75.0,
            ending_strategy=EndingStrategy.SEAMLESS_LOOP,
            loop_seam_click_detected=False,
        )
    )
    assert loop_log.pass_fail is True


@pytest.mark.unit
def test_social_audio_rejects_loudness_peak_mono_tail_and_loop_click() -> None:
    """Rejeita desvio de LUFS, True Peak > -1 dBTP, cancelamento mono e cauda > 80ms em loop."""
    bad = SocialAudioInput(
        target_artifact="jobs/ep_01/mix_bad.wav",
        integrated_lufs=-11.8,
        true_peak_dbtp=-0.3,
        mono_vocal_correlation=0.2,
        tail_silence_ms=95.0,
        ending_strategy=EndingStrategy.SEAMLESS_LOOP,
        loop_seam_click_detected=True,
    )
    log = validate_social_audio(bad)
    assert log.pass_fail is False
    joined = " | ".join(log.errors)
    assert "Integrated Loudness" in joined
    assert "True Peak" in joined
    assert "Mono-check" in joined
    assert "Cauda silenciosa" in joined
    assert "SEAMLESS_LOOP" in joined

    bad_serial_tail = validate_social_audio(
        SocialAudioInput(
            target_artifact="jobs/ep_01/mix_tail.wav",
            integrated_lufs=-14.0,
            true_peak_dbtp=-1.5,
            tail_silence_ms=180.0,
            ending_strategy=EndingStrategy.SERIAL_CLIFFHANGER,
        )
    )
    assert bad_serial_tail.pass_fail is False
    assert "150ms" in bad_serial_tail.errors[0]


# ---------------------------------------------------------------------------
# 4. Linter de Prompt Visual
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_visual_prompt_linter_passes_clean_video_and_still_prompts() -> None:
    """Aceita prompt 3D estilizado por atributos com sufixo obrigatório para vídeo."""
    video_prompt = (
        "Stylized 3D cinematic kitchen at golden hour, warm key light, expressive eyes, "
        "single atomic pouring action into cast-iron pan, "
        f"{MANDATORY_VIDEO_PROMPT_SUFFIX}."
    )
    assert validate_visual_prompt(video_prompt, is_video=True).pass_fail is True

    still_prompt = "Stylized 3D cinematic kitchen empty set plate, warm golden hour lighting."
    assert validate_visual_prompt(still_prompt, is_video=False).pass_fail is True


@pytest.mark.unit
def test_visual_prompt_linter_blocks_missing_suffix_watermark_real_photo_and_ip() -> None:
    """Bloqueia ausência de sufixo em vídeo, remove_watermark, foto de pessoa real e estúdio IP."""
    missing_suffix = validate_visual_prompt(
        "Stylized 3D kitchen shot with warm light.", is_video=True
    )
    assert missing_suffix.pass_fail is False
    assert "sufixo obrigatório" in missing_suffix.errors[0]

    forbidden_watermark = validate_visual_prompt(
        f"Stylized 3D shot, use remove_watermark tool, {MANDATORY_VIDEO_PROMPT_SUFFIX}",
        is_video=True,
    )
    assert forbidden_watermark.pass_fail is False
    assert "watermark" in forbidden_watermark.errors[0].lower()

    forbidden_photo = validate_visual_prompt(
        f"Use foto de pessoa real como referência facial, {MANDATORY_VIDEO_PROMPT_SUFFIX}",
        is_video=True,
    )
    assert forbidden_photo.pass_fail is False
    assert "pessoas reais" in forbidden_photo.errors[0].lower()

    forbidden_studio = validate_visual_prompt(
        f"3D animation in Pixar style kitchen, {MANDATORY_VIDEO_PROMPT_SUFFIX}",
        is_video=True,
    )
    assert forbidden_studio.pass_fail is False
    assert "copyright" in forbidden_studio.errors[0].lower()
