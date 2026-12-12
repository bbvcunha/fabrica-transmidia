"""Testes 100% offline dos CLIs `scripts/run_pilot_episode.py` e `scripts/week1_probe.py`."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from scripts.run_pilot_episode import main as pilot_main
from scripts.run_pilot_episode import run_pilot_episode
from scripts.week1_probe import (
    ProbeBudgetExceededError,
    evaluate_calibration_dataset,
    run_week1_probes,
)
from scripts.week1_probe import main as probe_main
from src.agents.continuity_qa import AttributeRubricScores
from tests.test_domain import _build_valid_canon


def test_pilot_cli_dry_run_generates_flow_dropzone_shot_manifest(tmp_path: Path) -> None:
    source_md = tmp_path / "cap01.md"
    source_md.write_text(
        "# Capítulo 1\nNa cozinha, o chef corre contra o relógio antes da fervura.",
        encoding="utf-8",
    )
    canon_json = tmp_path / "canon.json"
    canon_json.write_text(_build_valid_canon().model_dump_json(indent=2), encoding="utf-8")
    jobs_dir = tmp_path / "jobs"

    res = run_pilot_episode(
        source_path=source_md,
        canon_path=canon_json,
        episode_id="EP_PILOT_01",
        jobs_dir=jobs_dir,
        live=False,
    )
    assert res.mode == "dry-run"
    assert res.manifest_exists is True
    assert res.current_stage == "M4"
    assert "M4/FLOW_DROPZONE_VIDEOS" in res.pending_gates
    assert res.total_spent_usd == 0.0

    manifest_path = Path(res.manifest_path)
    assert manifest_path == jobs_dir / "EP_PILOT_01" / "outbox_flow" / "shot_manifest.json"
    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    video_entries = [s for s in manifest_data["shots"] if s.get("kind") == "video"]
    assert len(video_entries) == 3

    # Verifica também o entrypoint CLI `main()`
    exit_code = pilot_main(
        [
            "--source",
            str(source_md),
            "--canon",
            str(canon_json),
            "--episode-id",
            "EP_PILOT_02",
            "--jobs-dir",
            str(jobs_dir),
            "--dry-run",
        ]
    )
    assert exit_code == 0
    assert (jobs_dir / "EP_PILOT_02" / "outbox_flow" / "shot_manifest.json").is_file()


def test_week1_probe_dry_run_all_six_tests_zero_spend_and_report(tmp_path: Path) -> None:
    frames_dir = tmp_path / "frames_v1"
    (frames_dir / "pass").mkdir(parents=True)
    (frames_dir / "fail").mkdir(parents=True)
    (frames_dir / "pass" / "frame_ok_01.png").write_bytes(b"PNG")
    (frames_dir / "pass" / "frame_ok_02.png").write_bytes(b"PNG")
    (frames_dir / "fail" / "frame_fail_01.png").write_bytes(b"PNG")

    report_path = tmp_path / "reports" / "week1_probe_report.json"
    exit_code = probe_main(
        [
            "--test",
            "all",
            "--dry-run",
            "--frames-dir",
            str(frames_dir),
            "--output",
            str(report_path),
        ]
    )
    assert exit_code == 0
    assert report_path.is_file()

    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["mode"] == "dry-run"
    assert data["total_spent_usd"] == 0.0
    assert [t["test_id"] for t in data["tests"]] == [1, 2, 3, 4, 5, 6]

    # Teste 4 salvou os 2 arquivos .wav comparáveis no diretório de artefatos
    t4 = data["tests"][3]
    for wav_str in t4["details"]["wav_outputs"]:
        assert Path(wav_str).is_file()

    # Teste 6 calculou métricas de calibração corretamente
    t6 = data["tests"][5]
    assert t6["status"] == "CALIBRATED"
    assert t6["details"]["total_frames"] == 3
    assert t6["details"]["false_pass"] == 0
    assert t6["details"]["false_fail"] == 0
    assert t6["details"]["accuracy"] == 1.0


def test_week1_probe_test6_calibration_calculates_false_pass_and_false_fail(
    tmp_path: Path,
) -> None:
    frames_dir = tmp_path / "video_1_labeled"
    (frames_dir / "pass").mkdir(parents=True)
    (frames_dir / "fail").mkdir(parents=True)
    for name in ("p1.png", "p2.png", "p3.png", "p4.png"):
        (frames_dir / "pass" / name).write_bytes(b"PNG")
    for name in ("f1.png", "f2.png", "f3.png", "f4.png"):
        (frames_dir / "fail" / name).write_bytes(b"PNG")

    pass_rubric = AttributeRubricScores(
        facial_identity_hair=2,
        wardrobe_buttons=2,
        height_proportion_dupla=2,
        stove_kitchen_set_plates=2,
        prop_kit_hero_dish=2,
        hands_fingers_utensil=2,
        no_text_no_photorealism_drift=2,
    )
    fail_rubric = AttributeRubricScores(
        facial_identity_hair=2,
        wardrobe_buttons=2,
        height_proportion_dupla=2,
        stove_kitchen_set_plates=2,
        prop_kit_hero_dish=2,
        hands_fingers_utensil=0,
        no_text_no_photorealism_drift=2,
    )

    def _biased_scorer(path: Path) -> AttributeRubricScores:
        # 1 false-fail (p4 reprovado indevidamente) e 1 false-pass (f4 aprovado indevidamente)
        if path.name == "p4.png":
            return fail_rubric
        if path.name == "f4.png":
            return pass_rubric
        return pass_rubric if path.parent.name == "pass" else fail_rubric

    metrics = evaluate_calibration_dataset(frames_dir, scorer=_biased_scorer)
    assert metrics.total_frames == 8
    assert metrics.true_pass == 3
    assert metrics.false_fail == 1
    assert metrics.true_fail == 3
    assert metrics.false_pass == 1
    assert metrics.false_fail_rate == 0.25
    assert metrics.false_pass_rate == 0.25
    assert metrics.accuracy == 0.75


def test_week1_probe_live_enforces_max_usd_budget_guard(tmp_path: Path) -> None:
    with pytest.raises(ProbeBudgetExceededError, match="--max-usd=0.50"):
        run_week1_probes(
            selected_tests=[1],
            live=True,
            max_usd=0.50,
            output_path=tmp_path / "blocked.json",
        )


def test_week1_probe_loads_dotenv_without_overriding_shell_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scripts.week1_probe import load_repo_dotenv

    env_file = tmp_path / ".env"
    env_file.write_text(
        "GEMINI_API_KEY=from_dotenv_gemini\nELEVENLABS_API_KEY=from_dotenv_eleven\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GEMINI_API_KEY", "from_shell_gemini")
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)

    loaded = load_repo_dotenv(env_file)
    assert loaded == env_file
    assert os.environ["GEMINI_API_KEY"] == "from_shell_gemini"
    assert os.environ["ELEVENLABS_API_KEY"] == "from_dotenv_eleven"


def test_week1_probe_live_blocked_missing_credentials_writes_zero_dummy_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    for var in (
        "GEMINI_API_KEY",
        "ELEVENLABS_API_KEY",
        "ELEVENLABS_VOICE_ID",
        "GOOGLE_CLOUD_PROJECT",
        "INSTAGRAM_IG_USER_ID",
        "INSTAGRAM_ACCESS_TOKEN",
    ):
        monkeypatch.delenv(var, raising=False)

    artifacts_dir = tmp_path / "reports" / "week1_artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    stale_gemini = artifacts_dir / "tts_blind_a_gemini_3_8_flash.wav"
    stale_eleven = artifacts_dir / "tts_blind_b_elevenlabs_starter.wav"
    stale_gemini.write_bytes(b"STALE_DUMMY_WAV")
    stale_eleven.write_bytes(b"STALE_DUMMY_WAV")

    report = run_week1_probes(
        selected_tests=[3, 4, 5],
        live=True,
        max_usd=1.00,
        output_path=tmp_path / "reports" / "week1_probe_report.json",
        artifacts_dir=artifacts_dir,
    )

    assert report.total_spent_usd == 0.0
    assert report.total_spent_usd == round(sum(t.actual_cost_usd for t in report.tests), 6)
    assert report.total_estimated_usd == round(sum(t.estimated_cost_usd for t in report.tests), 6)
    assert report.total_estimated_usd > 0.0

    by_id = {t.test_id: t for t in report.tests}
    assert by_id[3].status == "BLOCKED_MISSING_CREDENTIALS"
    assert "GEMINI_API_KEY" in by_id[3].details["missing_credentials"]
    assert "GOOGLE_CLOUD_PROJECT" in by_id[3].details["missing_credentials"]

    assert by_id[4].status == "BLOCKED_MISSING_CREDENTIALS"
    assert by_id[4].actual_cost_usd == 0.0
    assert by_id[4].details["wav_outputs"] == []
    assert "GEMINI_API_KEY" in by_id[4].details["missing_credentials"]
    assert "ELEVENLABS_API_KEY" in by_id[4].details["missing_credentials"]
    assert not stale_gemini.exists()
    assert not stale_eleven.exists()
    assert list(artifacts_dir.glob("*.wav")) == []

    assert by_id[5].status == "BLOCKED_MISSING_CREDENTIALS"
    assert "INSTAGRAM_IG_USER_ID" in by_id[5].details["missing_credentials"]
    assert "INSTAGRAM_ACCESS_TOKEN" in by_id[5].details["missing_credentials"]


def test_week1_probe_test4_live_partial_only_gemini_configured(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from src.engines.tts import build_synthetic_speech_wav_bytes

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.delenv("ELEVENLABS_VOICE_ID", raising=False)

    audible_wav = build_synthetic_speech_wav_bytes(
        "Fogo baixo, manteiga gelada fora da chama e o molho ganha brilho.",
        sample_rate_hz=24000,
    )

    class _FakeInteractions:
        def create(self, **kwargs: object) -> SimpleNamespace:
            del kwargs
            return SimpleNamespace(
                output_audio=SimpleNamespace(data=audible_wav, mime_type="audio/wav")
            )

    fake_client = SimpleNamespace(interactions=_FakeInteractions())
    artifacts_dir = tmp_path / "artifacts"

    report = run_week1_probes(
        selected_tests=[4],
        live=True,
        max_usd=0.50,
        output_path=tmp_path / "report.json",
        artifacts_dir=artifacts_dir,
        gemini_client=fake_client,
    )

    t4 = report.tests[0]
    assert t4.status == "PROBED_PARTIAL"
    assert t4.actual_cost_usd > 0.0
    assert report.total_spent_usd == round(t4.actual_cost_usd, 6)
    assert report.total_estimated_usd == 0.15

    providers = t4.details["providers"]
    assert providers["gemini_tts"]["status"] == "PROBED"
    assert providers["gemini_tts"]["duration_sec"] > 0.5
    assert providers["gemini_tts"]["max_volume_db"] > -60.0
    assert providers["elevenlabs"]["status"] == "SKIPPED_NO_CREDENTIALS"
    assert "ELEVENLABS_API_KEY" in providers["elevenlabs"]["missing_credentials"]

    assert len(t4.details["wav_outputs"]) == 1
    assert Path(t4.details["wav_outputs"][0]).is_file()
    assert not (artifacts_dir / "tts_blind_b_elevenlabs_starter.wav").exists()


def test_week1_probe_test4_live_fails_on_silent_audio(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.delenv("ELEVENLABS_VOICE_ID", raising=False)

    # 1.0 segundo de silêncio absoluto PCM16 (-91 dB no volumedetect)
    silent_pcm = b"\x00\x00" * 24000

    class _SilentInteractions:
        def create(self, **kwargs: object) -> SimpleNamespace:
            del kwargs
            return SimpleNamespace(
                output_audio=SimpleNamespace(
                    data=silent_pcm,
                    mime_type="audio/L16;codec=pcm;rate=24000",
                )
            )

    fake_client = SimpleNamespace(interactions=_SilentInteractions())
    artifacts_dir = tmp_path / "artifacts"

    report = run_week1_probes(
        selected_tests=[4],
        live=True,
        max_usd=0.50,
        output_path=tmp_path / "report.json",
        artifacts_dir=artifacts_dir,
        gemini_client=fake_client,
    )

    t4 = report.tests[0]
    assert t4.status == "FAILED"
    assert t4.details["providers"]["gemini_tts"]["status"] == "FAILED"
    assert t4.details["providers"]["gemini_tts"]["max_volume_db"] <= -60.0
    assert t4.details["wav_outputs"] == []
    assert list(artifacts_dir.glob("*.wav")) == []


def test_week1_probe_real_engines_live_tests_1_2_3_5_6_offline_fakes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    import httpx
    from langchain_core.messages import AIMessage
    from PIL import Image

    from src.agents.continuity_qa import ContinuityQALLMResponse

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LLM_BACKEND", "gemini_api")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("INSTAGRAM_IG_USER_ID", "17841400000001")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", "ig-test-token")

    # Fake google-genai client cobrindo files, interactions e models.generate_content
    class _FakeFiles:
        def upload(self, *, file: str, config: object = None) -> SimpleNamespace:
            del config
            return SimpleNamespace(
                name="files/ref1",
                uri=f"https://generativelanguage.googleapis.com/files/{Path(file).name}",
                mime_type="image/png",
                state=SimpleNamespace(name="ACTIVE"),
            )

        def download(self, *, file: object) -> bytes:
            assert isinstance(file, str), f"URI str esperada, recebido {type(file)}"
            return b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"

    class _FakeInteractions:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []

        def create(self, **kwargs: object) -> SimpleNamespace:
            self.calls.append(kwargs)
            return SimpleNamespace(
                id=f"inter_{len(self.calls)}",
                status="completed",
                output_video=SimpleNamespace(uri="files/video_out.mp4", data=None),
            )

    class _FakeModels:
        def generate_content(self, **kwargs: object) -> SimpleNamespace:
            del kwargs
            return SimpleNamespace(text="OK")

    fake_genai = SimpleNamespace(
        files=_FakeFiles(),
        interactions=_FakeInteractions(),
        models=_FakeModels(),
    )

    # Fake httpx.Client para InstagramResumablePublisher (Test 5)
    def _ig_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/media"):
            return httpx.Response(200, json={"data": [{"id": "med_1", "media_type": "REELS"}]})
        return httpx.Response(
            200,
            json={"id": "17841400000001", "username": "chef_test", "account_type": "BUSINESS"},
        )

    ig_http = httpx.Client(transport=httpx.MockTransport(_ig_handler))

    # Frames reais PNG para Test 6 (LocalPerceptualFilter + AgentContinuityQAGuardian)
    frames_dir = tmp_path / "frames_real"
    (frames_dir / "pass").mkdir(parents=True)
    (frames_dir / "fail").mkdir(parents=True)
    Image.new("RGB", (64, 64), (200, 120, 60)).save(frames_dir / "pass" / "ok_1.png")
    Image.new("RGB", (64, 64), (20, 20, 220)).save(frames_dir / "fail" / "bad_1.png")

    class _FakeQAModel:
        def with_structured_output(
            self,
            schema: type[ContinuityQALLMResponse],
            include_raw: bool = True,
        ) -> object:
            del schema, include_raw

            class _Runner:
                def invoke(self, messages: list[object]) -> dict[str, object]:
                    text_blob = str(messages)
                    is_fail = "bad_1.png" in text_blob
                    rubric = AttributeRubricScores(
                        facial_identity_hair=2,
                        wardrobe_buttons=2,
                        height_proportion_dupla=2,
                        stove_kitchen_set_plates=2,
                        prop_kit_hero_dish=2,
                        hands_fingers_utensil=0 if is_fail else 2,
                        no_text_no_photorealism_drift=2,
                    )
                    parsed = ContinuityQALLMResponse(
                        rubric=rubric,
                        confidence=0.92,
                        tail_only_defect=False,
                        corrective_instruction="Manter cânone 3D da cozinha.",
                    )
                    raw = AIMessage(
                        content="ok",
                        usage_metadata={
                            "input_tokens": 500,
                            "output_tokens": 100,
                            "total_tokens": 600,
                        },
                    )
                    return {"parsed": parsed, "raw": raw, "parsing_error": None}

            return _Runner()

    report = run_week1_probes(
        selected_tests=[1, 2, 3, 5, 6],
        live=True,
        max_usd=5.00,
        frames_dir=frames_dir,
        output_path=tmp_path / "live_report.json",
        artifacts_dir=tmp_path / "live_artifacts",
        gemini_client=fake_genai,
        instagram_http_client=ig_http,
        qa_model=_FakeQAModel(),
    )

    by_id = {t.test_id: t for t in report.tests}
    assert by_id[1].status == "PROBED"
    assert by_id[1].actual_cost_usd > 0.0
    assert by_id[2].status == "PROBED"
    assert by_id[2].details["combined_payload_verified"] is True
    assert by_id[3].status == "PROBED"
    assert by_id[5].status == "PROBED"
    assert by_id[5].details["is_ai_generated_configured"] is True
    assert by_id[6].status == "CALIBRATED"
    assert by_id[6].details["accuracy"] == 1.0
    assert "perceptual_filter" in by_id[6].details
    assert report.total_spent_usd == round(sum(t.actual_cost_usd for t in report.tests), 6)


def test_gemini_api_adapter_forces_developer_client_even_under_vertex_backend(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from src.agents.llm_factory import GoogleBackend, LLMSettings
    from src.providers import gemini_api as gemini_api_mod

    captured: list[tuple[GoogleBackend, str | None, int | None]] = []

    def _fake_create_genai_client(
        cfg: LLMSettings | None = None,
        *,
        api_version: str | None = None,
        http_timeout_ms: int | None = None,
    ) -> object:
        assert cfg is not None
        captured.append((cfg.llm_backend, api_version, http_timeout_ms))
        return object()

    monkeypatch.setattr(gemini_api_mod, "create_genai_client", _fake_create_genai_client)
    vertex_settings = LLMSettings(
        llm_backend=GoogleBackend.VERTEX_AI,
        google_cloud_project="my-gcp-project",
        gemini_api_key="test-dev-key",  # type: ignore[arg-type]
    )
    adapter = gemini_api_mod.GeminiApiAdapter(
        jobs_base_dir=tmp_path,
        llm_settings=vertex_settings,
    )
    _ = adapter._get_client()
    assert len(captured) == 1
    backend, version, timeout_ms = captured[0]
    assert backend is GoogleBackend.GEMINI_API
    assert version == "v1beta"
    assert timeout_ms is not None and timeout_ms >= 180_000


