"""`Core_Editorial_Mastering_Engine` — Motor determinístico de edição e masterização `FFmpeg`.

Todas as invocações de `ffmpeg`/`ffprobe` usam estritamente `subprocess.run(list[str])`
(jamais `shell=True`), preservando metadados de proveniência (`SynthID`/`C2PA`) e proibindo
qualquer operação `remove_watermark`.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import math
import re
import struct
import subprocess
import wave
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums import EndingStrategy
from src.engines.concurrency import (
    acquire_heavy_job_slot,
    get_ffmpeg_timeout_sec,
    get_ffprobe_timeout_sec,
)
from src.engines.media_inspector import inspect_video_stream, probe_media_duration_sec
from src.validators.g03_checks import TARGET_HEIGHT_PX, TARGET_WIDTH_PX

_FFMPEG_VERSION_RE = re.compile(r"ffmpeg version\s+([^\s]+)")


class FFmpegCommandError(RuntimeError):
    """Erro determinístico lançado quando um comando `ffmpeg` retorna código != 0."""

    def __init__(self, cmd: list[str], returncode: int, stderr: str) -> None:
        self.cmd = cmd
        self.returncode = returncode
        self.stderr = stderr
        super().__init__(
            f"FFmpeg falhou (exit={returncode}): {' '.join(cmd[:6])} ... | {stderr[-500:]}"
        )


class MasterAssemblyResult(BaseModel):
    """Resultado consolidado da montagem e exportação do MP4 master `1080x1920` (`D-48`)."""

    model_config = ConfigDict(extra="forbid")

    master_video_path: str = Field(min_length=1)
    master_sha256: str = Field(min_length=64, max_length=64)
    duration_sec: float = Field(gt=0.0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    fps: float = Field(gt=0.0)
    cover_9x16_path: str = Field(min_length=1)
    cover_4x5_path: str = Field(min_length=1)
    timeline_otio_path: str | None = None


def _run_ffmpeg(
    cmd: list[str],
    *,
    timeout_sec: float | None = None,
    job_name: str = "ffmpeg_master",
) -> subprocess.CompletedProcess[str]:
    """Executa `ffmpeg` via lista de argumentos (sem `shell=True`), timeout e semáforo `R-05`."""
    resolved_timeout = get_ffmpeg_timeout_sec(timeout_sec)
    with acquire_heavy_job_slot(job_name):
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=resolved_timeout,
        )
    if proc.returncode != 0:
        raise FFmpegCommandError(cmd, proc.returncode, proc.stderr)
    return proc


def escape_ffmpeg_filter_path(path: Path) -> str:
    """Escapa caminho em dois níveis (`av_get_token` + filtergraph) para `ass=` e `lut3d=`.

    Trata com segurança espaços, `:`, `\\`, `'`, `[`, `]`, `,` e `;` conforme `ffmpeg-utils(1)`.
    """
    # Nível 1 (valor de opção do filtro): escapa \, :, ' e espaço
    escaped = str(path.resolve())
    escaped = escaped.replace("\\", "\\\\")
    escaped = escaped.replace(":", "\\:")
    escaped = escaped.replace("'", "\\'")
    escaped = escaped.replace(" ", "\\ ")
    # Nível 2 (parser do filtergraph): escapa \, ', [, ], , e ;
    escaped = escaped.replace("\\", "\\\\")
    escaped = escaped.replace("'", "\\'")
    for special in ("[", "]", ",", ";"):
        escaped = escaped.replace(special, "\\" + special)
    return escaped


def _escape_filter_path(path: Path) -> str:
    """Alias interno preservado para `escape_ffmpeg_filter_path`."""
    return escape_ffmpeg_filter_path(path)


def compute_file_sha256(path: Path) -> str:
    """Calcula hash SHA-256 em streaming para arquivos de vídeo/áudio."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def get_ffmpeg_version(*, timeout_sec: float | None = None) -> str:
    """Retorna string da versão instalada do `ffmpeg` para registro em `config_fingerprint`."""
    proc = subprocess.run(
        ["ffmpeg", "-version"],
        capture_output=True,
        text=True,
        check=False,
        timeout=get_ffprobe_timeout_sec(timeout_sec),
    )
    if proc.returncode != 0:
        return "unknown"
    match = _FFMPEG_VERSION_RE.search(proc.stdout)
    return match.group(1) if match else "unknown"


def generate_licensed_ambient_bed_wav(
    output_path: Path,
    *,
    duration_sec: float,
    sample_rate_hz: int = 48000,
) -> Path:
    """Gera cama musical harmônica sintética para testes offline / dry-run determinístico."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    total_samples = max(1, int(duration_sec * sample_rate_hz))
    cycle_samples = min(total_samples, sample_rate_hz)
    two_pi = 2.0 * math.pi
    interleaved: list[int] = []
    for idx in range(cycle_samples):
        t = idx / float(sample_rate_hz)
        pulse = 0.78 + 0.22 * math.sin(two_pi * 1.0 * t)
        val_l = (
            0.40 * math.sin(two_pi * 130.0 * t)
            + 0.30 * math.sin(two_pi * 196.0 * t)
            + 0.20 * math.sin(two_pi * 330.0 * t)
        ) * pulse * 0.22
        val_r = (
            0.38 * math.sin(two_pi * 130.0 * t + 0.08)
            + 0.32 * math.sin(two_pi * 196.0 * t + 0.05)
            + 0.20 * math.sin(two_pi * 330.0 * t + 0.12)
        ) * pulse * 0.22
        interleaved.append(int(max(-1.0, min(1.0, val_l)) * 32767))
        interleaved.append(int(max(-1.0, min(1.0, val_r)) * 32767))

    cycle_bytes = struct.pack(f"<{cycle_samples * 2}h", *interleaved)
    repeats, rem = divmod(total_samples, cycle_samples)
    pcm = cycle_bytes * repeats + cycle_bytes[: rem * 4]

    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate_hz)
        wf.writeframes(pcm)
    return output_path


def trim_tail(
    clip_path: Path,
    trim_sec: float,
    *,
    output_path: Path | None = None,
    min_duration_sec: float = 2.0,
) -> Path:
    """Executa ação `TRIM_TAIL` a US$ 0 cortando a cauda do clipe e preservando >= `2.0s`."""
    if not clip_path.is_file():
        raise FileNotFoundError(f"Clipe não encontrado para TRIM_TAIL: {clip_path}")
    if trim_sec <= 0.0:
        raise ValueError(f"trim_sec deve ser > 0 (recebido {trim_sec}).")

    original_dur = probe_media_duration_sec(clip_path)
    target_dur = round(original_dur - trim_sec, 4)
    if target_dur < min_duration_sec:
        raise ValueError(
            f"TRIM_TAIL inválido: duração restante ({target_dur:.2f}s) < "
            f"mínimo obrigatório ({min_duration_sec:.2f}s) para {clip_path.name}."
        )

    dest = (
        output_path
        if output_path is not None
        else clip_path.with_name(f"{clip_path.stem}_trimmed{clip_path.suffix}")
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    probe = inspect_video_stream(clip_path)

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(clip_path),
        "-t",
        f"{target_dur:.4f}",
        "-map_metadata",
        "0",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
    ]
    if probe.audio_codec is not None:
        cmd.extend(["-c:a", "aac", "-ar", "48000", "-b:a", "160k"])
    else:
        cmd.append("-an")
    cmd.extend(["-movflags", "+faststart", str(dest)])

    _run_ffmpeg(cmd)
    return dest


def render_fallback_25d(
    keyframe_path: Path,
    duration_sec: float,
    output_path: Path,
    *,
    width: int = TARGET_WIDTH_PX,
    height: int = TARGET_HEIGHT_PX,
    fps: int = 30,
) -> Path:
    """Executa `FALLBACK_25D` (US$ 0): push-in/paralaxe suave 1080x1920 sobre keyframe aprovado."""
    if not keyframe_path.is_file():
        raise FileNotFoundError(f"Keyframe não encontrado para FALLBACK_25D: {keyframe_path}")
    if duration_sec < 1.0:
        raise ValueError(
            f"duration_sec para FALLBACK_25D deve ser >= 1.0s (recebido {duration_sec})."
        )
    if fps not in {24, 30}:
        raise ValueError(f"fps inválido para FALLBACK_25D: {fps} (permitidos: 24 ou 30).")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    total_frames = max(1, round(duration_sec * fps))
    upscale_w = int(width * 1.5)
    upscale_h = int(height * 1.5)

    vf = (
        f"scale={upscale_w}:{upscale_h}:flags=lanczos:force_original_aspect_ratio=increase,"
        f"crop={upscale_w}:{upscale_h},"
        f"zoompan=z='min(zoom+0.0011,1.12)':"
        f"x='iw/2-(iw/zoom/2)+sin(on/24)*14':"
        f"y='ih/2-(ih/zoom/2)':"
        f"d={total_frames}:s={width}x{height}:fps={fps},"
        "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709,"
        "format=yuv420p"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(keyframe_path),
        "-f",
        "lavfi",
        "-i",
        f"anullsrc=channel_layout=stereo:sample_rate=48000:duration={duration_sec:.3f}",
        "-vf",
        vf,
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-t",
        f"{duration_sec:.3f}",
        "-r",
        str(fps),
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
    _run_ffmpeg(cmd)
    return output_path


def normalize_and_upscale_clip(
    clip_path: Path,
    output_path: Path,
    *,
    width: int = TARGET_WIDTH_PX,
    height: int = TARGET_HEIGHT_PX,
    fps: int = 30,
    lut_cube_path: Path | None = None,
    sharpen_strength: float = 0.45,
    contrast: float = 1.0,
    brightness: float = 0.0,
    saturation: float = 1.0,
) -> Path:
    """Upscale 720p->1080p Lanczos + sharpening + Rec.709 + Show LUT `.cube` opcional (`D-19`)."""
    if not clip_path.is_file():
        raise FileNotFoundError(f"Clipe não encontrado para normalização: {clip_path}")
    if fps not in {24, 30}:
        raise ValueError(f"fps inválido: {fps} (permitidos: 24 ou 30).")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    filters = [
        f"scale={width}:{height}:flags=lanczos:force_original_aspect_ratio=increase",
        f"crop={width}:{height}",
        f"fps={fps}",
    ]
    if sharpen_strength > 0.0:
        clamped_sharp = min(1.5, max(0.0, sharpen_strength))
        filters.append(f"unsharp=5:5:{clamped_sharp:.2f}:3:3:0.0")

    if (
        abs(contrast - 1.0) > 1e-3
        or abs(brightness) > 1e-3
        or abs(saturation - 1.0) > 1e-3
    ):
        filters.append(
            f"eq=contrast={contrast:.3f}:brightness={brightness:.3f}:saturation={saturation:.3f}"
        )

    if lut_cube_path is not None and lut_cube_path.is_file():
        filters.append(f"lut3d=file={escape_ffmpeg_filter_path(lut_cube_path)}")

    filters.extend(
        [
            "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709",
            "format=yuv420p",
        ]
    )

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(clip_path),
        "-map",
        "0:v:0",
        "-map_metadata",
        "0",
        "-vf",
        ",".join(filters),
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(fps),
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    _run_ffmpeg(cmd)
    return output_path


def _extract_loudnorm_stats(stderr_text: str) -> dict[str, str] | None:
    """Extrai bloco JSON impresso pelo filtro `loudnorm=print_format=json` na 1ª passada."""
    start = stderr_text.rfind("{")
    end = stderr_text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        parsed = json.loads(stderr_text[start : end + 1])
    except json.JSONDecodeError:
        return None
    required = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
    if not all(k in parsed for k in required):
        return None
    if str(parsed["input_i"]).lower() in {"-inf", "inf", "nan"}:
        return None
    return {k: str(parsed[k]) for k in required}


def mix_social_audio(
    voice_path: Path,
    output_path: Path,
    *,
    music_bed_path: Path | None = None,
    sfx_tracks: Sequence[tuple[Path, float, float]] | None = None,
    ending_strategy: EndingStrategy = EndingStrategy.SERIAL_CLIFFHANGER,
    music_gain_db: float = -16.0,
    ducking_threshold: float = 0.03,
    ducking_ratio: float = 6.0,
    ducking_attack_ms: float = 25.0,
    ducking_release_ms: float = 250.0,
    vocal_highpass_hz: int = 80,
    target_lufs: float = -14.0,
    true_peak_dbtp: float = -1.0,
    target_duration_sec: float | None = None,
) -> Path:
    """Mixa voz PT-BR + cama musical (sidechain ducking) + SFX + loudnorm 2-pass + tail trim."""
    if not voice_path.is_file():
        raise FileNotFoundError(f"Faixa de voz PT-BR não encontrada: {voice_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    work_dir = output_path.parent / f".audio_mix_{output_path.stem}"
    work_dir.mkdir(parents=True, exist_ok=True)
    premix_wav = work_dir / "premix.wav"
    normalized_wav = work_dir / "loudnorm.wav"

    voice_dur = probe_media_duration_sec(voice_path)
    final_duration = max(voice_dur, target_duration_sec) if target_duration_sec else voice_dur

    has_music_bed = music_bed_path is not None and music_bed_path.is_file()
    voice_out_suffix = ",asplit=2[vox_mix][vox_sc]" if has_music_bed else "[vox_mix]"
    inputs: list[str] = ["-i", str(voice_path)]
    filter_parts: list[str] = [
        # Voz mono-compatível (correlação L/R = 1.0 no mono-check G-03-R4) com presença vocal
        (
            f"[0:a]aresample=48000,highpass=f={vocal_highpass_hz},"
            "equalizer=f=2800:t=q:w=1.2:g=1.5,"
            f"aformat=channel_layouts=mono,pan=stereo|c0=c0|c1=c0{voice_out_suffix}"
        )
    ]

    mix_labels: list[str] = ["[vox_mix]"]
    next_idx = 1

    if has_music_bed:
        assert music_bed_path is not None
        inputs.extend(["-stream_loop", "-1", "-i", str(music_bed_path)])
        filter_parts.append(
            f"[{next_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
            f"atrim=0:{final_duration:.3f},asetpts=PTS-STARTPTS,"
            f"volume={music_gain_db:.1f}dB[bed_raw]"
        )
        # Sidechain ducking da cama musical sob a voz
        filter_parts.append(
            "[bed_raw][vox_sc]sidechaincompress="
            f"threshold={ducking_threshold:.4f}:ratio={ducking_ratio:.2f}:"
            f"attack={ducking_attack_ms:.1f}:release={ducking_release_ms:.1f}:"
            "makeup=1[bed_ducked]"
        )
        mix_labels.append("[bed_ducked]")
        next_idx += 1

    if sfx_tracks:
        for sfx_path, start_sec, gain_db in sfx_tracks:
            if not sfx_path.is_file():
                continue
            inputs.extend(["-i", str(sfx_path)])
            delay_ms = max(0, int(round(start_sec * 1000.0)))
            lbl = f"[sfx_{next_idx}]"
            filter_parts.append(
                f"[{next_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
                f"volume={gain_db:.1f}dB,adelay={delay_ms}|{delay_ms}{lbl}"
            )
            mix_labels.append(lbl)
            next_idx += 1

    if len(mix_labels) == 1:
        filter_parts.append(
            "[vox_mix]areverse,silenceremove=start_periods=1:start_duration=0.015:"
            "start_threshold=-45dB,areverse[premix_out]"
        )
    else:
        amix_inputs = "".join(mix_labels)
        duration_mode = (
            "longest"
            if target_duration_sec and target_duration_sec > voice_dur
            else "first"
        )
        filter_parts.append(
            f"{amix_inputs}amix=inputs={len(mix_labels)}:duration={duration_mode}:"
            "dropout_transition=0:normalize=0,"
            "areverse,silenceremove=start_periods=1:start_duration=0.015:"
            "start_threshold=-45dB,areverse[premix_out]"
        )

    premix_cmd = [
        "ffmpeg",
        "-y",
        *inputs,
        "-filter_complex",
        ";".join(filter_parts),
        "-map",
        "[premix_out]",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(premix_wav),
    ]
    _run_ffmpeg(premix_cmd)

    # Passada 1 de loudnorm: mede I, TP, LRA, thresh e offset reais
    pass1_cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(premix_wav),
        "-af",
        f"loudnorm=I={target_lufs:.1f}:TP={true_peak_dbtp:.1f}:LRA=7:print_format=json",
        "-f",
        "null",
        "-",
    ]
    pass1_proc = _run_ffmpeg(pass1_cmd)
    stats = _extract_loudnorm_stats(pass1_proc.stderr)

    # Passada 2 de loudnorm linear + alimiter de segurança <= -1.1 dBTP
    if stats is not None:
        loudnorm_filter = (
            f"loudnorm=I={target_lufs:.1f}:TP={true_peak_dbtp:.1f}:LRA=7:"
            f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
            f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
            f"offset={stats['target_offset']}:linear=true:print_format=summary,"
            "alimiter=limit=-1.2dB:level=false"
        )
    else:
        loudnorm_filter = (
            f"loudnorm=I={target_lufs:.1f}:TP={true_peak_dbtp:.1f}:LRA=7,"
            "alimiter=limit=-1.2dB:level=false"
        )

    pass2_cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(premix_wav),
        "-af",
        loudnorm_filter,
        "-ar",
        "48000",
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(normalized_wav),
    ]
    _run_ffmpeg(pass2_cmd)

    # Corte final de silêncio morto na cauda (<= 150ms padrão; <= 80ms em SEAMLESS_LOOP)
    trim_chain = (
        "areverse,"
        "silenceremove=start_periods=1:start_duration=0.01:start_threshold=-42dB,"
        "areverse"
    )
    if ending_strategy is EndingStrategy.SEAMLESS_LOOP:
        norm_dur = probe_media_duration_sec(normalized_wav)
        fade_d = min(0.015, norm_dur * 0.05)
        fade_st = max(0.0, norm_dur - fade_d)
        trim_chain = (
            f"{trim_chain},afade=t=in:st=0:d={fade_d:.4f},"
            f"afade=t=out:st={fade_st:.4f}:d={fade_d:.4f}"
        )

    final_cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(normalized_wav),
        "-af",
        trim_chain,
        "-ar",
        "48000",
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(output_path),
    ]
    _run_ffmpeg(final_cmd)
    return output_path


def extract_cover_frames(
    video_path: Path,
    cover_9x16_path: Path,
    cover_4x5_path: Path,
    *,
    timestamp_sec: float = 0.5,
) -> tuple[Path, Path]:
    """Extrai frame-capa `9:16` (`1080x1920`) e recorte `4:5` (`1080x1350`) para `D-48B`."""
    cover_9x16_path.parent.mkdir(parents=True, exist_ok=True)
    cover_4x5_path.parent.mkdir(parents=True, exist_ok=True)
    duration = probe_media_duration_sec(video_path)
    seek_t = min(max(0.0, timestamp_sec), max(0.0, duration - 0.1))

    _run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{seek_t:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            str(cover_9x16_path),
        ]
    )

    with Image.open(cover_9x16_path) as img:
        w, h = img.size
        crop_h = min(h, int(round(w * 5 / 4)))  # 1080 -> 1350
        top = max(0, (h - crop_h) // 2)
        cropped = img.crop((0, top, w, top + crop_h))
        cropped.save(cover_4x5_path, format="PNG")

    return cover_9x16_path, cover_4x5_path


def export_otio_timeline(
    *,
    episode_id: str,
    clip_paths: Sequence[Path],
    audio_path: Path,
    output_path: Path,
    fps: int = 30,
) -> Path:
    """Exporta timeline determinística `OpenTimelineIO` (`.otio`) quando disponível, ou JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        otio: Any = importlib.import_module("opentimelineio")
        timeline = otio.schema.Timeline(name=f"{episode_id}_master")
        v_track = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
        for clip_path in clip_paths:
            dur = probe_media_duration_sec(clip_path)
            clip = otio.schema.Clip(
                name=clip_path.stem,
                media_reference=otio.schema.ExternalReference(target_url=str(clip_path)),
                source_range=otio.opentime.TimeRange(
                    start_time=otio.opentime.RationalTime(0, fps),
                    duration=otio.opentime.RationalTime(round(dur * fps), fps),
                ),
            )
            v_track.append(clip)
        timeline.tracks.append(v_track)

        a_track = otio.schema.Track(name="A1", kind=otio.schema.TrackKind.Audio)
        a_dur = probe_media_duration_sec(audio_path)
        a_track.append(
            otio.schema.Clip(
                name=audio_path.stem,
                media_reference=otio.schema.ExternalReference(target_url=str(audio_path)),
                source_range=otio.opentime.TimeRange(
                    start_time=otio.opentime.RationalTime(0, fps),
                    duration=otio.opentime.RationalTime(round(a_dur * fps), fps),
                ),
            )
        )
        timeline.tracks.append(a_track)
        otio.adapters.write_to_file(timeline, str(output_path))
        return output_path
    except ImportError:
        fallback_payload = {
            "schema": "fabrica_timeline_fallback_v1",
            "episode_id": episode_id,
            "fps": fps,
            "video_clips": [str(p) for p in clip_paths],
            "audio_track": str(audio_path),
        }
        output_path.write_text(
            json.dumps(fallback_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return output_path


def assemble_final_master(
    clip_paths: Sequence[Path],
    mixed_audio_path: Path,
    output_path: Path,
    *,
    episode_id: str = "EP01",
    ass_captions_path: Path | None = None,
    end_card_path: Path | None = None,
    width: int = TARGET_WIDTH_PX,
    height: int = TARGET_HEIGHT_PX,
    fps: int = 30,
    lut_cube_path: Path | None = None,
    sharpen_strength: float = 0.45,
    contrast: float = 1.0,
    brightness: float = 0.0,
    saturation: float = 1.0,
    metadata_tags: dict[str, str] | None = None,
) -> MasterAssemblyResult:
    """Concatena clipes normalizados, queima `.ass` (`D-43B`), anexa cartão final e exporta MP4."""
    if not clip_paths:
        raise ValueError("assemble_final_master exige ao menos 1 clipe de vídeo.")
    if not mixed_audio_path.is_file():
        raise FileNotFoundError(f"Áudio mixado não encontrado: {mixed_audio_path}")
    if fps not in {24, 30}:
        raise ValueError(f"fps inválido: {fps} (permitidos: 24 ou 30).")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    work_dir = output_path.parent / f".master_build_{episode_id}"
    work_dir.mkdir(parents=True, exist_ok=True)

    # 1. Normaliza cada clipe de vídeo (Lanczos 1080x1920 + Rec.709 + LUT opcional)
    normalized_clips: list[Path] = []
    for idx, clip in enumerate(clip_paths, start=1):
        norm_out = work_dir / f"norm_{idx:02d}.mp4"
        normalize_and_upscale_clip(
            clip,
            norm_out,
            width=width,
            height=height,
            fps=fps,
            lut_cube_path=lut_cube_path,
            sharpen_strength=sharpen_strength,
            contrast=contrast,
            brightness=brightness,
            saturation=saturation,
        )
        normalized_clips.append(norm_out)

    # 2. Anexa Cartão Final Animado (3–4s) se fornecido
    timeline_clips = list(normalized_clips)
    if end_card_path is not None and end_card_path.is_file():
        norm_endcard = work_dir / "norm_endcard.mp4"
        normalize_and_upscale_clip(
            end_card_path,
            norm_endcard,
            width=width,
            height=height,
            fps=fps,
            sharpen_strength=0.0,
        )
        timeline_clips.append(norm_endcard)

    # 3. Concatenação de vídeo + queima opcional das legendas cinéticas `.ass` (D-43B)
    inputs: list[str] = []
    for clip in timeline_clips:
        inputs.extend(["-i", str(clip)])
    audio_input_idx = len(timeline_clips)
    inputs.extend(["-i", str(mixed_audio_path)])

    concat_inputs = "".join(f"[{i}:v]" for i in range(len(timeline_clips)))
    video_chain = f"{concat_inputs}concat=n={len(timeline_clips)}:v=1:a=0[vconcat]"
    if ass_captions_path is not None and ass_captions_path.is_file():
        escaped_ass = escape_ffmpeg_filter_path(ass_captions_path)
        video_chain += (
            f";[vconcat]ass=filename={escaped_ass},"
            "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709,"
            "format=yuv420p[vout]"
        )
    else:
        video_chain += (
            ";[vconcat]setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709,"
            "format=yuv420p[vout]"
        )

    # Alinha duração ao menor entre vídeo concatenado e áudio mixado (zero cauda silenciosa)
    # Preserva metadados/proveniência (SynthID/C2PA) e nunca aplica remove_watermark.
    cmd = [
        "ffmpeg",
        "-y",
        *inputs,
        "-filter_complex",
        video_chain,
        "-map",
        "[vout]",
        "-map",
        f"{audio_input_idx}:a:0",
        "-map_metadata",
        "0",
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "19",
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
        "-ac",
        "2",
        "-b:a",
        "192k",
        "-shortest",
        "-movflags",
        "+faststart",
    ]
    merged_tags = {"comment": "is_ai_generated=true;provenance=preserved"}
    if metadata_tags:
        merged_tags.update(metadata_tags)
    for key, val in merged_tags.items():
        cmd.extend(["-metadata", f"{key}={val}"])
    cmd.append(str(output_path))

    _run_ffmpeg(cmd)

    probe = inspect_video_stream(output_path)
    master_sha = compute_file_sha256(output_path)

    cover_9x16 = output_path.parent / "cover_9x16.png"
    cover_4x5 = output_path.parent / "cover_4x5.png"
    extract_cover_frames(output_path, cover_9x16, cover_4x5)

    otio_path = output_path.parent / f"{episode_id}_timeline.otio"
    export_otio_timeline(
        episode_id=episode_id,
        clip_paths=timeline_clips,
        audio_path=mixed_audio_path,
        output_path=otio_path,
        fps=fps,
    )

    return MasterAssemblyResult(
        master_video_path=str(output_path),
        master_sha256=master_sha,
        duration_sec=probe.duration_sec,
        width=probe.width,
        height=probe.height,
        fps=probe.fps,
        cover_9x16_path=str(cover_9x16),
        cover_4x5_path=str(cover_4x5),
        timeline_otio_path=str(otio_path),
    )
