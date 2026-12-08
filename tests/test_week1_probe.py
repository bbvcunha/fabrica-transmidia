"""Testes 100% offline dos CLIs `scripts/run_pilot_episode.py` e `scripts/week1_probe.py`."""

from __future__ import annotations

import json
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
