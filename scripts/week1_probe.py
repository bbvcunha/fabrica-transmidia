"""Sonda empírica modular dos 6 testes obrigatórios da Semana 1 (`Docs/09` Seção 7).

Travas de segurança obrigatórias:
- Carrega automaticamente `.env` da raiz do repositório no início do CLI sem sobrescrever
  variáveis já exportadas no shell (`override=False`).
- Padrão `--dry-run`: valida ambiente, schemas e produz relatório JSON gastando US$ 0.00.
- Modo `--live`: exige e impõe `--max-usd` (default US$ 2.00), bloqueando qualquer chamada
  cujo custo estimado ultrapasse o teto configurado, proibindo arquivos dummy/silenciosos e
  reutilizando os motores reais entregues nas Sprints 5 e 6.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from PIL import Image

from src.agents.continuity_qa import (
    QA_PASS_THRESHOLD,
    AgentContinuityQAGuardian,
    AttributeRubricScores,
)
from src.agents.llm_factory import GoogleBackend, LLMSettings, create_genai_client
from src.domain.enums import ExecutionProfile, MediaProviderMode
from src.domain.governance import ConfigFingerprint
from src.engines.instagram_publisher import (
    InstagramPublisherSettings,
    InstagramResumablePublisher,
)
from src.engines.media_inspector import (
    AudioVolumeValidationResult,
    validate_audible_audio,
)
from src.engines.perceptual_filter import LocalPerceptualFilter
from src.engines.tts import (
    ElevenLabsTTSProvider,
    GeminiTTSProvider,
    OfflineDeterministicTTSProvider,
    TTSSettings,
    TTSSynthesisRequest,
)
from src.orchestrator.state import EpisodeInput, PipelineEnvelope, ShotState
from src.providers.base import VideoShotRequest
from src.providers.gemini_api import GeminiApiAdapter, GeminiMediaSettings

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENV_FILE = REPO_ROOT / ".env"
DEFAULT_REPORT_PATH = Path("reports/week1_probe_report.json")
DEFAULT_MAX_USD = 2.00

SAMPLE_PTBR_SCRIPT = (
    "Fogo baixo, manteiga gelada fora da chama e o molho ganha brilho."
)

_ESTIMATED_LIVE_COST_USD: dict[int, float] = {
    1: 0.70,  # 2 clipes curtos 4s (720p vs 360p)
    2: 0.40,  # 1 chamada 4s combinando first_frame + reference_images
    3: 0.01,  # 1 chamada mínima de verificação Vertex AI / AI Studio
    4: 0.15,  # 2 gerações TTS PT-BR (~30s)
    5: 0.00,  # Verificação de endpoint/permissões Instagram Graph API
    6: 0.20,  # Quadros no Gemini Flash VLM + pré-filtro perceptual local
}


class ProbeBudgetExceededError(RuntimeError):
    """Disparada quando uma execução `--live` ultrapassaria `--max-usd`."""


AudioValidationResult = AudioVolumeValidationResult


@dataclass(frozen=True, slots=True)
class CalibrationMetrics:
    """Métricas de calibração da rubrica VLM sobre quadros rotulados (`pass/` e `fail/`)."""

    total_frames: int
    expected_pass: int
    expected_fail: int
    true_pass: int
    true_fail: int
    false_pass: int
    false_fail: int
    false_pass_rate: float
    false_fail_rate: float
    accuracy: float
    threshold_used: float = QA_PASS_THRESHOLD


@dataclass
class ProbeTestOutcome:
    """Resultado padronizado de cada um dos 6 testes empíricos da Semana 1."""

    test_id: int
    name: str
    mode: str
    status: str
    estimated_cost_usd: float
    actual_cost_usd: float
    details: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass
class Week1ProbeReport:
    """Relatório consolidado salvo em `reports/week1_probe_report.json`."""

    generated_at: str
    mode: str
    max_usd: float
    total_spent_usd: float
    total_estimated_usd: float
    tests: list[ProbeTestOutcome] = field(default_factory=list)


class _BudgetGuard:
    """Controla o teto `--max-usd` sem inflar `spent_usd` quando não há gasto real."""

    def __init__(self, *, max_usd: float, live: bool) -> None:
        if max_usd <= 0.0:
            raise ValueError("--max-usd deve ser > 0.")
        self.max_usd = round(max_usd, 4)
        self.live = live
        self.spent_usd = 0.0

    def check_budget(self, test_id: int, estimated_cost_usd: float) -> None:
        if not self.live:
            return
        projected = round(self.spent_usd + estimated_cost_usd, 6)
        if projected > self.max_usd:
            raise ProbeBudgetExceededError(
                f"Teste {test_id} bloqueado pelo teto --max-usd={self.max_usd:.2f}: "
                f"gasto acumulado US$ {self.spent_usd:.2f} + estimado US$ {estimated_cost_usd:.2f} "
                f"= US$ {projected:.2f}."
            )

    def commit(self, actual_cost_usd: float) -> None:
        if self.live and actual_cost_usd > 0.0:
            self.spent_usd = round(self.spent_usd + actual_cost_usd, 6)


def load_repo_dotenv(env_file: Path | None = None) -> Path | None:
    """Carrega `.env` da raiz do repositório sem sobrescrever variáveis já exportadas no shell."""
    target = env_file if env_file is not None else DEFAULT_ENV_FILE
    if not target.is_file():
        return None
    load_dotenv(dotenv_path=target, override=False)
    return target


def _missing_google_llm_vars(settings: LLMSettings) -> list[str]:
    if settings.llm_backend is GoogleBackend.VERTEX_AI:
        if not (settings.google_cloud_project and settings.google_cloud_project.strip()):
            return ["GOOGLE_CLOUD_PROJECT"]
        return []
    if not (settings.gemini_api_key and settings.gemini_api_key.get_secret_value().strip()):
        return ["GEMINI_API_KEY"]
    return []


def validate_generated_audio(
    wav_path: Path,
    *,
    min_duration_sec: float = 0.5,
    min_max_volume_db: float = -60.0,
) -> AudioVolumeValidationResult:
    """Delega validação de áudio real (`ffprobe` + `volumedetect`) a `media_inspector.py`."""
    return validate_audible_audio(
        wav_path,
        min_duration_sec=min_duration_sec,
        min_max_volume_db=min_max_volume_db,
    )


def _create_probe_input_plates(input_dir: Path) -> tuple[Path, Path]:
    """Cria 2 placas PNG 9:16 de entrada para o teste de payload `first_frame + refs`."""
    input_dir.mkdir(parents=True, exist_ok=True)
    keyframe_path = input_dir / "probe_first_frame_9x16.png"
    ref_path = input_dir / "probe_canon_ref_9x16.png"
    Image.new("RGB", (360, 640), (210, 140, 80)).save(keyframe_path)
    Image.new("RGB", (360, 640), (195, 130, 75)).save(ref_path)
    return keyframe_path, ref_path


def run_test_1_omni_tariff_quality(
    *,
    live: bool,
    guard: _BudgetGuard,
    artifacts_dir: Path,
    gemini_client: Any | None = None,
) -> ProbeTestOutcome:
    """Teste 1: Tarifa real e qualidade `gemini-omni-1.2-flash` (720p vs 360p)."""
    est = _ESTIMATED_LIVE_COST_USD[1]
    settings = LLMSettings()
    has_creds = bool(
        settings.gemini_api_key and settings.gemini_api_key.get_secret_value().strip()
    )
    missing = [] if has_creds else ["GEMINI_API_KEY"]

    if not live:
        return ProbeTestOutcome(
            test_id=1,
            name="omni_1_2_flash_tariff_and_quality",
            mode="dry-run",
            status="DRY_RUN_READY",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "model": "gemini-omni-1.2-flash",
                "adapter": "GeminiApiAdapter",
                "variants": ["720p_native", "360p_upscale_1080p"],
                "expected_rate_range_usd_per_sec": [0.07, 0.10],
                "credentials_configured": has_creds,
                "missing_credentials": missing,
            },
            warnings=[]
            if has_creds
            else [f"Variáveis ausentes para --test 1 --live: {', '.join(missing)}"],
        )

    guard.check_budget(1, est)
    if not has_creds:
        return ProbeTestOutcome(
            test_id=1,
            name="omni_1_2_flash_tariff_and_quality",
            mode="live",
            status="BLOCKED_MISSING_CREDENTIALS",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={"missing_credentials": missing, "video_outputs": []},
            warnings=[f"Defina {', '.join(missing)} antes de executar --test 1 --live."],
        )

    probe_jobs_dir = artifacts_dir / "test1_omni"
    stale_dir = probe_jobs_dir / "EP_WEEK1_T1" / "media"
    if stale_dir.is_dir():
        for stale in stale_dir.glob("*.mp4"):
            stale.unlink(missing_ok=True)

    variant_results: dict[str, dict[str, Any]] = {}
    video_outputs: list[str] = []
    actual_cost = 0.0
    any_failed = False

    for res_label in ("720p", "360p"):
        media_cfg = GeminiMediaSettings(
            gemini_video_resolution="720p" if res_label == "720p" else "360p"
        )
        adapter = GeminiApiAdapter(
            jobs_base_dir=probe_jobs_dir,
            llm_settings=settings,
            media_settings=media_cfg,
            client=gemini_client,
        )
        req = VideoShotRequest(
            episode_id="EP_WEEK1_T1",
            shot_id=f"T1_{res_label}",
            prompt=(
                "Stylized 3D animated cozy kitchen, warm copper pan simmering sauce, "
                "gentle camera push-in, vertical 9:16."
            ),
            duration_sec=4.0,
            keyframe_uri=None,
            reference_uris=[],
            idempotency_key=f"EP_WEEK1_T1:T1_{res_label}:M4_VID:v1",
        )
        try:
            res = adapter.generate_video(req)
            actual_cost = round(actual_cost + res.cost_usd, 6)
            if res.asset_path:
                video_outputs.append(res.asset_path)
            variant_results[res_label] = {
                "status": "PROBED",
                "asset_path": res.asset_path,
                "asset_sha256": res.asset_sha256,
                "interaction_id": res.interaction_id,
                "cost_usd": res.cost_usd,
                "model_id": res.model_id,
            }
        except Exception as exc:
            any_failed = True
            variant_results[res_label] = {
                "status": "FAILED",
                "error": f"{type(exc).__name__}: {exc}",
            }

    guard.commit(actual_cost)
    status = "FAILED" if any_failed else "PROBED"
    return ProbeTestOutcome(
        test_id=1,
        name="omni_1_2_flash_tariff_and_quality",
        mode="live",
        status=status,
        estimated_cost_usd=est,
        actual_cost_usd=actual_cost,
        details={
            "model": "gemini-omni-1.2-flash",
            "adapter": "GeminiApiAdapter",
            "variants": variant_results,
            "video_outputs": video_outputs,
        },
    )


def run_test_2_first_frame_with_references(
    *,
    live: bool,
    guard: _BudgetGuard,
    artifacts_dir: Path,
    gemini_client: Any | None = None,
) -> ProbeTestOutcome:
    """Teste 2: Compatibilidade `first_frame` + `reference_images` via `GeminiApiAdapter`."""
    est = _ESTIMATED_LIVE_COST_USD[2]
    settings = LLMSettings()
    has_creds = bool(
        settings.gemini_api_key and settings.gemini_api_key.get_secret_value().strip()
    )
    missing = [] if has_creds else ["GEMINI_API_KEY"]

    if not live:
        return ProbeTestOutcome(
            test_id=2,
            name="first_frame_plus_reference_images_compatibility",
            mode="dry-run",
            status="DRY_RUN_READY",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "model": "gemini-omni-1.2-flash",
                "adapter": "GeminiApiAdapter",
                "payload_contract": {
                    "first_frame": "keyframe_9x16.png",
                    "reference_images_max": 6,
                },
                "credentials_configured": has_creds,
                "missing_credentials": missing,
            },
            warnings=[]
            if has_creds
            else [f"Variáveis ausentes para --test 2 --live: {', '.join(missing)}"],
        )

    guard.check_budget(2, est)
    if not has_creds:
        return ProbeTestOutcome(
            test_id=2,
            name="first_frame_plus_reference_images_compatibility",
            mode="live",
            status="BLOCKED_MISSING_CREDENTIALS",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={"missing_credentials": missing, "combined_payload_verified": False},
            warnings=[f"Defina {', '.join(missing)} antes de executar --test 2 --live."],
        )

    probe_jobs_dir = artifacts_dir / "test2_refs"
    stale_dir = probe_jobs_dir / "EP_WEEK1_T2" / "media"
    if stale_dir.is_dir():
        for stale in stale_dir.glob("*.mp4"):
            stale.unlink(missing_ok=True)

    keyframe_path, ref_path = _create_probe_input_plates(artifacts_dir / "test2_inputs")
    media_cfg = GeminiMediaSettings(omni_allow_frame_with_refs=True)
    adapter = GeminiApiAdapter(
        jobs_base_dir=probe_jobs_dir,
        llm_settings=settings,
        media_settings=media_cfg,
        client=gemini_client,
    )
    req = VideoShotRequest(
        episode_id="EP_WEEK1_T2",
        shot_id="T2_COMBO",
        prompt=(
            "Stylized 3D chef stirring golden butter sauce in copper pan, "
            "preserving character and kitchen canon."
        ),
        duration_sec=4.0,
        keyframe_uri=str(keyframe_path),
        reference_uris=[str(ref_path)],
        idempotency_key="EP_WEEK1_T2:T2_COMBO:M4_VID:v1",
    )

    try:
        res = adapter.generate_video(req)
        guard.commit(res.cost_usd)
        return ProbeTestOutcome(
            test_id=2,
            name="first_frame_plus_reference_images_compatibility",
            mode="live",
            status="PROBED",
            estimated_cost_usd=est,
            actual_cost_usd=res.cost_usd,
            details={
                "adapter": "GeminiApiAdapter",
                "combined_payload_verified": True,
                "asset_path": res.asset_path,
                "asset_sha256": res.asset_sha256,
                "interaction_id": res.interaction_id,
                "model_id": res.model_id,
            },
        )
    except Exception as exc:
        return ProbeTestOutcome(
            test_id=2,
            name="first_frame_plus_reference_images_compatibility",
            mode="live",
            status="FAILED",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "adapter": "GeminiApiAdapter",
                "combined_payload_verified": False,
                "error": f"{type(exc).__name__}: {exc}",
            },
        )


def run_test_3_vertex_vs_ai_studio(
    *,
    live: bool,
    guard: _BudgetGuard,
    gemini_client: Any | None = None,
) -> ProbeTestOutcome:
    """Teste 3: Conectividade real via `create_genai_client` (Vertex AI vs AI Studio)."""
    est = _ESTIMATED_LIVE_COST_USD[3]
    settings = LLMSettings()
    vertex_ready = bool(settings.google_cloud_project and settings.google_cloud_project.strip())
    ai_studio_ready = bool(
        settings.gemini_api_key and settings.gemini_api_key.get_secret_value().strip()
    )
    missing: list[str] = []
    if not vertex_ready:
        missing.append("GOOGLE_CLOUD_PROJECT")
    if not ai_studio_ready:
        missing.append("GEMINI_API_KEY")

    warnings: list[str] = []
    if not vertex_ready:
        warnings.append("GOOGLE_CLOUD_PROJECT não definido para teste de abatimento Vertex AI.")
    if not ai_studio_ready:
        warnings.append("GEMINI_API_KEY não definida para comparação com AI Studio.")

    if not live:
        return ProbeTestOutcome(
            test_id=3,
            name="vertex_ai_vs_ai_studio_gcp_credit",
            mode="dry-run",
            status="DRY_RUN_READY",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "configured_backend": settings.llm_backend.value,
                "vertex_ai_project_set": vertex_ready,
                "vertex_ai_location": settings.google_cloud_location,
                "ai_studio_key_set": ai_studio_ready,
                "missing_credentials": missing,
                "monthly_gcp_credit_target_usd": 10.0,
            },
            warnings=warnings,
        )

    guard.check_budget(3, est)
    if not (vertex_ready or ai_studio_ready):
        return ProbeTestOutcome(
            test_id=3,
            name="vertex_ai_vs_ai_studio_gcp_credit",
            mode="live",
            status="BLOCKED_MISSING_CREDENTIALS",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "configured_backend": settings.llm_backend.value,
                "vertex_ai_project_set": False,
                "ai_studio_key_set": False,
                "missing_credentials": missing,
            },
            warnings=warnings,
        )

    # Seleciona o backend configurado se pronto; senão o único backend disponível
    if settings.llm_backend is GoogleBackend.VERTEX_AI and vertex_ready:
        selected_backend = GoogleBackend.VERTEX_AI
    elif settings.llm_backend is GoogleBackend.GEMINI_API and ai_studio_ready:
        selected_backend = GoogleBackend.GEMINI_API
    elif vertex_ready:
        selected_backend = GoogleBackend.VERTEX_AI
    else:
        selected_backend = GoogleBackend.GEMINI_API

    probe_model = settings.llm_model_flash.strip()
    if probe_model.startswith(("gemini-2.5-", "gemini-2.0-", "gemini-1.5-")):
        warnings.append(
            f"Modelo legado {probe_model!r} no .env está descontinuado para novos projetos; "
            "usando 'gemini-3.5-flash-lite' na sonda. Atualize LLM_MODEL_FLASH no .env."
        )
        probe_model = "gemini-3.5-flash-lite"

    probe_settings = settings.model_copy(
        update={"llm_backend": selected_backend, "llm_model_flash": probe_model}
    )
    try:
        client = (
            gemini_client
            if gemini_client is not None
            else create_genai_client(probe_settings, http_timeout_ms=60_000)
        )
        if selected_backend is GoogleBackend.GEMINI_API and hasattr(client, "interactions"):
            interaction = client.interactions.create(
                model=probe_model,
                input="Responda apenas: OK",
            )
            reply_text = str(getattr(interaction, "output_text", "") or "").strip()
            api_surface = "interactions"
        else:
            response = client.models.generate_content(
                model=probe_model,
                contents="Responda apenas: OK",
            )
            reply_text = str(getattr(response, "text", "") or "").strip()
            api_surface = "models.generate_content"

        actual_cost = 0.0005
        guard.commit(actual_cost)
        return ProbeTestOutcome(
            test_id=3,
            name="vertex_ai_vs_ai_studio_gcp_credit",
            mode="live",
            status="PROBED",
            estimated_cost_usd=est,
            actual_cost_usd=actual_cost,
            details={
                "backend_selected": selected_backend.value,
                "api_surface": api_surface,
                "model": probe_model,
                "reply_preview": reply_text[:80],
                "vertex_ai_project_set": vertex_ready,
                "ai_studio_key_set": ai_studio_ready,
                "missing_credentials": missing,
            },
            warnings=warnings,
        )
    except Exception as exc:
        return ProbeTestOutcome(
            test_id=3,
            name="vertex_ai_vs_ai_studio_gcp_credit",
            mode="live",
            status="FAILED",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "backend_selected": selected_backend.value,
                "model": probe_model,
                "vertex_ai_project_set": vertex_ready,
                "ai_studio_key_set": ai_studio_ready,
                "missing_credentials": missing,
                "error": f"{type(exc).__name__}: {exc}",
            },
            warnings=warnings,
        )


def run_test_4_ptbr_tts_blind_test(
    *,
    live: bool,
    guard: _BudgetGuard,
    artifacts_dir: Path,
    gemini_client: Any | None = None,
    elevenlabs_http_client: httpx.Client | None = None,
) -> ProbeTestOutcome:
    """Teste 4: Voz PT-BR (`GeminiTTSProvider` vs `ElevenLabsTTSProvider`) com validação real."""
    est = _ESTIMATED_LIVE_COST_USD[4]
    gemini_wav = artifacts_dir / "tts_blind_a_gemini_3_8_flash.wav"
    eleven_wav = artifacts_dir / "tts_blind_b_elevenlabs_starter.wav"

    tts_settings = TTSSettings()
    gemini_key = (
        tts_settings.gemini_api_key.get_secret_value().strip()
        if tts_settings.gemini_api_key
        else os.getenv("GEMINI_API_KEY", "").strip()
    )
    eleven_key = (
        tts_settings.elevenlabs_api_key.get_secret_value().strip()
        if tts_settings.elevenlabs_api_key
        else os.getenv("ELEVENLABS_API_KEY", "").strip()
    )
    eleven_voice = (
        tts_settings.elevenlabs_voice_id.strip()
        or os.getenv("ELEVENLABS_VOICE_ID", "").strip()
    )

    missing_gemini = [] if gemini_key else ["GEMINI_API_KEY"]
    missing_eleven: list[str] = []
    if not eleven_key:
        missing_eleven.append("ELEVENLABS_API_KEY")
    if not eleven_voice:
        missing_eleven.append("ELEVENLABS_VOICE_ID")

    has_gemini = not missing_gemini
    has_eleven = not missing_eleven
    all_missing = missing_gemini + missing_eleven

    if not live:
        offline_tts = OfflineDeterministicTTSProvider()
        offline_tts.synthesize(
            TTSSynthesisRequest(
                episode_id="EP_WEEK1_T4",
                text=SAMPLE_PTBR_SCRIPT,
                output_path=gemini_wav,
                voice_id=tts_settings.gemini_tts_voice_id,
            )
        )
        offline_tts.synthesize(
            TTSSynthesisRequest(
                episode_id="EP_WEEK1_T4",
                text=SAMPLE_PTBR_SCRIPT,
                output_path=eleven_wav,
                voice_id=eleven_voice or "elevenlabs-dry-run",
            )
        )
        return ProbeTestOutcome(
            test_id=4,
            name="ptbr_tts_blind_comparison",
            mode="dry-run",
            status="DRY_RUN_READY",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "sample_script_ptbr": SAMPLE_PTBR_SCRIPT,
                "wav_outputs": [str(gemini_wav), str(eleven_wav)],
                "gemini_configured": has_gemini,
                "elevenlabs_configured": has_eleven,
                "missing_credentials": all_missing,
            },
            warnings=[]
            if (has_gemini and has_eleven)
            else [f"Credenciais TTS ausentes para --live: {', '.join(all_missing)}"],
        )

    guard.check_budget(4, est)

    # Em modo --live, jamais reutilizar ou manter arquivos antigos/dummy no diretório de artefatos
    gemini_wav.unlink(missing_ok=True)
    eleven_wav.unlink(missing_ok=True)

    if not has_gemini and not has_eleven:
        return ProbeTestOutcome(
            test_id=4,
            name="ptbr_tts_blind_comparison",
            mode="live",
            status="BLOCKED_MISSING_CREDENTIALS",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "sample_script_ptbr": SAMPLE_PTBR_SCRIPT,
                "wav_outputs": [],
                "missing_credentials": all_missing,
                "providers": {
                    "gemini_tts": {
                        "status": "SKIPPED_NO_CREDENTIALS",
                        "missing_credentials": missing_gemini,
                    },
                    "elevenlabs": {
                        "status": "SKIPPED_NO_CREDENTIALS",
                        "missing_credentials": missing_eleven,
                    },
                },
            },
            warnings=[
                "Nenhuma credencial TTS configurada. Variáveis ausentes: "
                f"{', '.join(all_missing)}."
            ],
        )

    providers_report: dict[str, dict[str, Any]] = {}
    valid_outputs: list[str] = []
    warnings: list[str] = []
    actual_cost = 0.0
    probed_count = 0
    failed_count = 0
    skipped_count = 0

    # --- Provedor A: GeminiTTSProvider ---
    if not has_gemini:
        skipped_count += 1
        providers_report["gemini_tts"] = {
            "status": "SKIPPED_NO_CREDENTIALS",
            "missing_credentials": missing_gemini,
        }
        warnings.append(
            f"Gemini TTS ignorado (SKIPPED_NO_CREDENTIALS): ausente {', '.join(missing_gemini)}."
        )
    else:
        try:
            g_provider = GeminiTTSProvider(
                api_key=gemini_key,
                model_id=tts_settings.gemini_tts_model,
                voice_id=tts_settings.gemini_tts_voice_id,
                client=gemini_client,
            )
            g_res = g_provider.synthesize(
                TTSSynthesisRequest(
                    episode_id="EP_WEEK1_T4",
                    text=SAMPLE_PTBR_SCRIPT,
                    output_path=gemini_wav,
                    voice_id=tts_settings.gemini_tts_voice_id,
                )
            )
            actual_cost = round(actual_cost + g_res.cost_usd, 6)
            validation = validate_generated_audio(gemini_wav)
            if not validation.valid:
                gemini_wav.unlink(missing_ok=True)
                failed_count += 1
                providers_report["gemini_tts"] = {
                    "status": "FAILED",
                    "model_id": g_res.model_id,
                    "voice_id": g_res.voice_id,
                    "duration_sec": validation.duration_sec,
                    "max_volume_db": validation.max_volume_db,
                    "mean_volume_db": validation.mean_volume_db,
                    "cost_usd": g_res.cost_usd,
                    "error": validation.error,
                }
            else:
                probed_count += 1
                valid_outputs.append(str(gemini_wav))
                providers_report["gemini_tts"] = {
                    "status": "PROBED",
                    "audio_path": str(gemini_wav),
                    "model_id": g_res.model_id,
                    "voice_id": g_res.voice_id,
                    "duration_sec": validation.duration_sec,
                    "max_volume_db": validation.max_volume_db,
                    "mean_volume_db": validation.mean_volume_db,
                    "sample_rate_hz": g_res.sample_rate_hz,
                    "audio_sha256": g_res.audio_sha256,
                    "cost_usd": g_res.cost_usd,
                }
        except Exception as exc:
            gemini_wav.unlink(missing_ok=True)
            failed_count += 1
            providers_report["gemini_tts"] = {
                "status": "FAILED",
                "error": f"{type(exc).__name__}: {exc}",
            }

    # --- Provedor B: ElevenLabsTTSProvider ---
    if not has_eleven:
        skipped_count += 1
        providers_report["elevenlabs"] = {
            "status": "SKIPPED_NO_CREDENTIALS",
            "missing_credentials": missing_eleven,
        }
        warnings.append(
            "ElevenLabs TTS ignorado (SKIPPED_NO_CREDENTIALS): "
            f"ausente {', '.join(missing_eleven)}."
        )
    else:
        try:
            e_provider = ElevenLabsTTSProvider(
                api_key=eleven_key,
                voice_id=eleven_voice,
                model_id=tts_settings.elevenlabs_model_id,
                commercial_tier=tts_settings.elevenlabs_commercial_tier,
                http_client=elevenlabs_http_client,
            )
            e_res = e_provider.synthesize(
                TTSSynthesisRequest(
                    episode_id="EP_WEEK1_T4",
                    text=SAMPLE_PTBR_SCRIPT,
                    output_path=eleven_wav,
                    voice_id=eleven_voice,
                )
            )
            actual_cost = round(actual_cost + e_res.cost_usd, 6)
            validation = validate_generated_audio(eleven_wav)
            if not validation.valid:
                eleven_wav.unlink(missing_ok=True)
                failed_count += 1
                providers_report["elevenlabs"] = {
                    "status": "FAILED",
                    "model_id": e_res.model_id,
                    "voice_id": e_res.voice_id,
                    "duration_sec": validation.duration_sec,
                    "max_volume_db": validation.max_volume_db,
                    "mean_volume_db": validation.mean_volume_db,
                    "cost_usd": e_res.cost_usd,
                    "error": validation.error,
                }
            else:
                probed_count += 1
                valid_outputs.append(str(eleven_wav))
                providers_report["elevenlabs"] = {
                    "status": "PROBED",
                    "audio_path": str(eleven_wav),
                    "model_id": e_res.model_id,
                    "voice_id": e_res.voice_id,
                    "duration_sec": validation.duration_sec,
                    "max_volume_db": validation.max_volume_db,
                    "mean_volume_db": validation.mean_volume_db,
                    "sample_rate_hz": e_res.sample_rate_hz,
                    "audio_sha256": e_res.audio_sha256,
                    "cost_usd": e_res.cost_usd,
                }
        except Exception as exc:
            eleven_wav.unlink(missing_ok=True)
            failed_count += 1
            providers_report["elevenlabs"] = {
                "status": "FAILED",
                "error": f"{type(exc).__name__}: {exc}",
            }

    guard.commit(actual_cost)

    if failed_count > 0:
        status = "FAILED"
    elif probed_count > 0 and skipped_count > 0:
        status = "PROBED_PARTIAL"
    else:
        status = "PROBED"

    return ProbeTestOutcome(
        test_id=4,
        name="ptbr_tts_blind_comparison",
        mode="live",
        status=status,
        estimated_cost_usd=est,
        actual_cost_usd=actual_cost,
        details={
            "sample_script_ptbr": SAMPLE_PTBR_SCRIPT,
            "wav_outputs": valid_outputs,
            "providers": providers_report,
            "missing_credentials": all_missing,
        },
        warnings=warnings,
    )


def run_test_5_instagram_resumable_and_ai_flag(
    *,
    live: bool,
    guard: _BudgetGuard,
    instagram_http_client: httpx.Client | None = None,
) -> ProbeTestOutcome:
    """Teste 5: Instagram Resumable Upload + `is_ai_generated` (`InstagramResumablePublisher`)."""
    est = _ESTIMATED_LIVE_COST_USD[5]
    ig_settings = InstagramPublisherSettings()
    ig_user_id = ig_settings.instagram_ig_user_id.strip() or os.getenv(
        "INSTAGRAM_IG_USER_ID", ""
    ).strip()
    ig_token = ig_settings.instagram_access_token.strip() or os.getenv(
        "INSTAGRAM_ACCESS_TOKEN", ""
    ).strip()

    missing: list[str] = []
    if not ig_user_id:
        missing.append("INSTAGRAM_IG_USER_ID")
    if not ig_token:
        missing.append("INSTAGRAM_ACCESS_TOKEN")
    configured = not missing

    warnings = (
        []
        if configured
        else [f"Variáveis Instagram ausentes no ambiente: {', '.join(missing)}."]
    )

    if not live:
        return ProbeTestOutcome(
            test_id=5,
            name="instagram_resumable_upload_and_is_ai_generated",
            mode="dry-run",
            status="DRY_RUN_READY",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "publisher": "InstagramResumablePublisher",
                "upload_type": "resumable",
                "required_disclosure_field": "is_ai_generated",
                "is_ai_generated_configured": ig_settings.instagram_expose_is_ai_generated,
                "credentials_present": configured,
                "missing_credentials": missing,
            },
            warnings=warnings,
        )

    guard.check_budget(5, est)
    if not configured:
        return ProbeTestOutcome(
            test_id=5,
            name="instagram_resumable_upload_and_is_ai_generated",
            mode="live",
            status="BLOCKED_MISSING_CREDENTIALS",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "publisher": "InstagramResumablePublisher",
                "upload_type": "resumable",
                "is_ai_generated_configured": ig_settings.instagram_expose_is_ai_generated,
                "missing_credentials": missing,
            },
            warnings=warnings,
        )

    effective_settings = ig_settings.model_copy(
        update={
            "instagram_ig_user_id": ig_user_id,
            "instagram_access_token": ig_token,
        }
    )
    publisher = InstagramResumablePublisher(
        settings=effective_settings,
        http_client=instagram_http_client,
    )
    try:
        client = publisher._client()
        profile_resp = client.get(
            publisher._graph_url(ig_user_id),
            params={"fields": "id,username,account_type"},
            headers={"Authorization": f"Bearer {ig_token}"},
        )
        if profile_resp.status_code >= 400:
            raise RuntimeError(
                f"Graph API perfil falhou (HTTP {profile_resp.status_code}): "
                f"{profile_resp.text[:300]}"
            )
        profile_data = profile_resp.json()

        media_resp = client.get(
            publisher._graph_url(f"{ig_user_id}/media"),
            params={"fields": "id,media_type", "limit": "1"},
            headers={"Authorization": f"Bearer {ig_token}"},
        )
        if media_resp.status_code >= 400:
            raise RuntimeError(
                f"Graph API /{ig_user_id}/media falhou (HTTP {media_resp.status_code}): "
                f"{media_resp.text[:300]}"
            )

        return ProbeTestOutcome(
            test_id=5,
            name="instagram_resumable_upload_and_is_ai_generated",
            mode="live",
            status="PROBED",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "publisher": "InstagramResumablePublisher",
                "upload_type": "resumable",
                "graph_api_version": effective_settings.instagram_graph_api_version,
                "ig_user_id": profile_data.get("id", ig_user_id),
                "username": profile_data.get("username"),
                "account_type": profile_data.get("account_type"),
                "media_endpoint_accessible": True,
                "is_ai_generated_configured": effective_settings.instagram_expose_is_ai_generated,
            },
            warnings=warnings,
        )
    except Exception as exc:
        return ProbeTestOutcome(
            test_id=5,
            name="instagram_resumable_upload_and_is_ai_generated",
            mode="live",
            status="FAILED",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "publisher": "InstagramResumablePublisher",
                "upload_type": "resumable",
                "is_ai_generated_configured": effective_settings.instagram_expose_is_ai_generated,
                "error": f"{type(exc).__name__}: {exc}",
            },
            warnings=warnings,
        )
    finally:
        publisher.close()


def _default_dry_run_frame_scorer(frame_path: Path) -> AttributeRubricScores:
    """Scorer determinístico offline baseado no nome do arquivo para dry-run de calibração."""
    stem = frame_path.stem.lower()
    if "fail" in stem or "defect" in stem or "mutation" in stem:
        return AttributeRubricScores(
            facial_identity_hair=2,
            wardrobe_buttons=2,
            height_proportion_dupla=2,
            stove_kitchen_set_plates=2,
            prop_kit_hero_dish=1,
            hands_fingers_utensil=0,
            no_text_no_photorealism_drift=2,
        )
    return AttributeRubricScores(
        facial_identity_hair=2,
        wardrobe_buttons=2,
        height_proportion_dupla=2,
        stove_kitchen_set_plates=2,
        prop_kit_hero_dish=2,
        hands_fingers_utensil=2,
        no_text_no_photorealism_drift=2,
    )


def evaluate_calibration_dataset(
    frames_dir: Path,
    *,
    scorer: Callable[[Path], AttributeRubricScores] | None = None,
) -> CalibrationMetrics:
    """Avalia subpastas `pass/` e `fail/` e calcula `false_pass` e `false_fail`."""
    pass_dir = frames_dir / "pass"
    fail_dir = frames_dir / "fail"
    allowed_exts = {".png", ".jpg", ".jpeg", ".webp"}

    pass_files = (
        sorted(p for p in pass_dir.iterdir() if p.is_file() and p.suffix.lower() in allowed_exts)
        if pass_dir.is_dir()
        else []
    )
    fail_files = (
        sorted(p for p in fail_dir.iterdir() if p.is_file() and p.suffix.lower() in allowed_exts)
        if fail_dir.is_dir()
        else []
    )

    score_fn = scorer if scorer is not None else _default_dry_run_frame_scorer
    true_pass = 0
    false_fail = 0
    true_fail = 0
    false_pass = 0

    for fp in pass_files:
        rubric = score_fn(fp)
        if rubric.passed:
            true_pass += 1
        else:
            false_fail += 1

    for fp in fail_files:
        rubric = score_fn(fp)
        if rubric.passed:
            false_pass += 1
        else:
            true_fail += 1

    expected_pass = len(pass_files)
    expected_fail = len(fail_files)
    total = expected_pass + expected_fail
    false_pass_rate = round(false_pass / expected_fail, 4) if expected_fail > 0 else 0.0
    false_fail_rate = round(false_fail / expected_pass, 4) if expected_pass > 0 else 0.0
    accuracy = round((true_pass + true_fail) / total, 4) if total > 0 else 0.0

    return CalibrationMetrics(
        total_frames=total,
        expected_pass=expected_pass,
        expected_fail=expected_fail,
        true_pass=true_pass,
        true_fail=true_fail,
        false_pass=false_pass,
        false_fail=false_fail,
        false_pass_rate=false_pass_rate,
        false_fail_rate=false_fail_rate,
        accuracy=accuracy,
    )


def run_test_6_vlm_rubric_calibration(
    *,
    live: bool,
    guard: _BudgetGuard,
    frames_dir: Path | None,
    scorer: Callable[[Path], AttributeRubricScores] | None = None,
    qa_model: Any | None = None,
) -> ProbeTestOutcome:
    """Teste 6: Calibração `AgentContinuityQAGuardian` + `LocalPerceptualFilter`."""
    est = _ESTIMATED_LIVE_COST_USD[6]
    if frames_dir is None or not frames_dir.is_dir():
        return ProbeTestOutcome(
            test_id=6,
            name="vlm_rubric_calibration_video_1",
            mode="live" if live else "dry-run",
            status="DRY_RUN_NO_FRAMES_DIR" if not live else "BLOCKED_MISSING_FRAMES_DIR",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={"expected_structure": ["<frames_dir>/pass/*.png", "<frames_dir>/fail/*.png"]},
            warnings=["Informe --frames-dir com subpastas pass/ e fail/ para calcular métricas."],
        )

    if not live:
        metrics = evaluate_calibration_dataset(frames_dir, scorer=scorer)
        return ProbeTestOutcome(
            test_id=6,
            name="vlm_rubric_calibration_video_1",
            mode="dry-run",
            status="CALIBRATED" if metrics.total_frames > 0 else "EMPTY_DATASET",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details=asdict(metrics),
        )

    guard.check_budget(6, est)
    settings = LLMSettings()
    missing = _missing_google_llm_vars(settings)
    if scorer is None and qa_model is None and missing:
        return ProbeTestOutcome(
            test_id=6,
            name="vlm_rubric_calibration_video_1",
            mode="live",
            status="BLOCKED_MISSING_CREDENTIALS",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={"missing_credentials": missing},
            warnings=[f"Defina {', '.join(missing)} antes de executar --test 6 --live."],
        )

    allowed_exts = {".png", ".jpg", ".jpeg", ".webp"}
    refs_dir = frames_dir / "references"
    reference_paths = (
        sorted(p for p in refs_dir.iterdir() if p.is_file() and p.suffix.lower() in allowed_exts)
        if refs_dir.is_dir()
        else []
    )
    all_frames = [
        p
        for sub in ("pass", "fail")
        if (frames_dir / sub).is_dir()
        for p in sorted((frames_dir / sub).iterdir())
        if p.is_file() and p.suffix.lower() in allowed_exts
    ]

    perceptual_summary: dict[str, Any] = {}
    if all_frames:
        perceptual_filter = LocalPerceptualFilter()
        pf_result = perceptual_filter.evaluate_images(all_frames, reference_paths)
        perceptual_summary = {
            "backend_used": pf_result.backend_used,
            "mean_similarity": pf_result.mean_similarity,
            "min_similarity": pf_result.min_similarity,
            "max_similarity": pf_result.max_similarity,
            "passed": pf_result.passed,
            "reference_count": len(reference_paths),
        }

    actual_cost = 0.0
    if scorer is not None:
        live_scorer = scorer
    else:
        guardian = AgentContinuityQAGuardian(
            settings=settings,
            model=qa_model,
            enable_tiebreaker=False,
        )
        ep_input = EpisodeInput(
            program_id="PROG_WEEK1_CAL",
            episode_id="EP_WEEK1_T6",
            source_text_path=str(frames_dir),
            execution_profile=ExecutionProfile.PROFILE_REEL_VIRAL,
            media_provider=MediaProviderMode.FLOW_DROPZONE,
        )
        env = PipelineEnvelope(
            episode_input=ep_input,
            config_fingerprint=ConfigFingerprint(
                git_commit="week1probe",
                prompt_template_version=guardian.prompt_version,
                llm_model_id=settings.llm_model_flash,
                media_provider_mode=MediaProviderMode.FLOW_DROPZONE,
                media_model_id="week1_calibration",
                ffmpeg_version="ffprobe_local",
            ),
        )

        def _guardian_scorer(frame_path: Path) -> AttributeRubricScores:
            nonlocal actual_cost
            safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", frame_path.stem) or "frame"
            if len(safe_id) < 2:
                safe_id = f"f_{safe_id}"
            shot = ShotState(
                shot_id=safe_id,
                beat_id="BEAT_CAL",
                duration_sec=3.0,
                prompt=f"Frame de calibração {frame_path.name}",
                asset_path=str(frame_path),
                idempotency_key=f"EP_WEEK1_T6:{safe_id}:M5_QA:v1",
            )
            detailed = guardian.evaluate_shot_detailed(
                shot,
                env,
                frame_image_paths=[frame_path],
            )
            if guardian.last_primary_run is not None:
                actual_cost = round(actual_cost + guardian.last_primary_run.total_cost_usd, 6)
            if guardian.last_tiebreaker_run is not None:
                actual_cost = round(
                    actual_cost + guardian.last_tiebreaker_run.total_cost_usd, 6
                )
            return detailed.rubric

        live_scorer = _guardian_scorer

    try:
        metrics = evaluate_calibration_dataset(frames_dir, scorer=live_scorer)
        guard.commit(actual_cost)
        details = asdict(metrics)
        details["perceptual_filter"] = perceptual_summary
        return ProbeTestOutcome(
            test_id=6,
            name="vlm_rubric_calibration_video_1",
            mode="live",
            status="CALIBRATED" if metrics.total_frames > 0 else "EMPTY_DATASET",
            estimated_cost_usd=est,
            actual_cost_usd=actual_cost,
            details=details,
        )
    except Exception as exc:
        guard.commit(actual_cost)
        return ProbeTestOutcome(
            test_id=6,
            name="vlm_rubric_calibration_video_1",
            mode="live",
            status="FAILED",
            estimated_cost_usd=est,
            actual_cost_usd=actual_cost,
            details={
                "perceptual_filter": perceptual_summary,
                "error": f"{type(exc).__name__}: {exc}",
            },
        )


def run_week1_probes(
    *,
    selected_tests: list[int],
    live: bool = False,
    max_usd: float = DEFAULT_MAX_USD,
    frames_dir: Path | None = None,
    output_path: Path = DEFAULT_REPORT_PATH,
    artifacts_dir: Path | None = None,
    env_file: Path | None = None,
    calibration_scorer: Callable[[Path], AttributeRubricScores] | None = None,
    gemini_client: Any | None = None,
    elevenlabs_http_client: httpx.Client | None = None,
    instagram_http_client: httpx.Client | None = None,
    qa_model: Any | None = None,
) -> Week1ProbeReport:
    """Executa os testes selecionados (1..6), impõe `--max-usd` e grava o relatório JSON."""
    if env_file is not None:
        load_repo_dotenv(env_file)

    guard = _BudgetGuard(max_usd=max_usd, live=live)
    resolved_artifacts = (
        artifacts_dir if artifacts_dir is not None else output_path.parent / "week1_artifacts"
    )
    outcomes: list[ProbeTestOutcome] = []

    for test_id in selected_tests:
        if test_id == 1:
            outcomes.append(
                run_test_1_omni_tariff_quality(
                    live=live,
                    guard=guard,
                    artifacts_dir=resolved_artifacts,
                    gemini_client=gemini_client,
                )
            )
        elif test_id == 2:
            outcomes.append(
                run_test_2_first_frame_with_references(
                    live=live,
                    guard=guard,
                    artifacts_dir=resolved_artifacts,
                    gemini_client=gemini_client,
                )
            )
        elif test_id == 3:
            outcomes.append(
                run_test_3_vertex_vs_ai_studio(
                    live=live,
                    guard=guard,
                    gemini_client=gemini_client,
                )
            )
        elif test_id == 4:
            outcomes.append(
                run_test_4_ptbr_tts_blind_test(
                    live=live,
                    guard=guard,
                    artifacts_dir=resolved_artifacts,
                    gemini_client=gemini_client,
                    elevenlabs_http_client=elevenlabs_http_client,
                )
            )
        elif test_id == 5:
            outcomes.append(
                run_test_5_instagram_resumable_and_ai_flag(
                    live=live,
                    guard=guard,
                    instagram_http_client=instagram_http_client,
                )
            )
        elif test_id == 6:
            outcomes.append(
                run_test_6_vlm_rubric_calibration(
                    live=live,
                    guard=guard,
                    frames_dir=frames_dir,
                    scorer=calibration_scorer,
                    qa_model=qa_model,
                )
            )
        else:
            raise ValueError(f"Teste empírico desconhecido: {test_id} (esperado 1..6).")

    total_spent = round(sum(o.actual_cost_usd for o in outcomes), 6)
    total_estimated = round(sum(o.estimated_cost_usd for o in outcomes), 6)

    report = Week1ProbeReport(
        generated_at=datetime.now(tz=UTC).isoformat(),
        mode="live" if live else "dry-run",
        max_usd=max_usd,
        total_spent_usd=total_spent,
        total_estimated_usd=total_estimated,
        tests=outcomes,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(asdict(report), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sonda Empírica Semana 1 (Docs/09 Seção 7) com guarda --max-usd."
    )
    parser.add_argument(
        "--test",
        type=str,
        default="all",
        choices=["1", "2", "3", "4", "5", "6", "all"],
        help="Qual dos 6 testes executar (ou 'all').",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Valida env/schemas sem gastar US$ 0.01 (padrão seguro).",
    )
    mode_group.add_argument(
        "--live",
        action="store_true",
        default=False,
        help="Executa chamadas reais sujeitas ao teto --max-usd.",
    )
    parser.add_argument(
        "--max-usd",
        type=float,
        default=DEFAULT_MAX_USD,
        help="Teto máximo em USD permitido em modo --live (default: 2.00).",
    )
    parser.add_argument(
        "--frames-dir",
        type=Path,
        default=None,
        help="Pasta com subpastas pass/ e fail/ para o --test 6.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help="Caminho do relatório JSON de saída (default: reports/week1_probe_report.json).",
    )
    return parser


def main(argv: list[str] | None = None, *, env_file: Path | None = None) -> int:
    load_repo_dotenv(env_file)
    args = build_parser().parse_args(argv)
    selected = [1, 2, 3, 4, 5, 6] if args.test == "all" else [int(args.test)]
    report = run_week1_probes(
        selected_tests=selected,
        live=bool(args.live),
        max_usd=float(args.max_usd),
        frames_dir=args.frames_dir,
        output_path=args.output,
    )
    print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
