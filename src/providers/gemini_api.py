"""`GeminiApiAdapter`: geração autônoma 100% REST via SDK oficial `google-genai`.

Implementa `MediaProviderAdapter` usando a Interactions API (`google-genai >= 3.x`) com:
- `generate_keyframe`: `gemini-nano-banana-2.1` compondo sobre `Set_Plates` + referências (`<= 6`),
  download imediato em disco e hash `SHA-256`.
- `generate_video`: `gemini-omni-1.2-flash` (`9:16`, `3–15s`, `720p`/`360p`), respeitando a flag
  `OMNI_ALLOW_FRAME_WITH_REFS` até o teste empírico #2 da Semana 1, polling com timeout seguro
  (`ProviderTimeoutError` -> estado `UNKNOWN`) e download imediato antes da expiração de 48h.
- `conversational_edit`: edição cirúrgica multi-turno via `previous_interaction_id` (`M5`).
- `reconcile_job`: consulta `remote_job_id` para resolver `UNKNOWN` sem cobrança dupla.
- Telemetria FinOps completa (`FIRST_PASS` / `REWORK`) + `ConfigFingerprint`.
"""

from __future__ import annotations

import base64
import mimetypes
import time
from pathlib import Path
from typing import Any, Literal

import httpx
from google.genai import types
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.agents.llm_factory import GoogleBackend, LLMSettings, create_genai_client
from src.domain.enums import CoQCategory, JobStatus, MediaProviderMode
from src.domain.governance import ConfigFingerprint
from src.finops.engine import FinOpsEngine
from src.providers.base import (
    ConversationalEditRequest,
    KeyframeRequest,
    MediaArtifactResult,
    MediaProviderAdapter,
    ProviderTimeoutError,
    VideoShotRequest,
    compute_file_sha256,
)

MAX_GEMINI_REFERENCE_IMAGES = 6
MIN_OMNI_DURATION_SEC = 3
MAX_OMNI_DURATION_SEC = 15


class GeminiMediaSettings(BaseSettings):
    """Configuração tipada do `GeminiApiAdapter` carregada de variáveis de ambiente / `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    gemini_image_model: str = Field(default="gemini-nano-banana-2.1")
    gemini_video_model: str = Field(default="gemini-omni-1.2-flash")
    gemini_video_resolution: Literal["360p", "720p"] = Field(default="720p")
    omni_allow_frame_with_refs: bool = Field(default=True)

    gemini_image_cost_usd: float = Field(default=0.042, ge=0.0)
    gemini_video_cost_per_sec_720p_usd: float = Field(default=0.07, ge=0.0)
    gemini_video_cost_per_sec_360p_usd: float = Field(default=0.023, ge=0.0)
    gemini_conversational_edit_default_sec: float = Field(default=5.0, gt=0.0)

    poll_interval_sec: float = Field(default=2.0, ge=0.0)
    poll_timeout_sec: float = Field(default=180.0, gt=0.0)
    file_active_timeout_sec: float = Field(default=60.0, gt=0.0)


def _detect_mime_type(path_or_uri: str, *, default: str = "image/png") -> str:
    ext = Path(path_or_uri).suffix.lower()
    explicit = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".mp4": "video/mp4",
    }
    if ext in explicit:
        return explicit[ext]
    guessed, _ = mimetypes.guess_type(path_or_uri)
    return guessed or default


def _infer_coq_from_idempotency_key(idempotency_key: str) -> CoQCategory:
    """Infere `FIRST_PASS` vs `REWORK` a partir do estágio e versão da chave de idempotência."""
    parts = idempotency_key.split(":")
    stage = parts[2].upper() if len(parts) >= 3 else ""
    version = parts[3].lower() if len(parts) >= 4 else "v1"
    if "EDIT" in stage or "REGEN" in stage:
        return CoQCategory.REWORK
    if version.startswith("v") and version[1:].isdigit() and int(version[1:]) > 1:
        return CoQCategory.REWORK
    return CoQCategory.FIRST_PASS


def _is_timeout_exception(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return True
    msg = str(exc).lower()
    return "timed out" in msg or "deadline exceeded" in msg or "504" in msg


def _normalize_omni_duration_sec(duration_sec: float) -> int:
    """Valida e normaliza duração (s) para inteiro entre 3s e 15s do `gemini-omni-1.2-flash`."""
    if duration_sec < 2.0 or duration_sec > float(MAX_OMNI_DURATION_SEC):
        raise ValueError(
            f"Duração inválida para gemini-omni-1.2-flash: {duration_sec}s "
            f"(suportado: {MIN_OMNI_DURATION_SEC}..{MAX_OMNI_DURATION_SEC}s, "
            "com arredondamento de 2.5s do Pre-Flight para 3s)."
        )
    rounded = int(round(duration_sec))
    return max(MIN_OMNI_DURATION_SEC, min(MAX_OMNI_DURATION_SEC, rounded))


def _append_natural_role_hint(prompt: str, hint: str) -> str:
    cleaned = prompt.strip()
    if not cleaned:
        return hint
    lowered = cleaned.lower()
    if "starting frame" in lowered or "first frame" in lowered:
        return cleaned
    sep = "" if cleaned[-1] in ".!?" else "."
    return f"{cleaned}{sep} {hint}"


class GeminiApiAdapter(MediaProviderAdapter):
    """Provedor `gemini_api` 100% autônomo (`gemini-nano-banana-2.1` + `gemini-omni-1.2-flash`)."""

    def __init__(
        self,
        *,
        jobs_base_dir: str | Path = "./jobs",
        finops: FinOpsEngine | None = None,
        config_fingerprint: ConfigFingerprint | None = None,
        llm_settings: LLMSettings | None = None,
        media_settings: GeminiMediaSettings | None = None,
        client: Any | None = None,
    ) -> None:
        self.jobs_base_dir = Path(jobs_base_dir)
        self.finops = finops
        self.config_fingerprint = config_fingerprint
        self.llm_settings = llm_settings
        self.settings = media_settings if media_settings is not None else GeminiMediaSettings()
        self._client = client

    @property
    def mode(self) -> MediaProviderMode:
        return MediaProviderMode.GEMINI_API

    @property
    def supports_conversational_edit(self) -> bool:
        return True

    def _get_client(self) -> Any:
        if self._client is None:
            base_cfg = self.llm_settings if self.llm_settings is not None else LLMSettings()
            dev_cfg = base_cfg.model_copy(update={"llm_backend": GoogleBackend.GEMINI_API})
            timeout_ms = int(max(180.0, self.settings.poll_timeout_sec) * 1000)
            self._client = create_genai_client(
                dev_cfg,
                api_version="v1beta",
                http_timeout_ms=timeout_ms,
            )
        return self._client

    def _episode_media_dir(self, episode_id: str) -> Path:
        target = self.jobs_base_dir / episode_id / "media"
        target.mkdir(parents=True, exist_ok=True)
        return target

    def _video_rate_per_sec(self) -> float:
        if self.settings.gemini_video_resolution == "360p":
            return self.settings.gemini_video_cost_per_sec_360p_usd
        return self.settings.gemini_video_cost_per_sec_720p_usd

    def _record_finops_spend(
        self,
        *,
        episode_id: str,
        shot_id: str,
        cost_usd: float,
        coq_category: CoQCategory,
        model_id: str,
        progress_ratio: float,
    ) -> bool:
        if self.finops is None or cost_usd <= 0.0:
            return False
        self.finops.record_spend(
            episode_id=episode_id,
            mode=self.mode,
            cost_usd=cost_usd,
            coq_category=coq_category,
            provider=self.mode.value,
            model_id=model_id,
            shot_id=shot_id,
            earned_progress_ratio=progress_ratio,
            config_fingerprint=self.config_fingerprint,
        )
        return True

    def _encode_inline_image_part(self, ref_uri: str) -> dict[str, str]:
        path = Path(ref_uri)
        mime = _detect_mime_type(ref_uri)
        if path.is_file():
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            return {"type": "image", "data": encoded, "mime_type": mime}
        if ref_uri.startswith(("https://", "http://", "gs://", "files/")):
            uri = (
                f"https://generativelanguage.googleapis.com/{ref_uri}"
                if ref_uri.startswith("files/")
                else ref_uri
            )
            return {"type": "image", "uri": uri, "mime_type": mime}
        raise FileNotFoundError(f"Referência de imagem não encontrada: {ref_uri!r}")

    def _resolve_or_upload_video_image_ref(self, client: Any, ref_uri: str) -> dict[str, str]:
        mime = _detect_mime_type(ref_uri)
        if ref_uri.startswith(("https://", "http://", "gs://", "files/")):
            uri = (
                f"https://generativelanguage.googleapis.com/{ref_uri}"
                if ref_uri.startswith("files/")
                else ref_uri
            )
            return {"type": "image", "uri": uri, "mime_type": mime}

        path = Path(ref_uri)
        if not path.is_file():
            raise FileNotFoundError(f"Arquivo de referência para vídeo não encontrado: {ref_uri!r}")

        upload_cfg = types.UploadFileConfig(display_name=path.name, mime_type=mime)
        uploaded = client.files.upload(file=str(path), config=upload_cfg)
        file_name = getattr(uploaded, "name", None)
        state_obj = getattr(uploaded, "state", None)
        state_name = getattr(state_obj, "name", str(state_obj or "ACTIVE")).upper()

        deadline = time.monotonic() + self.settings.file_active_timeout_sec
        while state_name not in {"ACTIVE", "STATE_UNSPECIFIED", ""} and file_name:
            if state_name == "FAILED":
                raise RuntimeError(f"Upload Gemini Files API falhou para {path.name}.")
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Timeout aguardando arquivo {file_name} ficar ACTIVE.")
            if self.settings.poll_interval_sec > 0:
                time.sleep(min(1.0, self.settings.poll_interval_sec))
            uploaded = client.files.get(name=file_name)
            state_obj = getattr(uploaded, "state", None)
            state_name = getattr(state_obj, "name", str(state_obj or "ACTIVE")).upper()

        uploaded_uri: str | None = getattr(uploaded, "uri", None)
        if not uploaded_uri and file_name:
            uploaded_uri = f"https://generativelanguage.googleapis.com/{file_name}"
        if not uploaded_uri:
            raise RuntimeError(f"Gemini Files API não retornou URI para {path.name}.")
        returned_mime = getattr(uploaded, "mime_type", None) or mime
        return {"type": "image", "uri": str(uploaded_uri), "mime_type": str(returned_mime)}

    def _extract_image_bytes(self, client: Any, interaction: Any) -> bytes:
        out_img = getattr(interaction, "output_image", None)
        if out_img is not None:
            raw_data = getattr(out_img, "data", None)
            if isinstance(raw_data, bytes) and raw_data:
                return raw_data
            if isinstance(raw_data, str) and raw_data.strip():
                return base64.b64decode(raw_data)
            uri = getattr(out_img, "uri", None)
            if uri:
                downloaded: bytes = client.files.download(file=uri)
                return downloaded

        steps = getattr(interaction, "steps", None) or []
        for step in reversed(steps):
            contents = getattr(step, "content", None) or (
                step.get("content", []) if isinstance(step, dict) else []
            )
            for part in reversed(contents):
                ptype = getattr(part, "type", None) or (
                    part.get("type") if isinstance(part, dict) else None
                )
                if ptype == "image":
                    data = getattr(part, "data", None) or (
                        part.get("data") if isinstance(part, dict) else None
                    )
                    if isinstance(data, bytes) and data:
                        return data
                    if isinstance(data, str) and data.strip():
                        return base64.b64decode(data)
                    uri = getattr(part, "uri", None) or (
                        part.get("uri") if isinstance(part, dict) else None
                    )
                    if uri:
                        part_dl: bytes = client.files.download(file=uri)
                        return part_dl
        raise RuntimeError("Resposta de gemini-nano-banana-2.1 não contém imagem decodificável.")

    def _extract_and_download_video_bytes(self, client: Any, interaction: Any) -> bytes:
        out_vid = getattr(interaction, "output_video", None)
        if out_vid is not None:
            raw_data = getattr(out_vid, "data", None)
            if isinstance(raw_data, bytes) and raw_data:
                return raw_data
            if isinstance(raw_data, str) and raw_data.strip():
                return base64.b64decode(raw_data)
            uri = getattr(out_vid, "uri", None)
            if uri:
                downloaded: bytes = client.files.download(file=str(uri))
                return downloaded

        steps = getattr(interaction, "steps", None) or []
        for step in reversed(steps):
            contents = getattr(step, "content", None) or (
                step.get("content", []) if isinstance(step, dict) else []
            )
            for part in reversed(contents):
                ptype = getattr(part, "type", None) or (
                    part.get("type") if isinstance(part, dict) else None
                )
                if ptype == "video":
                    uri = getattr(part, "uri", None) or (
                        part.get("uri") if isinstance(part, dict) else None
                    )
                    if uri:
                        step_dl: bytes = client.files.download(file=str(uri))
                        return step_dl
        raise RuntimeError("Resposta de gemini-omni-1.2-flash não contém output_video com URI.")

    def _get_interaction(self, client: Any, interaction_id: str) -> Any:
        try:
            return client.interactions.get(interaction_id)
        except TypeError:
            return client.interactions.get(id=interaction_id)

    def _poll_until_completed(self, client: Any, interaction: Any) -> Any:
        inter_id = str(getattr(interaction, "id", "") or "")
        status = str(getattr(interaction, "status", "completed") or "completed").lower()
        if status == "completed":
            return interaction
        if status in {"failed", "cancelled"}:
            err = getattr(interaction, "error", None) or status
            raise RuntimeError(f"Interação Gemini {inter_id} falhou com status={status}: {err}")
        if not inter_id:
            raise RuntimeError("Interação em background sem id para polling.")

        deadline = time.monotonic() + self.settings.poll_timeout_sec
        current = interaction
        while True:
            if time.monotonic() >= deadline:
                raise ProviderTimeoutError(
                    f"Timeout ({self.settings.poll_timeout_sec}s) aguardando conclusão da "
                    f"interação {inter_id}. Estado deve permanecer UNKNOWN até reconcile_job.",
                    remote_job_id=inter_id,
                )
            if self.settings.poll_interval_sec > 0.0:
                time.sleep(self.settings.poll_interval_sec)
            try:
                current = self._get_interaction(client, inter_id)
            except Exception as exc:
                if _is_timeout_exception(exc):
                    raise ProviderTimeoutError(
                        f"Timeout HTTP consultando interação {inter_id}: {exc}",
                        remote_job_id=inter_id,
                    ) from exc
                raise

            status = str(getattr(current, "status", "") or "").lower()
            if status == "completed":
                return current
            if status in {"failed", "cancelled"}:
                err = getattr(current, "error", None) or status
                raise RuntimeError(
                    f"Interação Gemini {inter_id} encerrou com status={status}: {err}"
                )

    def generate_keyframe(self, request: KeyframeRequest) -> MediaArtifactResult:
        """Gera keyframe 9:16 via `gemini-nano-banana-2.1` com `<= 6` referências + SHA-256."""
        if len(request.reference_uris) > MAX_GEMINI_REFERENCE_IMAGES:
            raise ValueError(
                f"gemini-nano-banana-2.1 no pipeline aceita no máximo "
                f"{MAX_GEMINI_REFERENCE_IMAGES} referências canônicas "
                f"(recebido {len(request.reference_uris)})."
            )

        client = self._get_client()
        input_parts: list[dict[str, str]] = [
            self._encode_inline_image_part(uri) for uri in request.reference_uris if uri
        ]
        input_parts.append({"type": "text", "text": request.prompt.strip()})

        try:
            interaction = client.interactions.create(
                model=self.settings.gemini_image_model,
                input=input_parts,
                response_format={"type": "image", "aspect_ratio": "9:16"},
            )
            completed = self._poll_until_completed(client, interaction)
        except ProviderTimeoutError:
            raise
        except Exception as exc:
            if _is_timeout_exception(exc):
                raise ProviderTimeoutError(
                    f"Timeout em generate_keyframe ({request.shot_id}): {exc}",
                    remote_job_id=None,
                ) from exc
            raise

        image_bytes = self._extract_image_bytes(client, completed)
        if not image_bytes:
            raise RuntimeError(f"Keyframe gerado vazio para {request.shot_id}.")

        media_dir = self._episode_media_dir(request.episode_id)
        out_path = media_dir / f"{request.shot_id}_keyframe.png"
        out_path.write_bytes(image_bytes)
        sha256 = compute_file_sha256(out_path)

        inter_id = str(getattr(completed, "id", "") or f"kf_{request.shot_id}")
        cost_usd = round(self.settings.gemini_image_cost_usd, 6)
        coq = _infer_coq_from_idempotency_key(request.idempotency_key)
        recorded = self._record_finops_spend(
            episode_id=request.episode_id,
            shot_id=request.shot_id,
            cost_usd=cost_usd,
            coq_category=coq,
            model_id=self.settings.gemini_image_model,
            progress_ratio=0.40,
        )
        return MediaArtifactResult(
            status=JobStatus.COMPLETED,
            asset_path=str(out_path),
            asset_sha256=sha256,
            remote_job_id=inter_id,
            interaction_id=inter_id,
            cost_usd=cost_usd,
            model_id=self.settings.gemini_image_model,
            recorded_in_finops=recorded,
        )

    def generate_video(self, request: VideoShotRequest) -> MediaArtifactResult:
        """Gera clipe 9:16 via `gemini-omni-1.2-flash` com polling e download imediato (<48h)."""
        if len(request.reference_uris) > MAX_GEMINI_REFERENCE_IMAGES:
            raise ValueError(
                f"gemini-omni-1.2-flash suporta no máximo {MAX_GEMINI_REFERENCE_IMAGES} "
                f"imagens de referência (recebido {len(request.reference_uris)})."
            )
        dur_int = _normalize_omni_duration_sec(request.duration_sec)
        client = self._get_client()

        input_parts: list[dict[str, str]] = []
        active_refs = [u for u in request.reference_uris if u and u != request.keyframe_uri]
        include_refs = bool(active_refs) and (
            self.settings.omni_allow_frame_with_refs or not request.keyframe_uri
        )

        if request.keyframe_uri:
            input_parts.append(
                self._resolve_or_upload_video_image_ref(client, request.keyframe_uri)
            )
        if include_refs:
            for ref in active_refs[:MAX_GEMINI_REFERENCE_IMAGES]:
                input_parts.append(self._resolve_or_upload_video_image_ref(client, ref))

        prompt_text = request.prompt.strip()
        if request.keyframe_uri:
            role_hint = (
                "Use the first image as the starting frame and the remaining images as "
                "character and environment references."
                if include_refs
                else "Use this image as the starting frame."
            )
            prompt_text = _append_natural_role_hint(prompt_text, role_hint)

        input_parts.append({"type": "text", "text": prompt_text})

        video_format: dict[str, Any] = {
            "type": "video",
            "delivery": "uri",
            "aspect_ratio": "9:16",
            "duration": f"{dur_int}s",
            "resolution": self.settings.gemini_video_resolution,
        }

        try:
            interaction = client.interactions.create(
                model=self.settings.gemini_video_model,
                input=input_parts,
                response_format=video_format,
                background=True,
            )
        except Exception as exc:
            if _is_timeout_exception(exc):
                raise ProviderTimeoutError(
                    f"Timeout ao submeter generate_video ({request.shot_id}): {exc}",
                    remote_job_id=None,
                ) from exc
            raise

        completed = self._poll_until_completed(client, interaction)
        video_bytes = self._extract_and_download_video_bytes(client, completed)
        if not video_bytes:
            raise RuntimeError(f"Clipe MP4 baixado vazio para {request.shot_id}.")

        version_suffix = request.idempotency_key.split(":")[-1]
        media_dir = self._episode_media_dir(request.episode_id)
        out_path = media_dir / f"{request.shot_id}_{version_suffix}.mp4"
        out_path.write_bytes(video_bytes)
        sha256 = compute_file_sha256(out_path)

        inter_id = str(getattr(completed, "id", "") or f"vid_{request.shot_id}")
        cost_usd = round(float(dur_int) * self._video_rate_per_sec(), 6)
        coq = _infer_coq_from_idempotency_key(request.idempotency_key)
        recorded = self._record_finops_spend(
            episode_id=request.episode_id,
            shot_id=request.shot_id,
            cost_usd=cost_usd,
            coq_category=coq,
            model_id=self.settings.gemini_video_model,
            progress_ratio=0.60 if coq is CoQCategory.FIRST_PASS else 0.74,
        )
        return MediaArtifactResult(
            status=JobStatus.COMPLETED,
            asset_path=str(out_path),
            asset_sha256=sha256,
            remote_job_id=inter_id,
            interaction_id=inter_id,
            cost_usd=cost_usd,
            model_id=self.settings.gemini_video_model,
            recorded_in_finops=recorded,
        )

    def conversational_edit(self, request: ConversationalEditRequest) -> MediaArtifactResult:
        """Edição cirúrgica multi-turno em `M5` via `previous_interaction_id` (`REWORK`)."""
        if not request.previous_interaction_id.strip():
            raise ValueError("conversational_edit exige previous_interaction_id válido.")

        client = self._get_client()
        instruction = request.corrective_instruction.strip()
        if "keep everything else the same" not in instruction.lower():
            sep = "" if instruction.endswith((".", "!", "?")) else "."
            instruction = f"{instruction}{sep} Keep everything else the same."

        video_format: dict[str, Any] = {
            "type": "video",
            "delivery": "uri",
            "aspect_ratio": "9:16",
            "resolution": self.settings.gemini_video_resolution,
        }
        try:
            interaction = client.interactions.create(
                model=self.settings.gemini_video_model,
                input=[{"type": "text", "text": instruction}],
                previous_interaction_id=request.previous_interaction_id,
                response_format=video_format,
                background=True,
            )
        except Exception as exc:
            if _is_timeout_exception(exc):
                raise ProviderTimeoutError(
                    f"Timeout ao submeter conversational_edit ({request.shot_id}): {exc}",
                    remote_job_id=None,
                ) from exc
            raise

        completed = self._poll_until_completed(client, interaction)
        video_bytes = self._extract_and_download_video_bytes(client, completed)
        if not video_bytes:
            raise RuntimeError(f"Clipe editado vazio para {request.shot_id}.")

        version_suffix = request.idempotency_key.split(":")[-1]
        media_dir = self._episode_media_dir(request.episode_id)
        out_path = media_dir / f"{request.shot_id}_edit_{version_suffix}.mp4"
        out_path.write_bytes(video_bytes)
        sha256 = compute_file_sha256(out_path)

        inter_id = str(getattr(completed, "id", "") or f"edit_{request.shot_id}")
        cost_usd = round(
            self.settings.gemini_conversational_edit_default_sec * self._video_rate_per_sec(),
            6,
        )
        recorded = self._record_finops_spend(
            episode_id=request.episode_id,
            shot_id=request.shot_id,
            cost_usd=cost_usd,
            coq_category=CoQCategory.REWORK,
            model_id=self.settings.gemini_video_model,
            progress_ratio=0.72,
        )
        return MediaArtifactResult(
            status=JobStatus.COMPLETED,
            asset_path=str(out_path),
            asset_sha256=sha256,
            remote_job_id=inter_id,
            interaction_id=inter_id,
            cost_usd=cost_usd,
            model_id=self.settings.gemini_video_model,
            recorded_in_finops=recorded,
        )

    def reconcile_job(
        self,
        *,
        episode_id: str,
        shot_id: str,
        idempotency_key: str,
        remote_job_id: str | None,
    ) -> MediaArtifactResult:
        """Consulta `remote_job_id` para destravar `UNKNOWN` sem disparar nova geração paga."""
        if not remote_job_id or not remote_job_id.strip():
            return MediaArtifactResult(
                status=JobStatus.FAILED,
                asset_path=None,
                asset_sha256=None,
                remote_job_id=remote_job_id,
                cost_usd=0.0,
                model_id=self.settings.gemini_video_model,
            )

        client = self._get_client()
        try:
            interaction = self._get_interaction(client, remote_job_id.strip())
        except Exception as exc:
            if _is_timeout_exception(exc):
                raise ProviderTimeoutError(
                    f"Timeout durante reconcile_job para {remote_job_id}: {exc}",
                    remote_job_id=remote_job_id,
                ) from exc
            return MediaArtifactResult(
                status=JobStatus.FAILED,
                asset_path=None,
                asset_sha256=None,
                remote_job_id=remote_job_id,
                cost_usd=0.0,
                model_id=self.settings.gemini_video_model,
            )

        status = str(getattr(interaction, "status", "") or "").lower()
        if status in {"failed", "cancelled"}:
            return MediaArtifactResult(
                status=JobStatus.FAILED,
                asset_path=None,
                asset_sha256=None,
                remote_job_id=remote_job_id,
                cost_usd=0.0,
                model_id=self.settings.gemini_video_model,
            )

        if status != "completed":
            interaction = self._poll_until_completed(client, interaction)

        is_keyframe = "M3_KF" in idempotency_key.upper() or getattr(
            interaction, "output_image", None
        ) is not None
        media_dir = self._episode_media_dir(episode_id)
        coq = _infer_coq_from_idempotency_key(idempotency_key)

        if is_keyframe and getattr(interaction, "output_video", None) is None:
            img_bytes = self._extract_image_bytes(client, interaction)
            out_path = media_dir / f"{shot_id}_reconciled_keyframe.png"
            out_path.write_bytes(img_bytes)
            sha = compute_file_sha256(out_path)
            cost_usd = round(self.settings.gemini_image_cost_usd, 6)
            model_id = self.settings.gemini_image_model
        else:
            vid_bytes = self._extract_and_download_video_bytes(client, interaction)
            out_path = media_dir / f"{shot_id}_reconciled.mp4"
            out_path.write_bytes(vid_bytes)
            sha = compute_file_sha256(out_path)
            cost_usd = round(
                self.settings.gemini_conversational_edit_default_sec * self._video_rate_per_sec(),
                6,
            )
            model_id = self.settings.gemini_video_model

        recorded = self._record_finops_spend(
            episode_id=episode_id,
            shot_id=shot_id,
            cost_usd=cost_usd,
            coq_category=coq,
            model_id=model_id,
            progress_ratio=0.60,
        )
        inter_id = str(getattr(interaction, "id", "") or remote_job_id)
        return MediaArtifactResult(
            status=JobStatus.COMPLETED,
            asset_path=str(out_path),
            asset_sha256=sha,
            remote_job_id=inter_id,
            interaction_id=inter_id,
            cost_usd=cost_usd,
            model_id=model_id,
            recorded_in_finops=recorded,
        )
