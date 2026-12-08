"""Legendas Cinéticas `D-43B` (`.ass` em Safe Zone 9:16) e Cartão Final Animado 3–4s (`#36`).

Garante aderência determinística ao portão `G-03-R3`:
- 2 a 4 palavras por bloco com destaque palavra-a-palavra ativa;
- Posicionamento estrito na zona vertical Y 58%–74% dentro da interseção segura 9:16;
- Fonte aberta OFL configurável e contraste WCAG AA >= 4.5:1;
- Cartão final animado de 3–4s (push-in suave + CTA pulsante via FFmpeg ou exportador Remotion).
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Literal, Protocol

from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.domain.retention import count_ptbr_words
from src.engines.alignment import ForcedAlignmentArtifact, WordTimestamp
from src.validators.g03_checks import (
    CAPTION_BAND_Y_MAX_RATIO,
    CAPTION_BAND_Y_MIN_RATIO,
    CAPTION_MAX_WORDS,
    CAPTION_MIN_WORDS,
    SAFE_MARGIN_LEFT_PX,
    SAFE_MARGIN_RIGHT_PX,
    TARGET_HEIGHT_PX,
    TARGET_WIDTH_PX,
    WCAG_AA_MIN_CONTRAST,
    BoundingBox,
    CaptionBlockSpec,
    compute_wcag_contrast_ratio,
)


class CaptionStyleConfig(BaseModel):
    """Estilo de legendas cinéticas `D-43B` com trava WCAG AA e Safe Zone 9:16."""

    model_config = ConfigDict(extra="forbid")

    font_name: str = Field(default="DejaVu Sans", min_length=1)
    font_size: int = Field(default=56, ge=28, le=96)
    fg_hex: str = Field(default="#FFFFFF")
    highlight_hex: str = Field(default="#FFE600")
    bg_hex: str = Field(default="#111111")
    outline_px: int = Field(default=3, ge=1, le=8)
    words_per_block: int = Field(default=3, ge=CAPTION_MIN_WORDS, le=CAPTION_MAX_WORDS)
    play_res_x: int = Field(default=TARGET_WIDTH_PX)
    play_res_y: int = Field(default=TARGET_HEIGHT_PX)
    band_y_ratio: float = Field(default=0.66, ge=0.60, le=0.71)

    @model_validator(mode="after")
    def _validate_wcag_contrast(self) -> CaptionStyleConfig:
        fg_ratio = compute_wcag_contrast_ratio(self.fg_hex, self.bg_hex)
        if fg_ratio < WCAG_AA_MIN_CONTRAST:
            raise ValueError(
                f"Contraste fg/bg insuficiente ({fg_ratio:.2f}:1 < {WCAG_AA_MIN_CONTRAST:.1f}:1)."
            )
        hl_ratio = compute_wcag_contrast_ratio(self.highlight_hex, self.bg_hex)
        if hl_ratio < WCAG_AA_MIN_CONTRAST:
            raise ValueError(
                f"Contraste highlight/bg insuficiente "
                f"({hl_ratio:.2f}:1 < {WCAG_AA_MIN_CONTRAST:.1f}:1)."
            )
        return self

    def safe_caption_box(self) -> BoundingBox:
        """Retorna bounding box da legenda garantidamente dentro da Safe Zone e Y 58%–74%."""
        x_left = float(SAFE_MARGIN_LEFT_PX + 30)  # 90px (>= 60px)
        x_right = float(self.play_res_x - SAFE_MARGIN_RIGHT_PX - 30)  # 900px (<= 930px)
        width = x_right - x_left  # 810px

        band_min_px = self.play_res_y * CAPTION_BAND_Y_MIN_RATIO
        band_max_px = self.play_res_y * CAPTION_BAND_Y_MAX_RATIO
        height = 150.0
        center_y = self.play_res_y * self.band_y_ratio
        y_top = max(band_min_px + 6.0, min(center_y - height / 2.0, band_max_px - height - 6.0))
        return BoundingBox(x=x_left, y=round(y_top, 1), width=width, height=height)


class KineticCaptionBlock(BaseModel):
    """Bloco de 2–4 palavras sincronizado com timestamps `D-23`."""

    model_config = ConfigDict(extra="forbid")

    block_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(gt=0.0)
    words: list[WordTimestamp] = Field(min_length=1)
    box: BoundingBox
    fg_hex: str
    highlight_hex: str
    bg_hex: str
    contrast_ratio: float = Field(ge=WCAG_AA_MIN_CONTRAST, le=21.0)


class KineticCaptionsArtifact(BaseModel):
    """Artefato `D-43B` — Legendas cinéticas `.ass` prontas para queima e validação `G-03-R3`."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["D-43B"] = "D-43B"
    episode_id: str = Field(min_length=2)
    ass_path: str = Field(min_length=1)
    style: CaptionStyleConfig
    blocks: list[KineticCaptionBlock] = Field(min_length=1)

    def to_caption_block_specs(self) -> list[CaptionBlockSpec]:
        """Converte todos os blocos `D-43B` para `CaptionBlockSpec` do validador `G-03-R3`."""
        return [
            CaptionBlockSpec(
                block_id=block.block_id,
                text=block.text,
                box=block.box,
                contrast_ratio=block.contrast_ratio,
                fg_hex=block.fg_hex,
                bg_hex=block.bg_hex,
            )
            for block in self.blocks
        ]


def hex_to_ass_color(hex_color: str, *, alpha_hex: str = "00") -> str:
    """Converte `#RRGGBB` para formato ASS `&HAABBGGRR`."""
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Cor hexadecimal inválida: {hex_color!r}")
    rr, gg, bb = cleaned[0:2], cleaned[2:4], cleaned[4:6]
    return f"&H{alpha_hex.upper()}{bb.upper()}{gg.upper()}{rr.upper()}"


def format_ass_timestamp(seconds: float) -> str:
    """Formata tempo em segundos para `H:MM:SS.cs` padrão SubStation Alpha (.ass)."""
    clamped = max(0.0, seconds)
    total_cs = round(clamped * 100.0)
    cs = total_cs % 100
    total_sec = total_cs // 100
    sec = total_sec % 60
    total_min = total_sec // 60
    minutes = total_min % 60
    hours = total_min // 60
    return f"{hours}:{minutes:02d}:{sec:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def group_words_into_blocks(
    words: Sequence[WordTimestamp],
    *,
    words_per_block: int = 3,
) -> list[list[WordTimestamp]]:
    """Agrupa `WordTimestamp[]` em blocos de 2–4 palavras (evitando sobra de 1 palavra)."""
    if not words:
        raise ValueError("Lista de palavras vazia para geração de legendas cinéticas.")

    chunk_size = max(CAPTION_MIN_WORDS, min(CAPTION_MAX_WORDS, words_per_block))
    items = list(words)
    if len(items) < CAPTION_MIN_WORDS:
        return [items]

    groups: list[list[WordTimestamp]] = []
    idx = 0
    total = len(items)
    while idx < total:
        remaining = total - idx
        if remaining <= CAPTION_MAX_WORDS and remaining >= CAPTION_MIN_WORDS:
            groups.append(items[idx:])
            break
        if remaining == chunk_size + 1:
            # Ex.: restam 4 palavras com chunk_size=3 -> divide em 2 + 2; restam 5 com 4 -> 3 + 2
            first_part = max(CAPTION_MIN_WORDS, remaining - CAPTION_MIN_WORDS)
            if first_part > CAPTION_MAX_WORDS:
                first_part = CAPTION_MAX_WORDS
            groups.append(items[idx : idx + first_part])
            idx += first_part
            continue
        groups.append(items[idx : idx + chunk_size])
        idx += chunk_size

    # Salvaguarda final contra bloco unitário se sobrou por algum corte de pontuação
    if len(groups) >= 2 and len(groups[-1]) == 1:
        if len(groups[-2]) > CAPTION_MIN_WORDS:
            moved = groups[-2].pop()
            groups[-1].insert(0, moved)
        elif len(groups[-2]) + 1 <= CAPTION_MAX_WORDS:
            groups[-2].extend(groups.pop())
    return groups


def generate_kinetic_ass(
    alignment: ForcedAlignmentArtifact | Sequence[WordTimestamp],
    output_ass_path: Path,
    *,
    episode_id: str | None = None,
    style: CaptionStyleConfig | None = None,
) -> KineticCaptionsArtifact:
    """Gera arquivo `.ass` estilizado (`D-43B`) com destaque de palavra ativa na Safe Zone."""
    cfg = style if style is not None else CaptionStyleConfig()
    if isinstance(alignment, ForcedAlignmentArtifact):
        words = alignment.words
        resolved_ep_id = episode_id or alignment.episode_id
    else:
        words = list(alignment)
        resolved_ep_id = episode_id or "EP_DEFAULT"

    grouped = group_words_into_blocks(words, words_per_block=cfg.words_per_block)
    box = cfg.safe_caption_box()
    center_x = round(box.x + box.width / 2.0)
    center_y = round(box.y + box.height / 2.0)
    contrast_fg = round(compute_wcag_contrast_ratio(cfg.fg_hex, cfg.bg_hex), 2)
    contrast_hl = round(compute_wcag_contrast_ratio(cfg.highlight_hex, cfg.bg_hex), 2)
    min_contrast = min(contrast_fg, contrast_hl)

    primary_ass = hex_to_ass_color(cfg.fg_hex, alpha_hex="00")
    highlight_ass = hex_to_ass_color(cfg.highlight_hex, alpha_hex="00")
    # BorderStyle=3 usa OutlineColour como cor da caixa de fundo opaca (garante WCAG AA)
    box_bg_ass = hex_to_ass_color(cfg.bg_hex, alpha_hex="10")
    shadow_ass = hex_to_ass_color(cfg.bg_hex, alpha_hex="40")

    margin_l = int(box.x)
    margin_r = int(cfg.play_res_x - box.x2)
    margin_v = int(cfg.play_res_y - box.y2)

    header_lines = [
        "[Script Info]",
        f"Title: {resolved_ep_id} Kinetic Captions (D-43B)",
        "ScriptType: v4.00+",
        f"PlayResX: {cfg.play_res_x}",
        f"PlayResY: {cfg.play_res_y}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        (
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding"
        ),
        (
            f"Style: KineticSafe,{cfg.font_name},{cfg.font_size},"
            f"{primary_ass},{highlight_ass},{box_bg_ass},{shadow_ass},"
            f"-1,0,0,0,100,100,0,0,3,{cfg.outline_px},0,5,"
            f"{margin_l},{margin_r},{margin_v},1"
        ),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    hl_tag = f"{{\\c{highlight_ass}&\\fscx108\\fscy108}}"
    base_tag = f"{{\\c{primary_ass}&\\fscx100\\fscy100}}"
    pos_tag = f"{{\\an5\\pos({center_x},{center_y})}}"

    dialogue_lines: list[str] = []
    blocks: list[KineticCaptionBlock] = []

    for block_idx, word_group in enumerate(grouped, start=1):
        block_id = f"CAP-{block_idx:03d}"
        block_text = " ".join(w.word for w in word_group)
        if count_ptbr_words(block_text) < CAPTION_MIN_WORDS and len(words) >= CAPTION_MIN_WORDS:
            raise ValueError(f"Bloco {block_id} violou mínimo de palavras: {block_text!r}")

        blocks.append(
            KineticCaptionBlock(
                block_id=block_id,
                text=block_text,
                start_sec=word_group[0].start_sec,
                end_sec=word_group[-1].end_sec,
                words=word_group,
                box=box,
                fg_hex=cfg.fg_hex,
                highlight_hex=cfg.highlight_hex,
                bg_hex=cfg.bg_hex,
                contrast_ratio=min_contrast,
            )
        )

        # Emite eventos de destaque para cada palavra ativa dentro do bloco
        for active_idx, active_word in enumerate(word_group):
            ev_start = active_word.start_sec
            ev_end = (
                word_group[active_idx + 1].start_sec
                if active_idx + 1 < len(word_group)
                and word_group[active_idx + 1].start_sec > ev_start
                else active_word.end_sec
            )
            rendered_tokens: list[str] = []
            for tok_idx, tok in enumerate(word_group):
                safe_tok = _escape_ass_text(tok.word)
                if tok_idx == active_idx:
                    rendered_tokens.append(f"{hl_tag}{safe_tok}{base_tag}")
                else:
                    rendered_tokens.append(safe_tok)
            line_payload = f"{pos_tag}{' '.join(rendered_tokens)}"
            dialogue_lines.append(
                f"Dialogue: 0,{format_ass_timestamp(ev_start)},{format_ass_timestamp(ev_end)},"
                f"KineticSafe,,0,0,0,,{line_payload}"
            )

    output_ass_path.parent.mkdir(parents=True, exist_ok=True)
    output_ass_path.write_text("\n".join(header_lines + dialogue_lines) + "\n", encoding="utf-8")

    return KineticCaptionsArtifact(
        episode_id=resolved_ep_id,
        ass_path=str(output_ass_path),
        style=cfg,
        blocks=blocks,
    )


# ---------------------------------------------------------------------------
# Cartão Final Animado (3–4s, 1080x1920) — FFmpeg zoompan/overlay ou Remotion
# ---------------------------------------------------------------------------


class EndCardConfig(BaseModel):
    """Configuração do Cartão Final Animado de 3–4s (substitui tela estática de 6s)."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=2)
    title_text: str = Field(default="Continua no próximo episódio", min_length=3, max_length=90)
    cta_text: str = Field(default="SALVE & SIGA A SÉRIE", min_length=3, max_length=48)
    duration_sec: float = Field(default=3.5, ge=3.0, le=4.0)
    width: int = Field(default=TARGET_WIDTH_PX)
    height: int = Field(default=TARGET_HEIGHT_PX)
    fps: int = Field(default=30)
    bg_hex: str = Field(default="#1B130E")
    accent_hex: str = Field(default="#F59E0B")
    text_hex: str = Field(default="#FFFFFF")

    @model_validator(mode="after")
    def _validate_fps_and_contrast(self) -> EndCardConfig:
        if self.fps not in {24, 30}:
            raise ValueError(f"FPS inválido para cartão final: {self.fps} (permitido 24 ou 30).")
        if compute_wcag_contrast_ratio(self.text_hex, self.bg_hex) < WCAG_AA_MIN_CONTRAST:
            raise ValueError("Contraste insuficiente entre text_hex e bg_hex no cartão final.")
        return self


class EndCardRenderer(Protocol):
    """Contrato plugável (`FFmpegEndCardRenderer` ou `RemotionEndCardExporter`)."""

    def render(
        self,
        config: EndCardConfig,
        output_path: Path,
        *,
        cover_image_path: Path | None = None,
    ) -> Path: ...


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    raw = hex_color.strip().lstrip("#")
    return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    )
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _create_default_cover_image(config: EndCardConfig, cover_path: Path) -> Path:
    """Cria imagem-capa estilizada `1080x1920` dentro da Safe Zone quando nenhuma capa existe."""
    bg_rgb = _hex_to_rgb(config.bg_hex)
    accent_rgb = _hex_to_rgb(config.accent_hex)
    img = Image.new("RGB", (config.width, config.height), color=bg_rgb)
    draw = ImageDraw.Draw(img)

    # Gradiente quente estilizado no centro (golden hour)
    for y in range(config.height):
        ratio = abs((y / float(config.height)) - 0.45)
        boost = max(0.0, 1.0 - ratio * 2.2)
        r = min(255, int(bg_rgb[0] + accent_rgb[0] * 0.28 * boost))
        g = min(255, int(bg_rgb[1] + accent_rgb[1] * 0.22 * boost))
        b = min(255, int(bg_rgb[2] + accent_rgb[2] * 0.14 * boost))
        draw.line([(0, y), (config.width, y)], fill=(r, g, b))

    # Moldura editorial dentro da Safe Zone (x: 90..900, y: 340..1080)
    draw.rounded_rectangle(
        [(110, 360), (880, 1020)],
        radius=36,
        fill=(32, 22, 16),
        outline=accent_rgb,
        width=6,
    )
    title_font = _load_font(54)
    draw.multiline_text(
        (495, 690),
        config.title_text,
        fill=_hex_to_rgb(config.text_hex),
        font=title_font,
        anchor="mm",
        align="center",
    )
    cover_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(cover_path, format="PNG")
    return cover_path


def _create_cta_overlay_rgba(config: EndCardConfig, cta_path: Path) -> Path:
    """Cria badge RGBA do CTA para sobreposição pulsante dentro da Safe Zone."""
    badge_w, badge_h = 740, 140
    img = Image.new("RGBA", (badge_w, badge_h), color=(0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    accent_rgb = _hex_to_rgb(config.accent_hex)
    draw.rounded_rectangle(
        [(8, 8), (badge_w - 8, badge_h - 8)],
        radius=44,
        fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 245),
        outline=(255, 255, 255, 255),
        width=5,
    )
    font = _load_font(44)
    draw.text(
        (badge_w // 2, badge_h // 2),
        config.cta_text,
        fill=(18, 14, 12, 255),
        font=font,
        anchor="mm",
    )
    cta_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(cta_path, format="PNG")
    return cta_path


class FFmpegEndCardRenderer:
    """Renderiza Cartão Final Animado (3–4s) com push-in `zoompan` + CTA pulsante via FFmpeg."""

    def render(
        self,
        config: EndCardConfig,
        output_path: Path,
        *,
        cover_image_path: Path | None = None,
    ) -> Path:
        """Gera clipe `1080x1920`, `h264 (yuv420p)`, `+faststart` com push-in e CTA pulsante."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        work_dir = output_path.parent / f".endcard_tmp_{config.episode_id}"
        work_dir.mkdir(parents=True, exist_ok=True)

        cover_src = (
            cover_image_path
            if cover_image_path is not None and cover_image_path.is_file()
            else _create_default_cover_image(config, work_dir / "cover_base.png")
        )
        cta_png = _create_cta_overlay_rgba(config, work_dir / "cta_badge.png")

        total_frames = max(1, round(config.duration_sec * config.fps))
        # Posição CTA dentro da Safe Zone horizontal [60..930] e vertical [1150..1380]
        cta_x = 125  # 125 + 740 = 865 <= 930
        cta_base_y = 1200  # 1200 + 140 = 1340 <= 1420

        up_w = int(config.width * 1.25)
        up_h = int(config.height * 1.25)
        filter_complex = (
            f"[0:v]scale={up_w}:{up_h}:force_original_aspect_ratio=increase,"
            f"crop={up_w}:{up_h},"
            f"zoompan=z='min(zoom+0.0014,1.12)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={total_frames}:s={config.width}x{config.height}:fps={config.fps}[bg];"
            f"[1:v]format=rgba[cta];"
            f"[bg][cta]overlay=x={cta_x}:y='{cta_base_y}+round(10*sin(2*PI*t*1.6))':"
            f"shortest=1,format=yuv420p[vout]"
        )

        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(cover_src),
            "-loop",
            "1",
            "-i",
            str(cta_png),
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=channel_layout=stereo:sample_rate=48000:duration={config.duration_sec:.3f}",
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "2:a",
            "-t",
            f"{config.duration_sec:.3f}",
            "-r",
            str(config.fps),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
        from src.engines.concurrency import acquire_heavy_job_slot, get_ffmpeg_timeout_sec

        with acquire_heavy_job_slot("ffmpeg_endcard"):
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=False,
                timeout=get_ffmpeg_timeout_sec(),
            )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Falha ao renderizar Cartão Final Animado via FFmpeg: {proc.stderr[-600:]}"
            )
        return output_path


class RemotionEndCardExporter:
    """Exportador Remotion plugável (`#36`) com props JSON + render CLI ou fallback FFmpeg."""

    def __init__(
        self,
        *,
        remotion_project_dir: Path | None = None,
        composition_id: str = "ReelEndCard",
        fallback_renderer: EndCardRenderer | None = None,
    ) -> None:
        self.remotion_project_dir = remotion_project_dir
        self.composition_id = composition_id
        self.fallback_renderer = fallback_renderer or FFmpegEndCardRenderer()

    def export_props(
        self,
        config: EndCardConfig,
        props_path: Path,
        *,
        cover_image_path: Path | None = None,
    ) -> Path:
        """Grava manifesto JSON de input props consumível por `npx remotion render`."""
        payload = {
            "compositionId": self.composition_id,
            "episodeId": config.episode_id,
            "titleText": config.title_text,
            "ctaText": config.cta_text,
            "durationInFrames": round(config.duration_sec * config.fps),
            "fps": config.fps,
            "width": config.width,
            "height": config.height,
            "coverImagePath": str(cover_image_path) if cover_image_path else None,
            "colors": {
                "background": config.bg_hex,
                "accent": config.accent_hex,
                "text": config.text_hex,
            },
        }
        props_path.parent.mkdir(parents=True, exist_ok=True)
        props_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return props_path

    def render(
        self,
        config: EndCardConfig,
        output_path: Path,
        *,
        cover_image_path: Path | None = None,
    ) -> Path:
        """Exporta props Remotion e renderiza via `npx remotion render` ou fallback FFmpeg."""
        props_path = output_path.with_suffix(".remotion_props.json")
        self.export_props(config, props_path, cover_image_path=cover_image_path)

        if self.remotion_project_dir is not None and (
            self.remotion_project_dir / "package.json"
        ).is_file():
            from src.engines.concurrency import acquire_heavy_job_slot, get_ffmpeg_timeout_sec

            cmd = [
                "npx",
                "remotion",
                "render",
                self.composition_id,
                str(output_path),
                "--props",
                str(props_path),
            ]
            with acquire_heavy_job_slot("remotion_endcard"):
                proc = subprocess.run(
                    cmd,
                    cwd=str(self.remotion_project_dir),
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=get_ffmpeg_timeout_sec(),
                )
            if proc.returncode == 0 and output_path.is_file():
                return output_path

        return self.fallback_renderer.render(
            config,
            output_path,
            cover_image_path=cover_image_path,
        )
