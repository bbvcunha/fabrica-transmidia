"""Validadores determinísticos zero-LLM (`G-03`) para cânone, 9:16, áudio social e prompts."""

from __future__ import annotations

import re
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.domain.canon import CanonStateLedger
from src.domain.enums import BeatComponent, EndingStrategy, PacingMode
from src.domain.governance import TechnicalControlLog
from src.domain.retention import RetentionBlueprint, count_ptbr_words

# Constantes canônicas G-03-R3 (Doc 08 Seção 4)
TARGET_WIDTH_PX = 1080
TARGET_HEIGHT_PX = 1920
ALLOWED_CODECS = frozenset({"h264"})
ALLOWED_PIX_FMTS = frozenset({"yuv420p"})
ALLOWED_FPS = frozenset({24, 30})
SAFE_MARGIN_TOP_PX = 250
SAFE_MARGIN_BOTTOM_PX = 420
SAFE_MARGIN_RIGHT_PX = 150
SAFE_MARGIN_LEFT_PX = 60
CAPTION_BAND_Y_MIN_RATIO = 0.58
CAPTION_BAND_Y_MAX_RATIO = 0.74
CAPTION_MIN_WORDS = 2
CAPTION_MAX_WORDS = 4
WCAG_AA_MIN_CONTRAST = 4.5

# Constantes canônicas G-03-R4 (Doc 08 Seção 4)
TARGET_LUFS = -14.0
LUFS_TOLERANCE = 1.0
MAX_TRUE_PEAK_DBTP = -1.0
MIN_MONO_VOCAL_CORRELATION = 0.5
MAX_TAIL_SILENCE_DEFAULT_MS = 150.0
MAX_TAIL_SILENCE_LOOP_MS = 80.0

# Regras de prompt visual (Doc 09 Seção 3 & AGENTS.md Seção 3)
MANDATORY_VIDEO_PROMPT_SUFFIX = (
    "no on-screen text, no subtitles, no watermark, no dialogue; natural ambient sound only"
)

_HEX_COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")

_FORBIDDEN_WATERMARK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bremove_watermark\b"),
    re.compile(r"\b(remove|strip|erase|clean|delete|remover|apagar|tirar)\s+(the\s+|a\s+)?(watermark|marca\s+d'?agua|synthid|c2pa)\b"),
    re.compile(r"\b(sem|no)\s+(synthid|c2pa)\b"),
)

_FORBIDDEN_REAL_PERSON_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bfotos?\s+(de\s+)?pessoas?\s+rea(l|is)\b"),
    re.compile(r"\bfoto\s+real\b"),
    re.compile(r"\breal\s+person\s+photo(graph)?\b"),
    re.compile(r"\bphoto(graph)?\s+of\s+(a\s+)?real\s+person\b"),
    re.compile(r"\b(face[\s-]?swap|deepfake|arcface)\b"),
)

_FORBIDDEN_COPYRIGHT_STUDIO_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bpixar\b"),
    re.compile(r"\bdisney\b"),
    re.compile(r"\bdreamworks\b"),
    re.compile(r"\billumination\b"),
    re.compile(r"\bstudio\s+ghibli\b"),
)


def _normalize_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.strip().lower())
    without_accents = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", without_accents)


def compute_wcag_contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """Calcula razão de contraste WCAG 2.1 (1.0 a 21.0) entre duas cores hexadecimais `#RRGGBB`."""

    def _channel_lum(hex_pair: str) -> float:
        srgb = int(hex_pair, 16) / 255.0
        if srgb <= 0.03928:
            return srgb / 12.92
        return float(((srgb + 0.055) / 1.055) ** 2.4)

    def _relative_luminance(color: str) -> float:
        match = _HEX_COLOR_RE.match(color.strip())
        if not match:
            raise ValueError(f"Cor hexadecimal inválida: {color!r}. Esperado '#RRGGBB'.")
        raw = match.group(1)
        r = _channel_lum(raw[0:2])
        g = _channel_lum(raw[2:4])
        b = _channel_lum(raw[4:6])
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    l1 = _relative_luminance(fg_hex)
    l2 = _relative_luminance(bg_hex)
    lighter = max(l1, l2)
    darker = min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


class BoundingBox(BaseModel):
    """Retângulo em pixels sobre o frame `1080x1920`."""

    model_config = ConfigDict(extra="forbid")

    x: float = Field(ge=0.0)
    y: float = Field(ge=0.0)
    width: float = Field(gt=0.0)
    height: float = Field(gt=0.0)

    @property
    def x2(self) -> float:
        return self.x + self.width

    @property
    def y2(self) -> float:
        return self.y + self.height

    def overlaps(self, other: BoundingBox) -> bool:
        """Retorna True se houver interseção de área estritamente positiva com `other`."""
        return (
            self.x < other.x2
            and self.x2 > other.x
            and self.y < other.y2
            and self.y2 > other.y
        )


class CaptionBlockSpec(BaseModel):
    """Bloco de legenda cinética (`D-43B`) para validação determinística `G-03-R3`."""

    model_config = ConfigDict(extra="forbid")

    block_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    box: BoundingBox
    contrast_ratio: float | None = Field(default=None, ge=1.0, le=21.0)
    fg_hex: str | None = None
    bg_hex: str | None = None

    @model_validator(mode="after")
    def _validate_contrast_source(self) -> CaptionBlockSpec:
        has_colors = self.fg_hex is not None and self.bg_hex is not None
        if self.contrast_ratio is None and not has_colors:
            raise ValueError(
                f"Bloco {self.block_id}: informe 'contrast_ratio' ou o par ('fg_hex', 'bg_hex')."
            )
        return self

    def resolved_contrast_ratio(self) -> float:
        """Retorna razão de contraste WCAG (explícita ou calculada via hex)."""
        if self.contrast_ratio is not None:
            return self.contrast_ratio
        assert self.fg_hex is not None and self.bg_hex is not None
        return compute_wcag_contrast_ratio(self.fg_hex, self.bg_hex)


class VideoSafeZoneInput(BaseModel):
    """Metadados técnicos de vídeo/legendas extraídos por `FFprobe`/`OpenCV` para `G-03-R3`."""

    model_config = ConfigDict(extra="forbid")

    target_artifact: str = Field(min_length=1)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    codec: str = Field(min_length=1)
    pix_fmt: str = Field(min_length=1)
    fps: float = Field(gt=0.0)
    faststart: bool
    subject_boxes: list[BoundingBox] = Field(default_factory=list)
    face_boxes: list[BoundingBox] = Field(default_factory=list)
    caption_blocks: list[CaptionBlockSpec] = Field(default_factory=list)


class SocialAudioInput(BaseModel):
    """Medições determinísticas de áudio (`FFmpeg ebur128` + `silencedetect`) para `G-03-R4`."""

    model_config = ConfigDict(extra="forbid")

    target_artifact: str = Field(min_length=1)
    integrated_lufs: float
    true_peak_dbtp: float
    mono_vocal_correlation: float = Field(default=0.95, ge=-1.0, le=1.0)
    tail_silence_ms: float = Field(ge=0.0)
    ending_strategy: EndingStrategy = EndingStrategy.SERIAL_CLIFFHANGER
    loop_seam_click_detected: bool = False


def validate_canon_referential_integrity(
    blueprint: RetentionBlueprint,
    canon: CanonStateLedger,
) -> TechnicalControlLog:
    """Valida que 100% dos `canon_refs` em `D-53B` (e RTM) existem em `D-09`."""
    valid_refs = canon.all_canon_refs()
    referenced_top = set(blueprint.canon_refs)
    referenced_rtm = {ref for item in blueprint.rtm_traceability for ref in item.canon_refs}
    all_referenced = referenced_top | referenced_rtm

    missing = sorted(all_referenced - valid_refs)
    errors = [
        f"Referência canônica ausente em D-09 ({canon.program_id}): {ref}" for ref in missing
    ]

    return TechnicalControlLog(
        check_id="G-03-CANON-REF",
        validator_tool="src.validators.g03_checks.validate_canon_referential_integrity",
        target_artifact=f"{blueprint.artifact_id}->{canon.program_id}",
        pass_fail=not errors,
        metrics={
            "total_blueprint_refs": len(all_referenced),
            "valid_canon_refs_count": len(valid_refs),
            "missing_refs_count": len(missing),
        },
        errors=errors,
    )


def _check_box_safe_margins(label: str, box: BoundingBox, width: int, height: int) -> list[str]:
    issues: list[str] = []
    if box.y < SAFE_MARGIN_TOP_PX:
        issues.append(f"{label}: margem superior violada (y={box.y:.1f} < {SAFE_MARGIN_TOP_PX}px).")
    max_y2 = height - SAFE_MARGIN_BOTTOM_PX
    if box.y2 > max_y2:
        issues.append(
            f"{label}: margem inferior violada (y2={box.y2:.1f} > {max_y2}px; "
            f"base exige >= {SAFE_MARGIN_BOTTOM_PX}px)."
        )
    if box.x < SAFE_MARGIN_LEFT_PX:
        issues.append(
            f"{label}: margem esquerda violada (x={box.x:.1f} < {SAFE_MARGIN_LEFT_PX}px)."
        )
    max_x2 = width - SAFE_MARGIN_RIGHT_PX
    if box.x2 > max_x2:
        issues.append(
            f"{label}: margem direita violada (x2={box.x2:.1f} > {max_x2}px; "
            f"direita exige >= {SAFE_MARGIN_RIGHT_PX}px)."
        )
    return issues


def validate_safe_zone_9x16(spec: VideoSafeZoneInput) -> TechnicalControlLog:
    """Validador determinístico `G-03-R3` (9:16, codec, fps, faststart, Safe Zone e legendas)."""
    errors: list[str] = []

    if spec.width != TARGET_WIDTH_PX or spec.height != TARGET_HEIGHT_PX:
        errors.append(
            f"Resolução inválida: {spec.width}x{spec.height} "
            f"(exigido {TARGET_WIDTH_PX}x{TARGET_HEIGHT_PX})."
        )
    if spec.codec.lower() not in ALLOWED_CODECS:
        errors.append(f"Codec inválido: {spec.codec!r} (exigido h264).")
    if spec.pix_fmt.lower() not in ALLOWED_PIX_FMTS:
        errors.append(f"Pixel format inválido: {spec.pix_fmt!r} (exigido yuv420p).")
    if not any(abs(spec.fps - allowed) < 1e-3 for allowed in ALLOWED_FPS):
        errors.append(f"FPS inválido: {spec.fps} (permitidos: 24 ou 30).")
    if not spec.faststart:
        errors.append("Flag -movflags +faststart ausente no container MP4.")

    for idx, subject_box in enumerate(spec.subject_boxes):
        errors.extend(
            _check_box_safe_margins(f"subject[{idx}]", subject_box, spec.width, spec.height)
        )

    y_band_min = spec.height * CAPTION_BAND_Y_MIN_RATIO
    y_band_max = spec.height * CAPTION_BAND_Y_MAX_RATIO
    min_contrast_seen: float | None = None

    for block in spec.caption_blocks:
        label = f"caption[{block.block_id}]"
        errors.extend(_check_box_safe_margins(label, block.box, spec.width, spec.height))

        if block.box.y < y_band_min or block.box.y2 > y_band_max:
            errors.append(
                f"{label}: fora da zona vertical Y 58%-74% "
                f"([{y_band_min:.1f}, {y_band_max:.1f}]px; "
                f"recebido [{block.box.y:.1f}, {block.box.y2:.1f}]px)."
            )

        words = count_ptbr_words(block.text)
        if not (CAPTION_MIN_WORDS <= words <= CAPTION_MAX_WORDS):
            errors.append(
                f"{label}: contagem de palavras ({words}) fora do intervalo "
                f"{CAPTION_MIN_WORDS}-{CAPTION_MAX_WORDS} palavras/bloco."
            )

        for face_idx, face_box in enumerate(spec.face_boxes):
            if block.box.overlaps(face_box):
                errors.append(f"{label}: sobreposição detectada com face[{face_idx}].")

        contrast = block.resolved_contrast_ratio()
        if min_contrast_seen is None or contrast < min_contrast_seen:
            min_contrast_seen = contrast
        if contrast < WCAG_AA_MIN_CONTRAST:
            errors.append(
                f"{label}: contraste WCAG AA insuficiente ({contrast:.2f}:1 < "
                f"{WCAG_AA_MIN_CONTRAST:.1f}:1)."
            )

    return TechnicalControlLog(
        check_id="G-03-R3",
        validator_tool="src.validators.g03_checks.validate_safe_zone_9x16",
        target_artifact=spec.target_artifact,
        pass_fail=not errors,
        metrics={
            "resolution": f"{spec.width}x{spec.height}",
            "codec": spec.codec.lower(),
            "pix_fmt": spec.pix_fmt.lower(),
            "fps": spec.fps,
            "faststart": spec.faststart,
            "captions_checked": len(spec.caption_blocks),
            "min_wcag_contrast": round(min_contrast_seen, 2)
            if min_contrast_seen is not None
            else None,
        },
        errors=errors,
    )


def validate_social_audio(spec: SocialAudioInput) -> TechnicalControlLog:
    """Validador determinístico `G-03-R4` (Loudness -14 LUFS, True Peak, mono-check e cauda)."""
    errors: list[str] = []

    lufs_min = TARGET_LUFS - LUFS_TOLERANCE
    lufs_max = TARGET_LUFS + LUFS_TOLERANCE
    if not (lufs_min <= spec.integrated_lufs <= lufs_max):
        errors.append(
            f"Integrated Loudness ({spec.integrated_lufs:.2f} LUFS) fora da janela "
            f"[{lufs_min:.1f}, {lufs_max:.1f}] LUFS."
        )

    if spec.true_peak_dbtp > MAX_TRUE_PEAK_DBTP:
        errors.append(
            f"True Peak ({spec.true_peak_dbtp:.2f} dBTP) excede limite máximo "
            f"{MAX_TRUE_PEAK_DBTP:.1f} dBTP."
        )

    if spec.mono_vocal_correlation < MIN_MONO_VOCAL_CORRELATION:
        errors.append(
            f"Mono-check vocal reprovado (correlação {spec.mono_vocal_correlation:.2f} < "
            f"{MIN_MONO_VOCAL_CORRELATION:.2f}; risco de cancelamento em smartphone)."
        )

    max_tail_ms = (
        MAX_TAIL_SILENCE_LOOP_MS
        if spec.ending_strategy is EndingStrategy.SEAMLESS_LOOP
        else MAX_TAIL_SILENCE_DEFAULT_MS
    )
    if spec.tail_silence_ms > max_tail_ms:
        errors.append(
            f"Cauda silenciosa ({spec.tail_silence_ms:.1f}ms) excede limite "
            f"{max_tail_ms:.0f}ms para {spec.ending_strategy.value}."
        )

    if spec.ending_strategy is EndingStrategy.SEAMLESS_LOOP and spec.loop_seam_click_detected:
        errors.append("Estalo/descontinuidade detectada na emenda de SEAMLESS_LOOP.")

    return TechnicalControlLog(
        check_id="G-03-R4",
        validator_tool="src.validators.g03_checks.validate_social_audio",
        target_artifact=spec.target_artifact,
        pass_fail=not errors,
        metrics={
            "integrated_lufs": spec.integrated_lufs,
            "true_peak_dbtp": spec.true_peak_dbtp,
            "mono_vocal_correlation": spec.mono_vocal_correlation,
            "tail_silence_ms": spec.tail_silence_ms,
            "max_tail_silence_ms": max_tail_ms,
            "ending_strategy": spec.ending_strategy.value,
        },
        errors=errors,
    )


def validate_visual_prompt(
    prompt: str,
    *,
    is_video: bool = True,
    target_artifact: str = "visual_prompt",
) -> TechnicalControlLog:
    """Linter determinístico de prompt visual (sufixo obrigatório, zero foto real / watermark)."""
    errors: list[str] = []
    normalized = _normalize_text(prompt)

    if not normalized:
        errors.append("Prompt visual não pode ser vazio.")
    else:
        if is_video and MANDATORY_VIDEO_PROMPT_SUFFIX not in normalized:
            errors.append(
                "Prompt de vídeo exige o sufixo obrigatório: "
                f"{MANDATORY_VIDEO_PROMPT_SUFFIX!r}."
            )

        for pattern in _FORBIDDEN_WATERMARK_PATTERNS:
            if pattern.search(normalized):
                errors.append(
                    "Proibido instruir remoção de watermark / SynthID / C2PA (AGENTS.md Seção 3)."
                )
                break

        for pattern in _FORBIDDEN_REAL_PERSON_PATTERNS:
            if pattern.search(normalized):
                errors.append(
                    "Proibido referenciar fotos de pessoas reais ou face-swap/ArcFace "
                    "(usar apenas folhas 3D estilizadas originais)."
                )
                break

        for pattern in _FORBIDDEN_COPYRIGHT_STUDIO_PATTERNS:
            match = pattern.search(normalized)
            if match:
                errors.append(
                    f"Proibido citar estúdio protegido por copyright ({match.group(0)!r}); "
                    "descreva a estética apenas por atributos observáveis."
                )
                break

    return TechnicalControlLog(
        check_id="G-03-PROMPT-LINT",
        validator_tool="src.validators.g03_checks.validate_visual_prompt",
        target_artifact=target_artifact,
        pass_fail=not errors,
        metrics={
            "is_video": is_video,
            "prompt_length": len(prompt.strip()),
            "has_mandatory_suffix": MANDATORY_VIDEO_PROMPT_SUFFIX in normalized,
        },
        errors=errors,
    )


MAX_VISUAL_STATE_WINDOW_SEC = 4.0


class PacingShotInput(BaseModel):
    """Plano do storyboard/animatic avaliado no portão `G-01-R2` (Doc 08 Seção 4)."""

    model_config = ConfigDict(extra="forbid")

    shot_id: str = Field(min_length=2)
    duration_sec: float = Field(gt=0.0)
    component: BeatComponent
    pacing_mode: PacingMode = PacingMode.HIGH_ENERGY
    max_unchanged_visual_window_sec: float | None = Field(default=None, gt=0.0)
    keyframe_approved: bool = True


class PacingGateInput(BaseModel):
    """Entrada determinística de timeline e keyframes para `validate_pacing_g01_r2`."""

    model_config = ConfigDict(extra="forbid")

    target_artifact: str = Field(default="D-11/D-13", min_length=1)
    frame_zero_has_visible_action: bool = True
    frame_zero_is_black_or_fade_in: bool = False
    mute_test_first_5s_legible: bool = True
    shots: list[PacingShotInput] = Field(min_length=1)


def validate_pacing_g01_r2(spec: PacingGateInput) -> TechnicalControlLog:
    """Validador determinístico `G-01-R2` (Frame 0, janelas <= 4.0s, Mute-Test e Keyframes)."""
    errors: list[str] = []

    if spec.frame_zero_is_black_or_fade_in or not spec.frame_zero_has_visible_action:
        errors.append(
            "Frame 0 inválido: proibido fade-in preto ou ausência de sujeito/ação visível."
        )

    if not spec.mute_test_first_5s_legible:
        errors.append("Mute-Test reprovado: 5s iniciais sem legibilidade narrativa no mudo.")

    unapproved_shots: list[str] = []
    max_window_observed = 0.0

    for shot in spec.shots:
        window = (
            shot.max_unchanged_visual_window_sec
            if shot.max_unchanged_visual_window_sec is not None
            else shot.duration_sec
        )
        if window > max_window_observed:
            max_window_observed = window

        allows_breathing_room = (
            shot.component is BeatComponent.PAYOFF
            and shot.pacing_mode is PacingMode.BREATHING_ROOM
        )
        if window > MAX_VISUAL_STATE_WINDOW_SEC and not allows_breathing_room:
            errors.append(
                f"Plano {shot.shot_id}: janela sem mudança visual ({window:.2f}s) excede "
                f"{MAX_VISUAL_STATE_WINDOW_SEC:.1f}s fora de BREATHING_ROOM no PAYOFF."
            )

        if not shot.keyframe_approved:
            unapproved_shots.append(shot.shot_id)

    if unapproved_shots:
        errors.append(
            f"Keyframes não aprovados antes de M4: {sorted(unapproved_shots)}."
        )

    return TechnicalControlLog(
        check_id="G-01-R2",
        validator_tool="src.validators.g03_checks.validate_pacing_g01_r2",
        target_artifact=spec.target_artifact,
        pass_fail=not errors,
        metrics={
            "shots_count": len(spec.shots),
            "unapproved_keyframes": len(unapproved_shots),
            "max_visual_window_sec": round(max_window_observed, 2),
            "frame_zero_valid": (
                spec.frame_zero_has_visible_action and not spec.frame_zero_is_black_or_fade_in
            ),
            "mute_test_first_5s_legible": spec.mute_test_first_5s_legible,
        },
        errors=errors,
    )

