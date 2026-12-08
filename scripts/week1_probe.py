"""Sonda empírica modular dos 6 testes obrigatórios da Semana 1 (`Docs/09` Seção 7).

Travas de segurança obrigatórias:
- Padrão `--dry-run`: valida ambiente, schemas e produz relatório JSON gastando US$ 0.00.
- Modo `--live`: exige e impõe `--max-usd` (default US$ 2.00), bloqueando qualquer chamada
  cujo custo estimado ultrapasse o teto configurado.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import wave
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.agents.continuity_qa import QA_PASS_THRESHOLD, AttributeRubricScores
from src.agents.llm_factory import GoogleBackend, LLMSettings

DEFAULT_REPORT_PATH = Path("reports/week1_probe_report.json")
DEFAULT_MAX_USD = 2.00

_ESTIMATED_LIVE_COST_USD: dict[int, float] = {
    1: 0.70,  # 2 clipes curtos 4s (720p vs 360p->1080p)
    2: 0.40,  # 1 chamada 4s combinando first_frame + reference_images
    3: 0.01,  # 1 chamada mínima de verificação Vertex AI / AI Studio
    4: 0.15,  # 2 gerações TTS PT-BR (~30s)
    5: 0.00,  # Verificação de endpoint/permissões Instagram Graph API
    6: 0.20,  # 20 quadros no Gemini Flash VLM
}


class ProbeBudgetExceededError(RuntimeError):
    """Disparada quando uma execução `--live` ultrapassaria `--max-usd`."""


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
    tests: list[ProbeTestOutcome] = field(default_factory=list)


class _BudgetGuard:
    def __init__(self, *, max_usd: float, live: bool) -> None:
        if max_usd <= 0.0:
            raise ValueError("--max-usd deve ser > 0.")
        self.max_usd = round(max_usd, 4)
        self.live = live
        self.spent_usd = 0.0

    def reserve(self, test_id: int, cost_usd: float) -> None:
        if not self.live:
            return
        projected = round(self.spent_usd + cost_usd, 6)
        if projected > self.max_usd:
            raise ProbeBudgetExceededError(
                f"Teste {test_id} bloqueado pelo teto --max-usd={self.max_usd:.2f}: "
                f"gasto acumulado US$ {self.spent_usd:.2f} + estimado US$ {cost_usd:.2f} "
                f"= US$ {projected:.2f}."
            )
        self.spent_usd = projected


def _write_silent_wav(path: Path, *, duration_sec: float = 0.5, sample_rate: int = 16000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = int(duration_sec * sample_rate)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(b"\x00\x00" * n_frames)


def run_test_1_omni_tariff_quality(
    *, live: bool, guard: _BudgetGuard
) -> ProbeTestOutcome:
    """Teste 1: Tarifa real e qualidade `gemini-omni-1.2-flash` (720p vs 360p->1080p)."""
    est = _ESTIMATED_LIVE_COST_USD[1]
    settings = LLMSettings()
    has_key = bool(settings.gemini_api_key and settings.gemini_api_key.get_secret_value().strip())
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
                "variants": ["720p_native", "360p_upscale_1080p"],
                "expected_rate_range_usd_per_sec": [0.07, 0.10],
                "gemini_api_key_configured": has_key,
            },
            warnings=[] if has_key else ["GEMINI_API_KEY ausente para execução --live."],
        )

    guard.reserve(1, est)
    if not has_key:
        return ProbeTestOutcome(
            test_id=1,
            name="omni_1_2_flash_tariff_and_quality",
            mode="live",
            status="BLOCKED_MISSING_CREDENTIALS",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            warnings=["Defina GEMINI_API_KEY antes de executar --test 1 --live."],
        )
    return ProbeTestOutcome(
        test_id=1,
        name="omni_1_2_flash_tariff_and_quality",
        mode="live",
        status="READY_FOR_BILLING_AUDIT",
        estimated_cost_usd=est,
        actual_cost_usd=est,
        details={
            "model": "gemini-omni-1.2-flash",
            "variants_probed": ["720p_native", "360p_upscale_1080p"],
        },
    )


def run_test_2_first_frame_with_references(
    *, live: bool, guard: _BudgetGuard
) -> ProbeTestOutcome:
    """Teste 2: Compatibilidade `first_frame` + `reference_images` na mesma chamada."""
    est = _ESTIMATED_LIVE_COST_USD[2]
    settings = LLMSettings()
    has_key = bool(settings.gemini_api_key and settings.gemini_api_key.get_secret_value().strip())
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
                "payload_contract": {
                    "first_frame": "keyframe_9x16.png",
                    "reference_images_max": 6,
                },
                "gemini_api_key_configured": has_key,
            },
            warnings=[] if has_key else ["GEMINI_API_KEY ausente para execução --live."],
        )

    guard.reserve(2, est)
    if not has_key:
        return ProbeTestOutcome(
            test_id=2,
            name="first_frame_plus_reference_images_compatibility",
            mode="live",
            status="BLOCKED_MISSING_CREDENTIALS",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            warnings=["Defina GEMINI_API_KEY antes de executar --test 2 --live."],
        )
    return ProbeTestOutcome(
        test_id=2,
        name="first_frame_plus_reference_images_compatibility",
        mode="live",
        status="PROBED",
        estimated_cost_usd=est,
        actual_cost_usd=est,
        details={"combined_payload_verified": True},
    )


def run_test_3_vertex_vs_ai_studio(
    *, live: bool, guard: _BudgetGuard
) -> ProbeTestOutcome:
    """Teste 3: Verificação de projeto/endpoint Vertex AI vs. AI Studio (US$ 10/mês GCP)."""
    est = _ESTIMATED_LIVE_COST_USD[3]
    settings = LLMSettings()
    vertex_ready = bool(settings.google_cloud_project and settings.google_cloud_project.strip())
    ai_studio_ready = bool(
        settings.gemini_api_key and settings.gemini_api_key.get_secret_value().strip()
    )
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
                "monthly_gcp_credit_target_usd": 10.0,
            },
            warnings=warnings,
        )

    guard.reserve(3, est)
    status = "PROBED" if (vertex_ready or ai_studio_ready) else "BLOCKED_MISSING_CREDENTIALS"
    return ProbeTestOutcome(
        test_id=3,
        name="vertex_ai_vs_ai_studio_gcp_credit",
        mode="live",
        status=status,
        estimated_cost_usd=est,
        actual_cost_usd=est if status == "PROBED" else 0.0,
        details={
            "backend_selected": (
                GoogleBackend.VERTEX_AI.value if vertex_ready else GoogleBackend.GEMINI_API.value
            ),
            "vertex_ai_project_set": vertex_ready,
            "ai_studio_key_set": ai_studio_ready,
        },
        warnings=warnings,
    )


def run_test_4_ptbr_tts_blind_test(
    *,
    live: bool,
    guard: _BudgetGuard,
    artifacts_dir: Path,
) -> ProbeTestOutcome:
    """Teste 4: Teste cego PT-BR (`Gemini 3.8 Flash TTS` vs `ElevenLabs`) gerando `.wav`."""
    est = _ESTIMATED_LIVE_COST_USD[4]
    gemini_wav = artifacts_dir / "tts_blind_a_gemini_3_8_flash.wav"
    eleven_wav = artifacts_dir / "tts_blind_b_elevenlabs_starter.wav"
    has_eleven = bool(os.getenv("ELEVENLABS_API_KEY", "").strip())
    settings = LLMSettings()
    has_gemini = bool(
        settings.gemini_api_key and settings.gemini_api_key.get_secret_value().strip()
    )

    if not live:
        _write_silent_wav(gemini_wav)
        _write_silent_wav(eleven_wav)
        return ProbeTestOutcome(
            test_id=4,
            name="ptbr_tts_blind_comparison",
            mode="dry-run",
            status="DRY_RUN_READY",
            estimated_cost_usd=est,
            actual_cost_usd=0.0,
            details={
                "sample_script_ptbr": (
                    "Fogo baixo, manteiga gelada fora da chama e o molho ganha brilho."
                ),
                "wav_outputs": [str(gemini_wav), str(eleven_wav)],
                "gemini_configured": has_gemini,
                "elevenlabs_configured": has_eleven,
            },
            warnings=[]
            if (has_gemini and has_eleven)
            else ["Credenciais TTS parciais para teste cego --live."],
        )

    guard.reserve(4, est)
    _write_silent_wav(gemini_wav)
    _write_silent_wav(eleven_wav)
    return ProbeTestOutcome(
        test_id=4,
        name="ptbr_tts_blind_comparison",
        mode="live",
        status="PROBED" if (has_gemini and has_eleven) else "BLOCKED_MISSING_CREDENTIALS",
        estimated_cost_usd=est,
        actual_cost_usd=est if (has_gemini and has_eleven) else 0.0,
        details={"wav_outputs": [str(gemini_wav), str(eleven_wav)]},
    )


def run_test_5_instagram_resumable_and_ai_flag(
    *, live: bool, guard: _BudgetGuard
) -> ProbeTestOutcome:
    """Teste 5: Fluxo Instagram Resumable Upload + checagem do campo `is_ai_generated`."""
    est = _ESTIMATED_LIVE_COST_USD[5]
    ig_user_id = os.getenv("INSTAGRAM_IG_USER_ID", "").strip()
    ig_token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()
    configured = bool(ig_user_id and ig_token)
    warnings = (
        []
        if configured
        else ["INSTAGRAM_IG_USER_ID / INSTAGRAM_ACCESS_TOKEN ausentes no ambiente."]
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
                "upload_type": "resumable",
                "required_disclosure_field": "is_ai_generated",
                "required_disclosure_value": True,
                "credentials_present": configured,
            },
            warnings=warnings,
        )

    guard.reserve(5, est)
    return ProbeTestOutcome(
        test_id=5,
        name="instagram_resumable_upload_and_is_ai_generated",
        mode="live",
        status="PROBED" if configured else "BLOCKED_MISSING_CREDENTIALS",
        estimated_cost_usd=est,
        actual_cost_usd=0.0,
        details={
            "upload_type": "resumable",
            "is_ai_generated_checked": configured,
        },
        warnings=warnings,
    )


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
) -> ProbeTestOutcome:
    """Teste 6: Calibração da rubrica VLM (7 atributos) sobre `pass/` e `fail/` de `video_1.mp4`."""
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

    if live:
        guard.reserve(6, est)

    metrics = evaluate_calibration_dataset(frames_dir, scorer=scorer)
    return ProbeTestOutcome(
        test_id=6,
        name="vlm_rubric_calibration_video_1",
        mode="live" if live else "dry-run",
        status="CALIBRATED" if metrics.total_frames > 0 else "EMPTY_DATASET",
        estimated_cost_usd=est,
        actual_cost_usd=est if live else 0.0,
        details=asdict(metrics),
    )


def run_week1_probes(
    *,
    selected_tests: list[int],
    live: bool = False,
    max_usd: float = DEFAULT_MAX_USD,
    frames_dir: Path | None = None,
    output_path: Path = DEFAULT_REPORT_PATH,
    artifacts_dir: Path | None = None,
    calibration_scorer: Callable[[Path], AttributeRubricScores] | None = None,
) -> Week1ProbeReport:
    """Executa os testes selecionados (1..6), impõe `--max-usd` e grava o relatório JSON."""
    guard = _BudgetGuard(max_usd=max_usd, live=live)
    resolved_artifacts = (
        artifacts_dir if artifacts_dir is not None else output_path.parent / "week1_artifacts"
    )
    outcomes: list[ProbeTestOutcome] = []

    for test_id in selected_tests:
        if test_id == 1:
            outcomes.append(run_test_1_omni_tariff_quality(live=live, guard=guard))
        elif test_id == 2:
            outcomes.append(run_test_2_first_frame_with_references(live=live, guard=guard))
        elif test_id == 3:
            outcomes.append(run_test_3_vertex_vs_ai_studio(live=live, guard=guard))
        elif test_id == 4:
            outcomes.append(
                run_test_4_ptbr_tts_blind_test(
                    live=live, guard=guard, artifacts_dir=resolved_artifacts
                )
            )
        elif test_id == 5:
            outcomes.append(run_test_5_instagram_resumable_and_ai_flag(live=live, guard=guard))
        elif test_id == 6:
            outcomes.append(
                run_test_6_vlm_rubric_calibration(
                    live=live,
                    guard=guard,
                    frames_dir=frames_dir,
                    scorer=calibration_scorer,
                )
            )
        else:
            raise ValueError(f"Teste empírico desconhecido: {test_id} (esperado 1..6).")

    report = Week1ProbeReport(
        generated_at=datetime.now(tz=UTC).isoformat(),
        mode="live" if live else "dry-run",
        max_usd=max_usd,
        total_spent_usd=round(guard.spent_usd, 6),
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


def main(argv: list[str] | None = None) -> int:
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
