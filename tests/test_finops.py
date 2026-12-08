"""Testes unitários e de integração SQLite WAL do `FinOpsEngine` e `validate_pacing_g01_r2`."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.domain import (
    BeatComponent,
    ConfigFingerprint,
    CoQCategory,
    JobStatus,
    MediaProviderMode,
    PacingMode,
    ShotRecoveryAction,
)
from src.finops import BUDGET_TIERS, FinOpsEngine
from src.orchestrator import EpisodeInput, OrchestratorDB, ShotState, build_idempotency_key
from src.validators import (
    MANDATORY_VIDEO_PROMPT_SUFFIX,
    PacingGateInput,
    PacingShotInput,
    validate_pacing_g01_r2,
)


def _fp(mode: MediaProviderMode = MediaProviderMode.GEMINI_API) -> ConfigFingerprint:
    return ConfigFingerprint(
        git_commit="1ed1f51",
        prompt_template_version="v2.0.0",
        llm_model_id="gemini-2.5-pro",
        media_provider_mode=mode,
        media_model_id="gemini-omni-1.2-flash",
        seed=7,
        ffmpeg_version="6.1.1",
    )


def _register_ep(
    db: OrchestratorDB,
    episode_id: str = "ep_fin_01",
    mode: MediaProviderMode = MediaProviderMode.GEMINI_API,
) -> None:
    db.register_or_activate_episode(
        episode_id=episode_id,
        program_id="prog_01",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=mode,
        status=JobStatus.RUNNING,
        current_stage="M3",
    )


def _make_shots_for_preflight(episode_id: str) -> list[ShotState]:
    """Cria 7 planos totalizando 48s (~US$ 10.56 a US$ 0.22/s > baseline US$ 8.50)."""
    prompt = f"Stylized 3D culinary shot, {MANDATORY_VIDEO_PROMPT_SUFFIX}"
    specs = [
        ("SH-01", 3.0, True),
        ("SH-02", 7.0, False),
        ("SH-03", 8.0, False),
        ("SH-04", 8.0, False),
        ("SH-05", 7.0, True),
        ("SH-06", 8.0, True),
        ("SH-07", 7.0, False),
    ]
    return [
        ShotState(
            shot_id=sid,
            idempotency_key=build_idempotency_key(episode_id, sid, "M4", 1),
            duration_sec=dur,
            is_hero_shot=hero,
            prompt=prompt,
            keyframe_uri=f"jobs/{episode_id}/{sid}_kf.png",
            keyframe_approved=True,
        )
        for sid, dur, hero in specs
    ]


@pytest.mark.unit
def test_dual_budget_tiers_match_v2_spec() -> None:
    """Confirma valores congelados do orçamento dual v2.0 (`flow_dropzone` vs `gemini_api`)."""
    drop = BUDGET_TIERS[MediaProviderMode.FLOW_DROPZONE]
    assert drop.baseline_usd == 1.50
    assert drop.contingency_reserve_usd == 0.50
    assert drop.management_reserve_usd == 0.50
    assert drop.hard_cap_usd == 2.50

    gem = BUDGET_TIERS[MediaProviderMode.GEMINI_API]
    assert gem.baseline_usd == 8.50
    assert gem.contingency_reserve_usd == 3.50
    assert gem.management_reserve_usd == 2.00
    assert gem.hard_cap_usd == 14.00


@pytest.mark.unit
def test_preflight_cost_gate_compresses_scope_under_baseline(tmp_path: Path) -> None:
    """Cenário 3: Triângulo Invertido comprime planos secundários quando excede US$ 8.50."""
    db = OrchestratorDB(tmp_path / "finops.db")
    assert db.journal_mode() == "wal"
    _register_ep(db, "ep_comp_01", MediaProviderMode.GEMINI_API)
    engine = FinOpsEngine(db, fx_usd_brl=5.80)

    shots = _make_shots_for_preflight("ep_comp_01")
    result = engine.run_preflight_cost_gate(
        episode_id="ep_comp_01",
        mode=MediaProviderMode.GEMINI_API,
        shots=shots,
        already_spent_usd=0.60,
        config_fingerprint=_fp(),
    )

    assert result.initial_projected_m4_usd > 8.50
    assert result.passed is True
    assert result.projected_total_usd <= result.baseline_usd
    assert len(result.compression_actions) >= 1
    assert result.fallback_25d_count <= 2
    assert result.g04_ticket is None
    # Hero shots nunca são encurtados nem convertidos para 2.5D
    by_id = {s.shot_id: s for s in result.compressed_shots}
    assert by_id["SH-01"].duration_sec == 3.0
    assert by_id["SH-05"].duration_sec == 7.0
    assert by_id["SH-06"].duration_sec == 8.0
    assert not by_id["SH-06"].fallback_25d_used
    db.close()


@pytest.mark.unit
def test_preflight_cost_gate_uses_fallback_25d_up_to_two_shots_and_opens_g04_when_still_over(
    tmp_path: Path,
) -> None:
    """Se encurtar não bastar, converte até 2 planos não-hero para 2.5D e abre G-04 se estourar."""
    db = OrchestratorDB(tmp_path / "finops_over.db")
    _register_ep(db, "ep_over_01", MediaProviderMode.GEMINI_API)
    engine = FinOpsEngine(db)

    # 8 planos longos (5 hero + 3 secundários) com tarifa alta -> estoura 90% de US$ 14 (12.60)
    prompt = f"Stylized 3D shot, {MANDATORY_VIDEO_PROMPT_SUFFIX}"
    shots = [
        ShotState(
            shot_id=f"SH-H{i}",
            idempotency_key=build_idempotency_key("ep_over_01", f"SH-H{i}", "M4", 1),
            duration_sec=10.0,
            is_hero_shot=True,
            prompt=prompt,
            keyframe_approved=True,
        )
        for i in range(1, 6)
    ] + [
        ShotState(
            shot_id=f"SH-S{i}",
            idempotency_key=build_idempotency_key("ep_over_01", f"SH-S{i}", "M4", 1),
            duration_sec=6.0,
            is_hero_shot=False,
            prompt=prompt,
            keyframe_approved=True,
        )
        for i in range(1, 4)
    ]

    result = engine.run_preflight_cost_gate(
        episode_id="ep_over_01",
        mode=MediaProviderMode.GEMINI_API,
        shots=shots,
        video_rate_per_sec_usd=0.30,
        config_fingerprint=_fp(),
    )

    assert result.fallback_25d_count == 2
    assert sum(
        1 for s in result.compressed_shots if s.recovery_action is ShotRecoveryAction.FALLBACK_25D
    ) == 2
    assert result.passed is False
    assert result.g04_ticket is not None
    g04_logs = db.list_governance_records("ep_over_01", artifact_class="G-04")
    assert len(g04_logs) == 1
    db.close()


@pytest.mark.unit
def test_record_spend_alerts_at_70_blocks_g04_at_90_and_persists_usd_brl_coq_cpi(
    tmp_path: Path,
) -> None:
    """Cenário 4: alerta 70%, bloqueio duro G-04 em 90% e gravação USD/BRL/CoQ/CPI no SQLite."""
    db = OrchestratorDB(tmp_path / "finops_spend.db")
    _register_ep(db, "ep_spend_01", MediaProviderMode.FLOW_DROPZONE)
    engine = FinOpsEngine(db, fx_usd_brl=5.80)

    # Teto flow_dropzone = US$ 2.50 -> 70% = US$ 1.75 | 90% = US$ 2.25
    r1 = engine.record_spend(
        episode_id="ep_spend_01",
        mode=MediaProviderMode.FLOW_DROPZONE,
        cost_usd=1.00,
        coq_category=CoQCategory.FIRST_PASS,
        provider="google_genai",
        model_id="gemini-2.5-pro",
        earned_progress_ratio=0.50,
        config_fingerprint=_fp(MediaProviderMode.FLOW_DROPZONE),
    )
    assert r1.alert_triggered_70 is False
    assert r1.blocked_90 is False
    assert r1.total_spent_brl == pytest.approx(5.80)
    assert r1.cpi == pytest.approx(0.75)  # EV = 1.50 * 0.50 = 0.75 / AC 1.00

    # Acumula US$ 1.80 (72% -> dispara alerta 70%, sem bloqueio 90%)
    r2 = engine.record_spend(
        episode_id="ep_spend_01",
        mode=MediaProviderMode.FLOW_DROPZONE,
        cost_usd=0.80,
        coq_category=CoQCategory.APPRAISAL_QA,
        provider="google_genai",
        model_id="gemini-2.5-flash",
        shot_id="SH-01",
        earned_progress_ratio=0.80,
        config_fingerprint=_fp(MediaProviderMode.FLOW_DROPZONE),
    )
    assert r2.alert_triggered_70 is True
    assert r2.blocked_90 is False
    assert r2.alert_message is not None and "70%" in r2.alert_message
    assert r2.g04_ticket is None

    # Acumula US$ 2.30 (92% -> dispara bloqueio duro G-04)
    r3 = engine.record_spend(
        episode_id="ep_spend_01",
        mode=MediaProviderMode.FLOW_DROPZONE,
        cost_usd=0.50,
        coq_category=CoQCategory.REWORK,
        provider="elevenlabs",
        model_id="eleven_multilingual_v2",
        shot_id="SH-02",
        earned_progress_ratio=0.90,
        config_fingerprint=_fp(MediaProviderMode.FLOW_DROPZONE),
    )
    assert r3.blocked_90 is True
    assert r3.g04_ticket is not None
    assert r3.total_spent_usd == pytest.approx(2.30)
    assert r3.total_spent_brl == pytest.approx(2.30 * 5.80)

    txs = db.list_finops_transactions("ep_spend_01")
    assert [t.coq_category for t in txs] == [
        CoQCategory.FIRST_PASS,
        CoQCategory.APPRAISAL_QA,
        CoQCategory.REWORK,
    ]
    assert len(db.list_governance_records("ep_spend_01", artifact_class="G-04")) == 1
    db.close()


@pytest.mark.unit
def test_ip_clearance_gate_self_owned_and_third_party(tmp_path: Path) -> None:
    """Valida portão bloqueante `T-01` (`D-02`) para obra própria vs. terceiros sem licença."""
    db = OrchestratorDB(tmp_path / "ip.db")
    _register_ep(db, "ep_ip_ok")
    _register_ep(db, "ep_ip_fail")
    engine = FinOpsEngine(db)

    ok_res = engine.check_ip_clearance(
        EpisodeInput(
            program_id="prog_01",
            episode_id="ep_ip_ok",
            source_text_path="inputs/livro_proprio.md",
            is_self_owned_ip=True,
        ),
        config_fingerprint=_fp(),
    )
    assert ok_res.approved is True
    assert ok_res.requires_human_signoff is False

    fail_res = engine.check_ip_clearance(
        EpisodeInput(
            program_id="prog_01",
            episode_id="ep_ip_fail",
            source_text_path="inputs/obra_terceiro.md",
            is_self_owned_ip=False,
            third_party_ip_license_ref=None,
        ),
        config_fingerprint=_fp(),
    )
    assert fail_res.approved is False
    assert any("Kill Imediato" in err for err in fail_res.errors)
    db.close()


@pytest.mark.unit
def test_validate_pacing_g01_r2_checks_frame0_window_breathing_room_and_keyframes() -> None:
    """Valida `G-01-R2`: frame 0 sem preto, janelas <= 4s (salvo BREATHING_ROOM) e keyframes."""
    good = PacingGateInput(
        shots=[
            PacingShotInput(
                shot_id="SH-01",
                duration_sec=2.8,
                component=BeatComponent.HOOK,
                pacing_mode=PacingMode.HIGH_ENERGY,
                keyframe_approved=True,
            ),
            PacingShotInput(
                shot_id="SH-06",
                duration_sec=6.5,
                component=BeatComponent.PAYOFF,
                pacing_mode=PacingMode.BREATHING_ROOM,
                keyframe_approved=True,
            ),
        ]
    )
    assert validate_pacing_g01_r2(good).pass_fail is True

    bad = PacingGateInput(
        frame_zero_is_black_or_fade_in=True,
        mute_test_first_5s_legible=False,
        shots=[
            PacingShotInput(
                shot_id="SH-02",
                duration_sec=5.5,
                component=BeatComponent.PROGRESSAO,
                pacing_mode=PacingMode.CONTROLLED,
                keyframe_approved=False,
            )
        ],
    )
    bad_log = validate_pacing_g01_r2(bad)
    assert bad_log.pass_fail is False
    joined = " | ".join(bad_log.errors)
    assert "Frame 0" in joined
    assert "Mute-Test" in joined
    assert "SH-02" in joined
    assert "Keyframes não aprovados" in joined
