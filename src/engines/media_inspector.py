"""Inspetores reais de mídia (`FFprobe`, `ebur128`/`silencedetect`/`blackdetect`, `OpenCV`).

Extrai métricas determinísticas reais de arquivos WAV/MP4 em disco e produz diretamente:
- `VideoSafeZoneInput` para `validate_safe_zone_9x16` (`G-03-R3`);
- `SocialAudioInput` para `validate_social_audio` (`G-03-R4`);
- `VideoAnomalyReport` para detecção de quadros pretos ou congelados (`blackdetect`/`freezedetect`).
"""

from __future__ import annotations

import importlib
import json
import math
import re
import struct
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums import EndingStrategy
from src.validators.g03_checks import (
    BoundingBox,
    CaptionBlockSpec,
    SocialAudioInput,
    VideoSafeZoneInput,
)

_EBUR128_INTEGRATED_RE = re.compile(r"^\s*I:\s*([+-]?\d+(?:\.\d+)?)\s*LUFS", re.MULTILINE)
_EBUR128_TRUE_PEAK_RE = re.compile(r"^\s*Peak:\s*([+-]?\d+(?:\.\d+)?)\s*dBFS", re.MULTILINE)
_SILENCE_START_RE = re.compile(r"silence_start:\s*([0-9]+(?:\.[0-9]+)?)")
_SILENCE_END_RE = re.compile(
    r"silence_end:\s*([0-9]+(?:\.[0-9]+)?)\s*\|\s*silence_duration:\s*([0-9]+(?:\.[0-9]+)?)"
)
_BLACK_EVENT_RE = re.compile(
    r"black_start:([0-9.]+)\s+black_end:([0-9.]+)\s+black_duration:([0-9.]+)"
)
_FREEZE_START_RE = re.compile(r"lavfi\.freezedetect\.freeze_start:\s*([0-9.]+)")
_FREEZE_DURATION_RE = re.compile(r"lavfi\.freezedetect\.freeze_duration:\s*([0-9.]+)")
_MAX_VOLUME_RE = re.compile(r"max_volume:\s*([+-]?\d+(?:\.\d+)?)\s*dB", re.IGNORECASE)
_MEAN_VOLUME_RE = re.compile(r"mean_volume:\s*([+-]?\d+(?:\.\d+)?)\s*dB", re.IGNORECASE)


class VideoProbeInfo(BaseModel):
    """Metadados reais de container e streams extraídos via `ffprobe` + inspeção binária MP4."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    codec: str = Field(min_length=1)
    pix_fmt: str = Field(min_length=1)
    fps: float = Field(gt=0.0)
    duration_sec: float = Field(gt=0.0)
    faststart: bool
    audio_codec: str | None = None
    audio_sample_rate: int | None = None
    audio_channels: int | None = None


class AnomalyInterval(BaseModel):
    """Intervalo temporal detectado por `blackdetect` ou `freezedetect`."""

    model_config = ConfigDict(extra="forbid")

    start_sec: float = Field(ge=0.0)
    duration_sec: float = Field(ge=0.0)


class VideoAnomalyReport(BaseModel):
    """Relatório determinístico de quadros pretos e congelamentos (`FFmpeg` filters)."""

    model_config = ConfigDict(extra="forbid")

    target_artifact: str = Field(min_length=1)
    black_intervals: list[AnomalyInterval] = Field(default_factory=list)
    freeze_intervals: list[AnomalyInterval] = Field(default_factory=list)

    @property
    def has_anomalies(self) -> bool:
        return bool(self.black_intervals or self.freeze_intervals)


def _parse_fps_fraction(raw_rate: str | None) -> float:
    if not raw_rate or raw_rate == "0/0":
        return 0.0
    if "/" in raw_rate:
        num_s, den_s = raw_rate.split("/", 1)
        den = float(den_s)
        return round(float(num_s) / den, 3) if den > 0 else 0.0
    return round(float(raw_rate), 3)


def check_mp4_faststart(media_path: Path) -> bool:
    """Inspeciona boxes ISO BMFF do MP4 e confirma se o átomo `moov` precede `mdat`."""
    if not media_path.is_file():
        return False
    file_size = media_path.stat().st_size
    if file_size < 16:
        return False

    moov_offset: int | None = None
    mdat_offset: int | None = None

    with media_path.open("rb") as fh:
        offset = 0
        while offset + 8 <= file_size:
            fh.seek(offset)
            header = fh.read(8)
            if len(header) < 8:
                break
            box_size, box_type_bytes = struct.unpack(">I4s", header)
            box_type = box_type_bytes.decode("latin-1", errors="ignore")
            if box_type == "moov" and moov_offset is None:
                moov_offset = offset
            elif box_type == "mdat" and mdat_offset is None:
                mdat_offset = offset

            if moov_offset is not None and mdat_offset is not None:
                break

            if box_size == 1:
                ext = fh.read(8)
                if len(ext) < 8:
                    break
                box_size = struct.unpack(">Q", ext)[0]
                if box_size < 16:
                    break
            elif box_size == 0 or box_size < 8:
                break
            offset += box_size

    return moov_offset is not None and (mdat_offset is None or moov_offset < mdat_offset)


def inspect_video_stream(media_path: Path) -> VideoProbeInfo:
    """Executa `ffprobe` e inspeção binária `+faststart` retornando `VideoProbeInfo`."""
    if not media_path.is_file():
        raise FileNotFoundError(f"Arquivo de vídeo não encontrado: {media_path}")

    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(media_path),
    ]
    from src.engines.concurrency import get_ffprobe_timeout_sec

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=False,
        timeout=get_ffprobe_timeout_sec(),
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe falhou para {media_path}: {proc.stderr[-500:]}")

    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    fmt = data.get("format", {})

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video_stream is None:
        raise ValueError(f"Nenhum stream de vídeo encontrado em {media_path}.")
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    fps = _parse_fps_fraction(video_stream.get("avg_frame_rate"))
    if fps <= 0.0:
        fps = _parse_fps_fraction(video_stream.get("r_frame_rate"))
    duration = float(video_stream.get("duration") or fmt.get("duration") or 0.0)
    if duration <= 0.0:
        raise ValueError(f"Duração inválida para {media_path}: {duration}")

    faststart = (
        check_mp4_faststart(media_path)
        if media_path.suffix.lower() in {".mp4", ".m4v", ".mov"}
        else False
    )

    return VideoProbeInfo(
        path=str(media_path),
        width=int(video_stream["width"]),
        height=int(video_stream["height"]),
        codec=str(video_stream.get("codec_name", "")),
        pix_fmt=str(video_stream.get("pix_fmt", "")),
        fps=fps,
        duration_sec=round(duration, 4),
        faststart=faststart,
        audio_codec=str(audio_stream["codec_name"]) if audio_stream else None,
        audio_sample_rate=(
            int(audio_stream["sample_rate"])
            if audio_stream and audio_stream.get("sample_rate")
            else None
        ),
        audio_channels=(
            int(audio_stream["channels"])
            if audio_stream and audio_stream.get("channels") is not None
            else None
        ),
    )


def probe_media_duration_sec(media_path: Path) -> float:
    """Retorna duração total em segundos via `ffprobe` para vídeo ou áudio."""
    from src.engines.concurrency import get_ffprobe_timeout_sec

    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        str(media_path),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=False,
        timeout=get_ffprobe_timeout_sec(),
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe falhou para {media_path}: {proc.stderr[-500:]}")
    data = json.loads(proc.stdout)
    duration = float(data.get("format", {}).get("duration") or 0.0)
    if duration <= 0.0:
        raise ValueError(f"Duração inválida para {media_path}: {duration}")
    return round(duration, 4)


def detect_black_and_freeze(
    video_path: Path,
    *,
    black_min_duration_sec: float = 0.25,
    freeze_min_duration_sec: float = 1.5,
) -> VideoAnomalyReport:
    """Executa `blackdetect` e `freezedetect` do FFmpeg sobre o vídeo final."""
    if not video_path.is_file():
        raise FileNotFoundError(f"Arquivo de vídeo não encontrado: {video_path}")

    from src.engines.concurrency import acquire_heavy_job_slot, get_ffmpeg_timeout_sec

    vf = (
        f"blackdetect=d={black_min_duration_sec:.2f}:pix_th=0.10,"
        f"freezedetect=n=-60dB:d={freeze_min_duration_sec:.2f}"
    )
    cmd = ["ffmpeg", "-hide_banner", "-i", str(video_path), "-vf", vf, "-an", "-f", "null", "-"]
    with acquire_heavy_job_slot("ffmpeg_black_freeze_detect"):
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=get_ffmpeg_timeout_sec(),
        )
    if proc.returncode != 0:
        raise RuntimeError(
            f"blackdetect/freezedetect falhou para {video_path}: {proc.stderr[-500:]}"
        )

    black_intervals = [
        AnomalyInterval(start_sec=float(m.group(1)), duration_sec=float(m.group(3)))
        for m in _BLACK_EVENT_RE.finditer(proc.stderr)
    ]

    freeze_starts = [float(m.group(1)) for m in _FREEZE_START_RE.finditer(proc.stderr)]
    freeze_durs = [float(m.group(1)) for m in _FREEZE_DURATION_RE.finditer(proc.stderr)]
    freeze_intervals: list[AnomalyInterval] = []
    for idx, start_s in enumerate(freeze_starts):
        dur_s = freeze_durs[idx] if idx < len(freeze_durs) else freeze_min_duration_sec
        freeze_intervals.append(AnomalyInterval(start_sec=start_s, duration_sec=dur_s))

    return VideoAnomalyReport(
        target_artifact=str(video_path),
        black_intervals=black_intervals,
        freeze_intervals=freeze_intervals,
    )


def _compute_mono_vocal_correlation(media_path: Path) -> tuple[float, bool]:
    """Calcula correlação L/R na faixa vocal `300Hz–4kHz` e detecta clique em borda de loop."""
    from src.engines.concurrency import acquire_heavy_job_slot, get_ffmpeg_timeout_sec

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(media_path),
        "-vn",
        "-af",
        "highpass=f=300,lowpass=f=4000",
        "-ac",
        "2",
        "-ar",
        "16000",
        "-f",
        "s16le",
        "-",
    ]
    with acquire_heavy_job_slot("ffmpeg_mono_check"):
        proc = subprocess.run(
            cmd,
            capture_output=True,
            check=False,
            timeout=get_ffmpeg_timeout_sec(),
        )
    if proc.returncode != 0 or len(proc.stdout) < 8:
        return 1.0, False

    raw = proc.stdout
    usable_len = len(raw) - (len(raw) % 4)
    sample_pairs = usable_len // 4
    if sample_pairs < 16:
        return 1.0, False

    unpacked = struct.unpack(f"<{sample_pairs * 2}h", raw[:usable_len])
    left = unpacked[0::2]
    right = unpacked[1::2]

    mean_l = sum(left) / float(sample_pairs)
    mean_r = sum(right) / float(sample_pairs)
    num = 0.0
    den_l = 0.0
    den_r = 0.0
    for lv, rv in zip(left, right, strict=True):
        dl = lv - mean_l
        dr = rv - mean_r
        num += dl * dr
        den_l += dl * dl
        den_r += dr * dr

    if den_l <= 1e-9 or den_r <= 1e-9:
        corr = 1.0
    else:
        corr = max(-1.0, min(1.0, num / math.sqrt(den_l * den_r)))

    # Verificação de descontinuidade abrupta entre o primeiro e o último sample (clique de loop)
    edge_delta = abs(left[0] - left[-1]) / 32768.0
    click_detected = edge_delta > 0.35
    return round(corr, 4), click_detected


def inspect_audio_metrics(
    media_path: Path,
    *,
    ending_strategy: EndingStrategy = EndingStrategy.SERIAL_CLIFFHANGER,
    silence_noise_db: float = -45.0,
) -> SocialAudioInput:
    """Extrai LUFS, True Peak (`ebur128`), correlação vocal e cauda muda (`silencedetect`)."""
    if not media_path.is_file():
        raise FileNotFoundError(f"Arquivo de áudio/vídeo não encontrado: {media_path}")

    from src.engines.concurrency import acquire_heavy_job_slot, get_ffmpeg_timeout_sec

    duration_sec = probe_media_duration_sec(media_path)

    # 1. Integrated Loudness & True Peak via ebur128=peak=true
    ebur_cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(media_path),
        "-vn",
        "-af",
        "ebur128=peak=true",
        "-f",
        "null",
        "-",
    ]
    with acquire_heavy_job_slot("ffmpeg_ebur128"):
        ebur_proc = subprocess.run(
            ebur_cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=get_ffmpeg_timeout_sec(),
        )
    if ebur_proc.returncode != 0:
        raise RuntimeError(f"FFmpeg ebur128 falhou em {media_path}: {ebur_proc.stderr[-500:]}")

    summary_idx = ebur_proc.stderr.rfind("Summary:")
    summary_text = ebur_proc.stderr[summary_idx:] if summary_idx >= 0 else ebur_proc.stderr
    i_matches = _EBUR128_INTEGRATED_RE.findall(summary_text)
    tp_matches = _EBUR128_TRUE_PEAK_RE.findall(summary_text)
    if not i_matches or not tp_matches:
        raise RuntimeError(
            f"Não foi possível extrair resumo ebur128 de {media_path}: {summary_text[-400:]}"
        )
    integrated_lufs = float(i_matches[-1])
    true_peak_dbtp = float(tp_matches[-1])

    # 2. Silêncio morto na cauda via silencedetect
    sil_cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(media_path),
        "-vn",
        "-af",
        f"silencedetect=noise={silence_noise_db:.0f}dB:d=0.02",
        "-f",
        "null",
        "-",
    ]
    with acquire_heavy_job_slot("ffmpeg_silencedetect"):
        sil_proc = subprocess.run(
            sil_cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=get_ffmpeg_timeout_sec(),
        )
    if sil_proc.returncode != 0:
        raise RuntimeError(
            f"FFmpeg silencedetect falhou em {media_path}: {sil_proc.stderr[-500:]}"
        )

    tail_silence_ms = 0.0
    starts = [float(m.group(1)) for m in _SILENCE_START_RE.finditer(sil_proc.stderr)]
    ends = [
        (float(m.group(1)), float(m.group(2)))
        for m in _SILENCE_END_RE.finditer(sil_proc.stderr)
    ]

    if starts and len(starts) > len(ends):
        # Silêncio aberto até o fim do arquivo
        tail_silence_ms = max(0.0, (duration_sec - starts[-1]) * 1000.0)
    elif ends:
        last_end, last_dur = ends[-1]
        if abs(duration_sec - last_end) <= 0.05:
            tail_silence_ms = max(0.0, last_dur * 1000.0)

    # 3. Correlação mono vocal (300Hz–4kHz) + verificação de clique na emenda
    mono_corr, click_detected = _compute_mono_vocal_correlation(media_path)

    return SocialAudioInput(
        target_artifact=str(media_path),
        integrated_lufs=round(integrated_lufs, 2),
        true_peak_dbtp=round(true_peak_dbtp, 2),
        mono_vocal_correlation=mono_corr,
        tail_silence_ms=round(tail_silence_ms, 1),
        ending_strategy=ending_strategy,
        loop_seam_click_detected=(
            click_detected if ending_strategy is EndingStrategy.SEAMLESS_LOOP else False
        ),
    )


def _detect_faces_opencv(
    video_path: Path,
    *,
    sample_frames: int = 3,
) -> list[BoundingBox]:
    """Detecta caixas faciais amostradas via OpenCV (quando extra `[media]` está instalado)."""
    try:
        cv2: Any = importlib.import_module("cv2")
    except ImportError:
        return []

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return []

    boxes: list[BoundingBox] = []
    try:
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if total_frames <= 0:
            return []
        cascade_cls = getattr(cv2, "CascadeClassifier", None)
        cascade_path = ""
        if cascade_cls is not None and hasattr(cv2, "data") and hasattr(cv2.data, "haarcascades"):
            candidate = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
            if candidate.is_file():
                cascade_path = str(candidate)
        classifier = cascade_cls(cascade_path) if (cascade_cls and cascade_path) else None
        if classifier is None or classifier.empty():
            return []

        step = max(1, total_frames // max(1, sample_frames + 1))
        for sample_idx in range(1, sample_frames + 1):
            frame_no = min(total_frames - 1, sample_idx * step)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_no)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            detected = classifier.detectMultiScale(
                gray,
                scaleFactor=1.15,
                minNeighbors=6,
                minSize=(80, 80),
            )
            for x, y, w, h in detected:
                boxes.append(
                    BoundingBox(
                        x=float(max(0, x)),
                        y=float(max(0, y)),
                        width=float(w),
                        height=float(h),
                    )
                )
    finally:
        cap.release()
    return boxes


def inspect_video_safe_zone(
    video_path: Path,
    *,
    caption_blocks: Sequence[CaptionBlockSpec] = (),
    subject_boxes: Sequence[BoundingBox] = (),
    detect_faces: bool = True,
    sample_frames: int = 3,
) -> VideoSafeZoneInput:
    """Inspeciona MP4 real (`ffprobe` + `+faststart` + `OpenCV`) e gera `VideoSafeZoneInput`."""
    probe = inspect_video_stream(video_path)
    faces = _detect_faces_opencv(video_path, sample_frames=sample_frames) if detect_faces else []

    return VideoSafeZoneInput(
        target_artifact=str(video_path),
        width=probe.width,
        height=probe.height,
        codec=probe.codec,
        pix_fmt=probe.pix_fmt,
        fps=probe.fps,
        faststart=probe.faststart,
        subject_boxes=list(subject_boxes),
        face_boxes=faces,
        caption_blocks=list(caption_blocks),
    )


class AudioVolumeValidationResult(BaseModel):
    """Resultado determinístico da validação de áudio real (`ffprobe` + `ffmpeg volumedetect`)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    valid: bool
    duration_sec: float = Field(ge=0.0)
    max_volume_db: float | None = None
    mean_volume_db: float | None = None
    error: str | None = None


def validate_audible_audio(
    audio_path: Path,
    *,
    min_duration_sec: float = 0.5,
    min_max_volume_db: float = -60.0,
) -> AudioVolumeValidationResult:
    """Valida áudio real via `ffprobe` (duração > 0.5s) e `ffmpeg volumedetect` (> -60 dB)."""
    if not audio_path.is_file() or audio_path.stat().st_size == 0:
        return AudioVolumeValidationResult(
            valid=False,
            duration_sec=0.0,
            max_volume_db=None,
            mean_volume_db=None,
            error=f"Arquivo de áudio ausente ou vazio: {audio_path}",
        )

    try:
        duration_sec = probe_media_duration_sec(audio_path)
    except Exception as exc:
        return AudioVolumeValidationResult(
            valid=False,
            duration_sec=0.0,
            max_volume_db=None,
            mean_volume_db=None,
            error=f"Falha no ffprobe: {exc}",
        )

    from src.engines.concurrency import acquire_heavy_job_slot, get_ffmpeg_timeout_sec

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(audio_path),
        "-af",
        "volumedetect",
        "-f",
        "null",
        "-",
    ]
    with acquire_heavy_job_slot("ffmpeg_volumedetect"):
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=get_ffmpeg_timeout_sec(),
        )
    if proc.returncode != 0:
        return AudioVolumeValidationResult(
            valid=False,
            duration_sec=duration_sec,
            max_volume_db=None,
            mean_volume_db=None,
            error=f"ffmpeg volumedetect falhou: {proc.stderr[-300:]}",
        )

    max_match = _MAX_VOLUME_RE.search(proc.stderr)
    mean_match = _MEAN_VOLUME_RE.search(proc.stderr)
    max_vol = float(max_match.group(1)) if max_match else None
    mean_vol = float(mean_match.group(1)) if mean_match else None

    errors: list[str] = []
    if duration_sec <= min_duration_sec:
        errors.append(
            f"duração insuficiente ({duration_sec:.3f}s <= {min_duration_sec:.2f}s)"
        )
    if max_vol is None:
        errors.append("volumedetect não retornou max_volume")
    elif max_vol <= min_max_volume_db:
        errors.append(
            f"áudio silencioso/mudo detectado (max_volume={max_vol:.1f} dB <= "
            f"{min_max_volume_db:.1f} dB)"
        )

    return AudioVolumeValidationResult(
        valid=not errors,
        duration_sec=duration_sec,
        max_volume_db=max_vol,
        mean_volume_db=mean_vol,
        error="; ".join(errors) if errors else None,
    )

