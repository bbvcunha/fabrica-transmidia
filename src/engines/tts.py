"""Provedores de Voz PT-BR (`#40`) com controle FinOps (`CoQ`) e seleção via `.env`.

Implementa a interface `TTSProvider` com:
- `GeminiTTSProvider`: SDK oficial `google-genai` (`gemini-3.8-flash-tts`, voz fixa).
- `ElevenLabsTTSProvider`: REST API oficial via `httpx` (apenas licença comercial Starter/Creator+).
- `OfflineDeterministicTTSProvider`: síntese determinística offline para testes e dry-run (US$ 0).
"""

from __future__ import annotations

import base64
import hashlib
import io
import math
import re
import struct
import wave
from abc import ABC, abstractmethod
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import httpx
from google import genai
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.domain.enums import CoQCategory, MediaProviderMode
from src.domain.governance import ConfigFingerprint
from src.finops.engine import FinOpsEngine

ALLOWED_ELEVENLABS_COMMERCIAL_TIERS: frozenset[str] = frozenset(
    {"starter", "creator", "pro", "scale", "business", "enterprise"}
)

# Tarifas de referência configuráveis (USD por 1.000 caracteres sintetizados)
DEFAULT_GEMINI_TTS_USD_PER_1K_CHARS = 0.015
DEFAULT_ELEVENLABS_USD_PER_1K_CHARS = 0.18


class TTSProviderMode(StrEnum):
    """Provedor de voz PT-BR selecionável em `.env` (`TTS_PROVIDER`)."""

    GEMINI_TTS = "gemini_tts"
    ELEVENLABS = "elevenlabs"


class TTSSettings(BaseSettings):
    """Configuração tipada dos provedores de TTS PT-BR carregada de `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    tts_provider: TTSProviderMode = Field(default=TTSProviderMode.GEMINI_TTS)
    gemini_api_key: SecretStr | None = Field(default=None)
    gemini_tts_model: str = Field(default="gemini-3.8-flash-tts")
    gemini_tts_voice_id: str = Field(default="Kore")

    elevenlabs_api_key: SecretStr | None = Field(default=None)
    elevenlabs_voice_id: str = Field(default="")
    elevenlabs_model_id: str = Field(default="eleven_multilingual_v2")
    elevenlabs_commercial_tier: str = Field(default="starter")

    @field_validator("elevenlabs_commercial_tier")
    @classmethod
    def _validate_commercial_tier(cls, value: str) -> str:
        norm = value.strip().lower()
        if norm not in ALLOWED_ELEVENLABS_COMMERCIAL_TIERS:
            raise ValueError(
                f"Tier ElevenLabs inválido para uso comercial: {value!r}. "
                "Plano gratuito é proibido (Docs/09); "
                f"use {sorted(ALLOWED_ELEVENLABS_COMMERCIAL_TIERS)}."
            )
        return norm


class TTSSynthesisRequest(BaseModel):
    """Requisição estruturada para síntese de narração PT-BR (`T-10`/`T-11`)."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=2)
    text: str = Field(min_length=1)
    output_path: Path
    voice_id: str | None = None
    language: str = Field(default="pt-BR", min_length=2)
    style_instruction: str = Field(
        default=(
            "narração expressiva em português brasileiro natural, ritmo envolvente e dicção clara"
        ),
        min_length=3,
    )
    coq_category: CoQCategory = Field(default=CoQCategory.FIRST_PASS)
    config_fingerprint: ConfigFingerprint | None = None

    @field_validator("text")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            raise ValueError("Texto para síntese TTS não pode ser vazio.")
        return cleaned


class TTSSynthesisResult(BaseModel):
    """Resultado auditável da síntese de voz com duração, hash e telemetria FinOps."""

    model_config = ConfigDict(extra="forbid")

    audio_path: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    voice_id: str = Field(min_length=1)
    duration_sec: float = Field(gt=0.0)
    sample_rate_hz: int = Field(gt=0)
    char_count: int = Field(ge=1)
    cost_usd: float = Field(ge=0.0)
    audio_sha256: str = Field(min_length=64, max_length=64)
    recorded_in_finops: bool = False


def compute_bytes_sha256(data: bytes) -> str:
    """Calcula digest SHA-256 hexadecimal para payload binário de áudio."""
    return hashlib.sha256(data).hexdigest()


def write_pcm16_as_wav(
    pcm_bytes: bytes,
    output_path: Path,
    *,
    sample_rate_hz: int = 24000,
    channels: int = 1,
) -> Path:
    """Empacota PCM 16-bit signed little-endian em arquivo WAV padrão."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate_hz)
        wf.writeframes(pcm_bytes)
    return output_path


def inspect_wav_metadata(wav_path: Path) -> tuple[float, int]:
    """Lê `(duration_sec, sample_rate_hz)` de um arquivo WAV PCM."""
    with wave.open(str(wav_path), "rb") as wf:
        sample_rate = wf.getframerate()
        frames = wf.getnframes()
        if sample_rate <= 0 or frames <= 0:
            raise ValueError(f"Arquivo WAV inválido ou vazio: {wav_path}")
        return round(frames / float(sample_rate), 4), int(sample_rate)


def _decode_audio_payload_to_wav(
    raw_bytes: bytes,
    output_path: Path,
    *,
    default_sample_rate_hz: int = 24000,
    default_channels: int = 1,
) -> tuple[float, int]:
    """Grava payload WAV ou PCM16 bruto e retorna `(duration_sec, sample_rate_hz)`."""
    if not raw_bytes:
        raise ValueError("Payload de áudio retornado pelo provedor TTS está vazio.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE":
        output_path.write_bytes(raw_bytes)
        return inspect_wav_metadata(output_path)

    # PCM16 bruto (ex.: ElevenLabs output_format=pcm_24000 ou Gemini audio/l16)
    usable = raw_bytes if len(raw_bytes) % 2 == 0 else raw_bytes[:-1]
    if not usable:
        raise ValueError("Payload PCM de áudio insuficiente para formar amostras válidas.")
    write_pcm16_as_wav(
        usable,
        output_path,
        sample_rate_hz=default_sample_rate_hz,
        channels=default_channels,
    )
    return inspect_wav_metadata(output_path)


def _record_tts_spend(
    *,
    finops: FinOpsEngine | None,
    request: TTSSynthesisRequest,
    media_provider_mode: MediaProviderMode,
    provider_name: str,
    model_id: str,
    cost_usd: float,
) -> bool:
    if finops is None or cost_usd <= 0.0:
        return False
    finops.record_spend(
        episode_id=request.episode_id,
        mode=media_provider_mode,
        cost_usd=cost_usd,
        coq_category=request.coq_category,
        provider=provider_name,
        model_id=model_id,
        earned_progress_ratio=0.76,
        config_fingerprint=request.config_fingerprint,
    )
    return True


class TTSProvider(ABC):
    """Interface abstrata para provedores de síntese vocal PT-BR (`#40`)."""

    @property
    @abstractmethod
    def provider_name(self) -> str: ...

    @property
    @abstractmethod
    def model_id(self) -> str: ...

    @property
    @abstractmethod
    def voice_id(self) -> str: ...

    @abstractmethod
    def synthesize(
        self,
        request: TTSSynthesisRequest,
        *,
        finops: FinOpsEngine | None = None,
        media_provider_mode: MediaProviderMode = MediaProviderMode.FLOW_DROPZONE,
    ) -> TTSSynthesisResult: ...


_MIME_RATE_RE = re.compile(r"(?:^|;\s*)rate\s*=\s*(\d+)", re.IGNORECASE)
_MIME_CHANNELS_RE = re.compile(r"(?:^|;\s*)channels\s*=\s*(\d+)", re.IGNORECASE)


def parse_pcm_mime_params(
    mime_type: str | None,
    *,
    default_sample_rate_hz: int = 24000,
    default_channels: int = 1,
) -> tuple[int, int]:
    """Extrai `(sample_rate_hz, channels)` de MIME PCM como `audio/L16;codec=pcm;rate=24000`."""
    if not mime_type:
        return default_sample_rate_hz, default_channels
    rate_match = _MIME_RATE_RE.search(mime_type)
    ch_match = _MIME_CHANNELS_RE.search(mime_type)
    rate = int(rate_match.group(1)) if rate_match else default_sample_rate_hz
    channels = int(ch_match.group(1)) if ch_match else default_channels
    return max(8000, rate), max(1, min(2, channels))


def _extract_gemini_audio(interaction: Any) -> tuple[bytes, str | None]:
    """Extrai `(audio_bytes, mime_type)` de `interaction.output_audio` ou `interaction.steps`."""
    output_audio = getattr(interaction, "output_audio", None)
    if output_audio is not None:
        data = getattr(output_audio, "data", None)
        mime = getattr(output_audio, "mime_type", None)
        if isinstance(data, bytes):
            return data, str(mime) if mime else None
        if isinstance(data, str) and data.strip():
            return base64.b64decode(data), str(mime) if mime else None

    steps = getattr(interaction, "steps", None) or []
    for step in reversed(steps):
        contents = getattr(step, "content", None) or (
            step.get("content", []) if isinstance(step, dict) else []
        )
        for item in reversed(contents):
            item_type = getattr(item, "type", None) or (
                item.get("type") if isinstance(item, dict) else None
            )
            if item_type == "audio":
                raw = getattr(item, "data", None) or (
                    item.get("data") if isinstance(item, dict) else None
                )
                mime = getattr(item, "mime_type", None) or (
                    item.get("mime_type") if isinstance(item, dict) else None
                )
                if isinstance(raw, bytes):
                    return raw, str(mime) if mime else None
                if isinstance(raw, str) and raw.strip():
                    return base64.b64decode(raw), str(mime) if mime else None
    raise RuntimeError("Resposta do Gemini TTS não contém bloco de áudio decodificável.")


class GeminiTTSProvider(TTSProvider):
    """Provedor PT-BR via SDK oficial `google-genai` (`gemini-3.8-flash-tts`, voz fixa)."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model_id: str = "gemini-3.8-flash-tts",
        voice_id: str = "Kore",
        cost_per_1k_chars_usd: float = DEFAULT_GEMINI_TTS_USD_PER_1K_CHARS,
        client: Any | None = None,
    ) -> None:
        if not voice_id.strip():
            raise ValueError("GeminiTTSProvider exige voice_id fixo não-vazio.")
        self._api_key = api_key.strip() if api_key else None
        self._model_id = model_id.strip()
        self._voice_id = voice_id.strip()
        self._cost_per_1k_chars_usd = max(0.0, float(cost_per_1k_chars_usd))
        self._client = client

    @property
    def provider_name(self) -> str:
        return TTSProviderMode.GEMINI_TTS.value

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def voice_id(self) -> str:
        return self._voice_id

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self._api_key:
            raise ValueError("GEMINI_API_KEY é obrigatória para usar GeminiTTSProvider.")
        self._client = genai.Client(
            api_key=self._api_key,
            http_options={"api_version": "v1beta"},
        )
        return self._client

    def synthesize(
        self,
        request: TTSSynthesisRequest,
        *,
        finops: FinOpsEngine | None = None,
        media_provider_mode: MediaProviderMode = MediaProviderMode.FLOW_DROPZONE,
    ) -> TTSSynthesisResult:
        """Sintetiza narração PT-BR via `client.interactions.create` e registra CoQ."""
        client = self._get_client()
        voice = (request.voice_id or self._voice_id).strip()
        style = f"{request.style_instruction} (idioma: {request.language})"

        interaction = client.interactions.create(
            model=self._model_id,
            input=[
                {
                    "type": "user_input",
                    "content": [
                        {
                            "type": "text",
                            "text": request.text,
                            "annotations": [
                                {
                                    "type": "speech_metadata",
                                    "style": style,
                                }
                            ],
                        }
                    ],
                }
            ],
            response_format={"type": "audio"},
            generation_config={"speech_config": [{"voice": voice}]},
        )

        audio_bytes, mime_type = _extract_gemini_audio(interaction)
        pcm_rate, pcm_channels = parse_pcm_mime_params(
            mime_type,
            default_sample_rate_hz=24000,
            default_channels=1,
        )
        duration_sec, sample_rate_hz = _decode_audio_payload_to_wav(
            audio_bytes,
            request.output_path,
            default_sample_rate_hz=pcm_rate,
            default_channels=pcm_channels,
        )

        char_count = len(request.text)
        cost_usd = round((char_count / 1000.0) * self._cost_per_1k_chars_usd, 6)
        recorded = _record_tts_spend(
            finops=finops,
            request=request,
            media_provider_mode=media_provider_mode,
            provider_name=self.provider_name,
            model_id=self._model_id,
            cost_usd=cost_usd,
        )
        file_sha = compute_bytes_sha256(request.output_path.read_bytes())

        return TTSSynthesisResult(
            audio_path=str(request.output_path),
            provider=self.provider_name,
            model_id=self._model_id,
            voice_id=voice,
            duration_sec=duration_sec,
            sample_rate_hz=sample_rate_hz,
            char_count=char_count,
            cost_usd=cost_usd,
            audio_sha256=file_sha,
            recorded_in_finops=recorded,
        )


class ElevenLabsTTSProvider(TTSProvider):
    """Provedor PT-BR via REST API oficial ElevenLabs (`httpx`) em tier comercial pago."""

    BASE_URL = "https://api.elevenlabs.io/v1"

    def __init__(
        self,
        *,
        api_key: str,
        voice_id: str,
        model_id: str = "eleven_multilingual_v2",
        commercial_tier: str = "starter",
        cost_per_1k_chars_usd: float = DEFAULT_ELEVENLABS_USD_PER_1K_CHARS,
        timeout_sec: float = 60.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("ELEVENLABS_API_KEY é obrigatória para usar ElevenLabsTTSProvider.")
        if not voice_id.strip():
            raise ValueError("ELEVENLABS_VOICE_ID fixo é obrigatório para ElevenLabsTTSProvider.")
        norm_tier = commercial_tier.strip().lower()
        if norm_tier not in ALLOWED_ELEVENLABS_COMMERCIAL_TIERS:
            raise ValueError(
                f"Licença comercial ElevenLabs inválida: {commercial_tier!r}. "
                "Plano gratuito é estritamente proibido para uso comercial (Docs/09)."
            )
        self._api_key = api_key.strip()
        self._voice_id = voice_id.strip()
        self._model_id = model_id.strip()
        self._commercial_tier = norm_tier
        self._cost_per_1k_chars_usd = max(0.0, float(cost_per_1k_chars_usd))
        self._timeout_sec = timeout_sec
        self._http_client = http_client

    @property
    def provider_name(self) -> str:
        return TTSProviderMode.ELEVENLABS.value

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def voice_id(self) -> str:
        return self._voice_id

    @property
    def commercial_tier(self) -> str:
        return self._commercial_tier

    def synthesize(
        self,
        request: TTSSynthesisRequest,
        *,
        finops: FinOpsEngine | None = None,
        media_provider_mode: MediaProviderMode = MediaProviderMode.FLOW_DROPZONE,
    ) -> TTSSynthesisResult:
        """Executa POST `/v1/text-to-speech/{voice_id}` via `httpx` e registra CoQ no FinOps."""
        voice = (request.voice_id or self._voice_id).strip()
        url = f"{self.BASE_URL}/text-to-speech/{voice}"
        headers = {
            "xi-api-key": self._api_key,
            "Accept": "audio/wav, application/octet-stream",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "text": request.text,
            "model_id": self._model_id,
            "voice_settings": {
                "stability": 0.55,
                "similarity_boost": 0.78,
                "style": 0.25,
                "use_speaker_boost": True,
            },
        }
        params = {"output_format": "pcm_24000"}

        owns_client = self._http_client is None
        client = (
            self._http_client
            if self._http_client is not None
            else httpx.Client(timeout=self._timeout_sec)
        )
        try:
            response = client.post(url, headers=headers, params=params, json=payload)
            response.raise_for_status()
            raw_audio = response.content
        finally:
            if owns_client:
                client.close()

        duration_sec, sample_rate_hz = _decode_audio_payload_to_wav(
            raw_audio,
            request.output_path,
            default_sample_rate_hz=24000,
            default_channels=1,
        )

        char_count = len(request.text)
        cost_usd = round((char_count / 1000.0) * self._cost_per_1k_chars_usd, 6)
        recorded = _record_tts_spend(
            finops=finops,
            request=request,
            media_provider_mode=media_provider_mode,
            provider_name=self.provider_name,
            model_id=self._model_id,
            cost_usd=cost_usd,
        )
        file_sha = compute_bytes_sha256(request.output_path.read_bytes())

        return TTSSynthesisResult(
            audio_path=str(request.output_path),
            provider=self.provider_name,
            model_id=self._model_id,
            voice_id=voice,
            duration_sec=duration_sec,
            sample_rate_hz=sample_rate_hz,
            char_count=char_count,
            cost_usd=cost_usd,
            audio_sha256=file_sha,
            recorded_in_finops=recorded,
        )


def build_synthetic_speech_wav_bytes(
    text: str,
    *,
    sample_rate_hz: int = 24000,
    words_per_sec: float = 2.6,
    min_duration_sec: float = 3.0,
) -> bytes:
    """Gera WAV PCM16 mono sintético com envelope silábico determinístico (testes/dry-run)."""
    words = [w for w in text.strip().split() if w]
    duration_sec = max(min_duration_sec, len(words) / max(0.5, words_per_sec))
    total_samples = int(duration_sec * sample_rate_hz)

    # Pré-calcula 1 segundo de formantes vocais (300Hz–3.2kHz) e repete em bloco (O(1) em duração)
    cycle_samples = min(total_samples, sample_rate_hz)
    two_pi = 2.0 * math.pi
    cycle_pcm: list[int] = []
    for idx in range(cycle_samples):
        t = idx / float(sample_rate_hz)
        syllable_env = 0.58 + 0.42 * abs(math.sin(two_pi * 2.0 * t))
        f0 = 185.0 + 20.0 * math.sin(two_pi * 1.0 * t)
        wave_val = (
            0.45 * math.sin(two_pi * f0 * t)
            + 0.30 * math.sin(two_pi * (f0 * 2.4) * t)
            + 0.18 * math.sin(two_pi * (f0 * 5.2) * t)
            + 0.07 * math.sin(two_pi * 1420.0 * t)
        )
        cycle_pcm.append(int(max(-1.0, min(1.0, wave_val * syllable_env * 0.48)) * 32767))

    cycle_bytes = struct.pack(f"<{cycle_samples}h", *cycle_pcm)
    full_repeats, remainder = divmod(total_samples, cycle_samples)
    pcm_data = bytearray(cycle_bytes * full_repeats)
    if remainder:
        pcm_data.extend(cycle_bytes[: remainder * 2])

    # Fade suave de 10ms nas extremidades para evitar estalos em SEAMLESS_LOOP
    fade_n = min(240, total_samples // 4)
    for i in range(fade_n):
        gain = i / float(fade_n)
        s_start = int(struct.unpack_from("<h", pcm_data, i * 2)[0] * gain)
        struct.pack_into("<h", pcm_data, i * 2, s_start)
        end_pos = (total_samples - 1 - i) * 2
        s_end = int(struct.unpack_from("<h", pcm_data, end_pos)[0] * gain)
        struct.pack_into("<h", pcm_data, end_pos, s_end)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate_hz)
        wf.writeframes(bytes(pcm_data))
    return buf.getvalue()


class OfflineDeterministicTTSProvider(TTSProvider):
    """Provedor TTS sintético determinístico para execução offline (`--dry-run` / `pytest`)."""

    def __init__(
        self,
        *,
        voice_id: str = "ptbr-offline-narrator",
        sample_rate_hz: int = 24000,
    ) -> None:
        self._voice_id = voice_id
        self._sample_rate_hz = sample_rate_hz

    @property
    def provider_name(self) -> str:
        return "offline_deterministic_tts"

    @property
    def model_id(self) -> str:
        return "synthetic-formant-ptbr-v1"

    @property
    def voice_id(self) -> str:
        return self._voice_id

    def synthesize(
        self,
        request: TTSSynthesisRequest,
        *,
        finops: FinOpsEngine | None = None,
        media_provider_mode: MediaProviderMode = MediaProviderMode.FLOW_DROPZONE,
    ) -> TTSSynthesisResult:
        del finops, media_provider_mode
        wav_bytes = build_synthetic_speech_wav_bytes(
            request.text,
            sample_rate_hz=self._sample_rate_hz,
        )
        duration_sec, sample_rate_hz = _decode_audio_payload_to_wav(
            wav_bytes,
            request.output_path,
            default_sample_rate_hz=self._sample_rate_hz,
        )
        file_sha = compute_bytes_sha256(request.output_path.read_bytes())
        return TTSSynthesisResult(
            audio_path=str(request.output_path),
            provider=self.provider_name,
            model_id=self.model_id,
            voice_id=(request.voice_id or self._voice_id),
            duration_sec=duration_sec,
            sample_rate_hz=sample_rate_hz,
            char_count=len(request.text),
            cost_usd=0.0,
            audio_sha256=file_sha,
            recorded_in_finops=False,
        )


def create_tts_provider(
    settings: TTSSettings | None = None,
    *,
    provider_override: TTSProviderMode | Literal["gemini_tts", "elevenlabs"] | None = None,
    gemini_client: Any | None = None,
    http_client: httpx.Client | None = None,
) -> TTSProvider:
    """Factory configurável via `.env` (`TTS_PROVIDER=gemini_tts|elevenlabs`)."""
    cfg = settings if settings is not None else TTSSettings()
    selected = (
        TTSProviderMode(provider_override)
        if provider_override is not None
        else cfg.tts_provider
    )

    if selected is TTSProviderMode.GEMINI_TTS:
        api_key = cfg.gemini_api_key.get_secret_value() if cfg.gemini_api_key else None
        return GeminiTTSProvider(
            api_key=api_key,
            model_id=cfg.gemini_tts_model,
            voice_id=cfg.gemini_tts_voice_id,
            client=gemini_client,
        )

    if selected is TTSProviderMode.ELEVENLABS:
        api_key = cfg.elevenlabs_api_key.get_secret_value() if cfg.elevenlabs_api_key else ""
        return ElevenLabsTTSProvider(
            api_key=api_key,
            voice_id=cfg.elevenlabs_voice_id,
            model_id=cfg.elevenlabs_model_id,
            commercial_tier=cfg.elevenlabs_commercial_tier,
            http_client=http_client,
        )

    raise ValueError(f"Provedor TTS não suportado: {selected!r}")
