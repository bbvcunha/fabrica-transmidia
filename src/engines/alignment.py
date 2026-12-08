"""Alinhamento Forçado de Fonemas/Palavras (`D-23`) sobre o texto exato do roteiro.

Usa `WhisperX` local (extra opcional `[audio]`) estritamente em modo de alinhamento forçado
(`whisperx.align` sobre os segmentos do texto exato conhecido — NUNCA transcrição aberta,
eliminando alucinações em gírias e vocabulário culinário PT-BR), com fallback determinístico
proporcional por duração quando o modelo local não está instalado ou em testes offline.
"""

from __future__ import annotations

import importlib
import json
import re
import subprocess
import wave
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.domain.retention import RetentionBlueprint

_WORD_TOKEN_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:[-'][A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*[.,!?;:…]?")


class WordTimestamp(BaseModel):
    """Timestamp de uma palavra exata do roteiro (`D-23`)."""

    model_config = ConfigDict(extra="forbid")

    word: str = Field(min_length=1)
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(gt=0.0)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    beat_id: str | None = None

    @model_validator(mode="after")
    def _validate_interval(self) -> WordTimestamp:
        if self.end_sec <= self.start_sec:
            raise ValueError(
                f"Intervalo inválido para palavra {self.word!r}: "
                f"end_sec ({self.end_sec}) deve ser > start_sec ({self.start_sec})."
            )
        return self


class ForcedAlignmentArtifact(BaseModel):
    """Artefato `D-23` contendo o alinhamento palavra-a-palavra sobre o roteiro exato."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["D-23"] = "D-23"
    episode_id: str = Field(min_length=2)
    audio_uri: str = Field(min_length=1)
    script_text: str = Field(min_length=1)
    language: str = Field(default="pt")
    engine: Literal["whisperx", "deterministic_proportional"]
    total_duration_sec: float = Field(gt=0.0)
    words: list[WordTimestamp] = Field(min_length=1)


def tokenize_exact_script(text: str) -> list[str]:
    """Tokeniza texto PT-BR preservando acentos, hífens culinários e pontuação anexa."""
    tokens = _WORD_TOKEN_RE.findall(text.strip())
    if not tokens:
        raise ValueError("Texto do roteiro não contém palavras válidas para alinhamento.")
    return tokens


def extract_spoken_beats(
    blueprint: RetentionBlueprint | None,
    fountain_script: str | None = None,
) -> list[tuple[str | None, str]]:
    """Extrai linhas faladas exatas de `D-53B` (preferencial) ou do roteiro `.fountain`."""
    if blueprint is not None and blueprint.beats:
        beats_out: list[tuple[str | None, str]] = []
        for beat in blueprint.beats:
            line = " ".join(beat.spoken_line.strip().split())
            if line:
                beats_out.append((beat.beat_id, line))
        if beats_out:
            return beats_out

    if fountain_script:
        spoken_lines: list[str] = []
        for raw_line in fountain_script.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            upper = line.upper()
            if upper.startswith(("INT.", "EXT.", "INT/EXT.", "FADE ", "CUT TO:")):
                continue
            if line.isupper() and len(line.split()) <= 3:
                continue
            spoken_lines.append(line)
        merged = " ".join(spoken_lines).strip()
        if merged:
            return [(None, merged)]

    raise ValueError("Nenhuma fala encontrada em D-53B ou no roteiro .fountain para alinhamento.")


def probe_audio_duration_sec(audio_path: Path) -> float:
    """Mede duração real de um arquivo de áudio (WAV via stdlib ou `ffprobe`)."""
    if not audio_path.is_file():
        raise FileNotFoundError(f"Arquivo de áudio não encontrado para alinhamento: {audio_path}")

    if audio_path.suffix.lower() == ".wav":
        with wave.open(str(audio_path), "rb") as wf:
            rate = wf.getframerate()
            frames = wf.getnframes()
            if rate > 0 and frames > 0:
                return round(frames / float(rate), 4)

    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        str(audio_path),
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
        raise RuntimeError(
            f"Falha ao inspecionar duração do áudio com ffprobe ({audio_path}): {proc.stderr}"
        )
    data = json.loads(proc.stdout)
    duration = float(data.get("format", {}).get("duration", 0.0))
    if duration <= 0.0:
        raise ValueError(f"Duração inválida retornada por ffprobe para {audio_path}: {duration}")
    return round(duration, 4)


def _token_weight(token: str) -> float:
    """Peso prosódico determinístico baseado em caracteres e pontuação de pausa."""
    base = max(2.0, float(len(re.sub(r"[^A-Za-zÀ-ÖØ-öø-ÿ0-9]", "", token))))
    if token.endswith((".", "!", "?", "…")):
        base += 2.5
    elif token.endswith((",", ";", ":")):
        base += 1.2
    return base


def align_proportional_deterministic(
    beats: Sequence[tuple[str | None, str]],
    *,
    total_duration_sec: float,
    start_offset_sec: float = 0.0,
) -> list[WordTimestamp]:
    """Distribui timestamps monotônicos proporcionais sobre o texto exato do roteiro."""
    if total_duration_sec <= 0.0:
        raise ValueError(f"total_duration_sec deve ser > 0 (recebido {total_duration_sec}).")

    token_records: list[tuple[str | None, str, float]] = []
    for beat_id, text in beats:
        for token in tokenize_exact_script(text):
            token_records.append((beat_id, token, _token_weight(token)))

    if not token_records:
        raise ValueError("Lista de palavras vazia para alinhamento proporcional.")

    total_weight = sum(weight for _, _, weight in token_records)
    usable_duration = max(0.05 * len(token_records), total_duration_sec)
    cursor = max(0.0, start_offset_sec)
    min_word_dur = 0.02

    result: list[WordTimestamp] = []
    for idx, (beat_id, token, weight) in enumerate(token_records):
        share = (weight / total_weight) * usable_duration
        end_t = (
            start_offset_sec + usable_duration
            if idx == len(token_records) - 1
            else max(cursor + min_word_dur, cursor + share)
        )
        if end_t <= cursor:
            end_t = cursor + min_word_dur
        result.append(
            WordTimestamp(
                word=token,
                start_sec=round(cursor, 4),
                end_sec=round(end_t, 4),
                confidence=1.0,
                beat_id=beat_id,
            )
        )
        cursor = end_t
    return result


def _reconcile_whisperx_words_to_exact_script(
    aligned_raw_words: Sequence[dict[str, Any]],
    beats: Sequence[tuple[str | None, str]],
    *,
    total_duration_sec: float,
) -> list[WordTimestamp]:
    """Projeta timestamps do WhisperX estritamente sobre as palavras exatas do roteiro."""
    expected: list[tuple[str | None, str]] = [
        (beat_id, token) for beat_id, text in beats for token in tokenize_exact_script(text)
    ]
    fallback = align_proportional_deterministic(beats, total_duration_sec=total_duration_sec)

    raw_intervals: list[tuple[float | None, float | None, float]] = []
    for item in aligned_raw_words:
        start_v = item.get("start")
        end_v = item.get("end")
        score_v = float(item.get("score", 0.9))
        s_float = float(start_v) if isinstance(start_v, (int, float)) else None
        e_float = float(end_v) if isinstance(end_v, (int, float)) else None
        raw_intervals.append((s_float, e_float, max(0.0, min(1.0, score_v))))

    merged: list[WordTimestamp] = []
    cursor = 0.0
    for idx, (beat_id, exact_word) in enumerate(expected):
        fb = fallback[idx]
        if idx < len(raw_intervals):
            s_val, e_val, conf = raw_intervals[idx]
        else:
            s_val, e_val, conf = None, None, 0.85

        start_sec = s_val if s_val is not None else max(cursor, fb.start_sec)
        start_sec = max(cursor, min(start_sec, total_duration_sec - 0.02))
        if e_val is not None and e_val > start_sec:
            end_sec = min(total_duration_sec, e_val)
        else:
            end_sec = max(start_sec + 0.02, min(total_duration_sec, fb.end_sec))
        if end_sec <= start_sec:
            end_sec = start_sec + 0.02

        merged.append(
            WordTimestamp(
                word=exact_word,
                start_sec=round(start_sec, 4),
                end_sec=round(end_sec, 4),
                confidence=round(conf, 4),
                beat_id=beat_id,
            )
        )
        cursor = end_sec
    return merged


class ForcedAligner:
    """Alinhador forçado `D-23`: `WhisperX` local (sem transcrição aberta) + fallback offline."""

    def __init__(
        self,
        *,
        prefer_whisperx: bool = True,
        device: str = "cpu",
        whisperx_module: Any | None = None,
    ) -> None:
        self.prefer_whisperx = prefer_whisperx
        self.device = device
        self._whisperx_module = whisperx_module

    def _load_whisperx(self) -> Any | None:
        if self._whisperx_module is not None:
            return self._whisperx_module
        if not self.prefer_whisperx:
            return None
        try:
            return importlib.import_module("whisperx")
        except ImportError:
            return None

    def align(
        self,
        audio_path: Path,
        *,
        episode_id: str,
        script_text: str | None = None,
        beats: Sequence[tuple[str | None, str]] | None = None,
        language: str = "pt",
        output_json_path: Path | None = None,
    ) -> ForcedAlignmentArtifact:
        """Executa alinhamento forçado sobre o texto exato do roteiro e emite `D-23`."""
        resolved_beats: list[tuple[str | None, str]]
        if beats:
            resolved_beats = [
                (bid, " ".join(txt.strip().split()))
                for bid, txt in beats
                if txt.strip()
            ]
        elif script_text and script_text.strip():
            resolved_beats = [(None, " ".join(script_text.strip().split()))]
        else:
            raise ValueError("Informe `script_text` ou `beats` com o texto exato do roteiro.")

        full_script = " ".join(txt for _, txt in resolved_beats)
        total_duration = probe_audio_duration_sec(audio_path)

        engine_used: Literal["whisperx", "deterministic_proportional"] = (
            "deterministic_proportional"
        )
        words: list[WordTimestamp]

        wx = self._load_whisperx()
        if wx is not None:
            try:
                from src.engines.concurrency import acquire_heavy_job_slot

                with acquire_heavy_job_slot("whisperx_align"):
                    audio = wx.load_audio(str(audio_path))
                    align_model, metadata = wx.load_align_model(
                        language_code=language,
                        device=self.device,
                    )
                    # Alinhamento estritamente forçado sobre os segmentos conhecidos do roteiro
                    segments = [{"text": full_script, "start": 0.0, "end": total_duration}]
                    aligned = wx.align(
                        segments,
                        align_model,
                        metadata,
                        audio,
                        self.device,
                        return_char_alignments=False,
                    )
                raw_words: list[dict[str, Any]] = []
                for seg in aligned.get("segments", []):
                    raw_words.extend(seg.get("words", []))
                if not raw_words and isinstance(aligned.get("word_segments"), list):
                    raw_words = list(aligned["word_segments"])

                words = _reconcile_whisperx_words_to_exact_script(
                    raw_words,
                    resolved_beats,
                    total_duration_sec=total_duration,
                )
                engine_used = "whisperx"
            except Exception:
                words = align_proportional_deterministic(
                    resolved_beats,
                    total_duration_sec=total_duration,
                )
        else:
            words = align_proportional_deterministic(
                resolved_beats,
                total_duration_sec=total_duration,
            )

        artifact = ForcedAlignmentArtifact(
            episode_id=episode_id,
            audio_uri=str(audio_path),
            script_text=full_script,
            language=language,
            engine=engine_used,
            total_duration_sec=total_duration,
            words=words,
        )
        if output_json_path is not None:
            output_json_path.parent.mkdir(parents=True, exist_ok=True)
            output_json_path.write_text(
                artifact.model_dump_json(indent=2),
                encoding="utf-8",
            )
        return artifact
