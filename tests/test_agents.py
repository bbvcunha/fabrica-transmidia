"""Testes 100% offline dos 4 agentes cognitivos reais, runtime estruturado e prompts versionados."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from src.agents import (
    AgentCanonScreenwriter,
    AgentContinuityQAGuardian,
    AgentShowrunnerCritic,
    AgentValidationError,
    AgentVisualDirector,
    AttributeRubricScores,
    ContinuityQALLMResponse,
    CriticRevisionItemSpec,
    RetentionLessonEntry,
    RetentionLessonsLedger,
    ScreenwriterLLMResponse,
    ShowrunnerCriticLLMResponse,
    VisualDirectorLLMResponse,
    VisualShotPlan,
    decide_recovery_action,
    sanitize_culinary_prompt,
)
from src.agents.prompts import (
    continuity_qa as qa_prompts,
)
from src.agents.prompts import (
    screenwriter as sw_prompts,
)
from src.agents.prompts import (
    showrunner_critic as critic_prompts,
)
from src.agents.prompts import (
    visual_director as vd_prompts,
)
from src.domain.canon import EpisodeChainEntry
from src.domain.enums import (
    BeatComponent,
    CoQCategory,
    EndingStrategy,
    GateDecision,
    MediaProviderMode,
    PacingMode,
    ReviewSeverity,
    ShotRecoveryAction,
)
from src.domain.governance import ConfigFingerprint
from src.finops.engine import FinOpsEngine
from src.orchestrator.db import OrchestratorDB
from src.orchestrator.nodes.common import OrchestratorDependencies
from src.orchestrator.state import EpisodeInput, PipelineEnvelope, ShotState
from src.providers.flow_dropzone import FlowDropzoneAdapter
from src.validators.g03_checks import MANDATORY_VIDEO_PROMPT_SUFFIX
from tests.test_domain import _build_valid_blueprint, _build_valid_canon
from tests.test_orchestrator import FakeAudioEngine, FakeMasteringEngine, FakePublisher


@dataclass
class _FakeRawMessage:
    usage_metadata: dict[str, int]


@dataclass
class _FakeStructuredRunnable:
    responses: list[Any]
    recorded_prompts: list[str] = field(default_factory=list)
    call_count: int = 0

    def invoke(self, messages: Sequence[Any]) -> Any:
        user_text = str(getattr(messages[-1], "content", messages[-1]))
        self.recorded_prompts.append(user_text)
        idx = min(self.call_count, len(self.responses) - 1)
        self.call_count += 1
        return self.responses[idx]


@dataclass
class _FakeChatModel:
    responses: list[Any]
    runnable: _FakeStructuredRunnable | None = None

    def with_structured_output(
        self, schema: type[Any], *, include_raw: bool = False
    ) -> _FakeStructuredRunnable:
        del schema, include_raw
        self.runnable = _FakeStructuredRunnable(responses=self.responses)
        return self.runnable


def _make_fp() -> ConfigFingerprint:
    return ConfigFingerprint(
        git_commit="sprint4b_test",
        prompt_template_version=f"{sw_prompts.PROMPT_VERSION}-{sw_prompts.prompt_fingerprint()}",
        llm_model_id="gemini-2.5-pro",
        media_provider_mode=MediaProviderMode.FLOW_DROPZONE,
        media_model_id="google-flow-manual",
        seed=7,
        ffmpeg_version="7.0",
    )


def _make_env(tmp_path: Path, *, episode_id: str = "ep_ag_01") -> PipelineEnvelope:
    source_file = tmp_path / "cap01.md"
    source_file.write_text(
        "Na cozinha do bistrô, o molho quase talha na frente do crítico.",
        encoding="utf-8",
    )
    return PipelineEnvelope(
        episode_input=EpisodeInput(
            program_id="prog_ag",
            episode_id=episode_id,
            source_text_path=str(source_file),
            media_provider=MediaProviderMode.FLOW_DROPZONE,
            ending_strategy=EndingStrategy.SERIAL_CLIFFHANGER,
            duration_target_sec=32,
        ),
        config_fingerprint=_make_fp(),
        canon_ledger=_build_valid_canon(),
    )


def _make_db_finops(tmp_path: Path, ep_id: str) -> tuple[OrchestratorDB, FinOpsEngine]:
    db = OrchestratorDB(tmp_path / f"{ep_id}.db")
    db.register_or_activate_episode(
        episode_id=ep_id,
        program_id="prog_ag",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.FLOW_DROPZONE,
    )
    return db, FinOpsEngine(db, fx_usd_brl=5.80)


# ---------------------------------------------------------------------------
# 1. Prompts Versionados (SemVer + SHA-256 curto)
# ---------------------------------------------------------------------------


def test_prompts_expose_semver_and_deterministic_sha256_fingerprints() -> None:
    semver_re = re.compile(r"^\d+\.\d+\.\d+$")
    hex12_re = re.compile(r"^[0-9a-f]{12}$")
    modules = [sw_prompts, vd_prompts, critic_prompts, qa_prompts]
    fingerprints: set[str] = set()
    for mod in modules:
        assert semver_re.match(mod.PROMPT_VERSION)
        fp = mod.prompt_fingerprint()
        assert hex12_re.match(fp)
        assert fp == mod.prompt_fingerprint()
        fingerprints.add(fp)
    assert len(fingerprints) == 4


# ---------------------------------------------------------------------------
# 2. Agent_Canon_Screenwriter (Geração + Self-Repair D-53B->D-09 + FinOps REWORK)
# ---------------------------------------------------------------------------


def test_screenwriter_self_repair_on_canon_violation_records_first_pass_and_rework(
    tmp_path: Path,
) -> None:
    ep_id = "ep_sw_repair"
    db, finops = _make_db_finops(tmp_path, ep_id)
    env = _make_env(tmp_path, episode_id=ep_id)

    valid_bp = _build_valid_blueprint()
    # 1ª resposta viola integridade referencial D-53B -> D-09 (personagem fantasma)
    bad_bp = valid_bp.model_copy(
        update={"canon_refs": [*valid_bp.canon_refs, "D-09#char_inexistente"]}
    )

    resp_bad = ScreenwriterLLMResponse(
        has_real_conflict=True,
        conflict_rationale="Conflito real de cozinha.",
        retention_blueprint=bad_bp,
        fountain_script="INT. COZINHA - DIA\nConflito imediato.",
    )
    resp_good = ScreenwriterLLMResponse(
        has_real_conflict=True,
        conflict_rationale="Conflito real de cozinha corrigido com cânone válido.",
        retention_blueprint=valid_bp,
        fountain_script="INT. COZINHA - DIA\nConflito imediato com DUPLA.",
        proposed_episode_chain_entry=EpisodeChainEntry(
            ep_id=ep_id,
            micro_payoff_closed="Molho salvo no PAYOFF.",
            macro_cliffhanger_opened="Quem apagou o fogo principal?",
            next_ep_hook_seed="Abrir com a chama apagada no fogão.",
        ),
    )

    fake_model = _FakeChatModel(
        responses=[
            {
                "raw": _FakeRawMessage({"input_tokens": 1200, "output_tokens": 600}),
                "parsed": resp_bad,
                "parsing_error": None,
            },
            {
                "raw": _FakeRawMessage({"input_tokens": 1500, "output_tokens": 700}),
                "parsed": resp_good,
                "parsing_error": None,
            },
        ]
    )

    lessons = RetentionLessonsLedger(
        program_id="prog_ag",
        entries=[
            RetentionLessonEntry(
                episode_id="ep_00",
                lesson="Abrir com som de frigideira no segundo 0.0 aumenta retenção 3s.",
                observed_3s_hold_rate=0.74,
            )
        ],
    )
    agent = AgentCanonScreenwriter(
        model=fake_model,
        finops=finops,
        lessons_ledger=lessons,
    )
    out = agent.generate(env, attempt=1)

    assert out.has_real_conflict is True
    assert out.retention_blueprint is not None
    assert out.cost_usd == 0.0  # já gravado diretamente no FinOpsEngine sem dupla cobrança
    assert any(entry.ep_id == ep_id for entry in out.canon_ledger.episode_chain)

    assert agent.last_run is not None
    assert agent.last_run.attempts == 2
    assert fake_model.runnable is not None
    assert "D-09#char_inexistente" in fake_model.runnable.recorded_prompts[1]

    txs = db.list_finops_transactions(ep_id)
    assert [tx.coq_category for tx in txs] == [CoQCategory.FIRST_PASS, CoQCategory.REWORK]
    assert all(tx.cost_usd > 0.0 for tx in txs)
    db.close()


def test_screenwriter_raises_after_exhausting_two_repair_retries(tmp_path: Path) -> None:
    env = _make_env(tmp_path, episode_id="ep_sw_fail")
    bad_resp = ScreenwriterLLMResponse(
        has_real_conflict=True,
        conflict_rationale="Falta blueprint.",
        retention_blueprint=None,
        fountain_script="",
    )
    fake_model = _FakeChatModel(
        responses=[
            {
                "raw": _FakeRawMessage({"input_tokens": 500, "output_tokens": 100}),
                "parsed": bad_resp,
                "parsing_error": None,
            }
        ]
    )
    agent = AgentCanonScreenwriter(model=fake_model, max_repair_retries=2)
    with pytest.raises(AgentValidationError) as exc_info:
        agent.generate(env, attempt=1)
    assert exc_info.value.attempts == 3


# ---------------------------------------------------------------------------
# 3. Agent_Visual_Director (Sanitizador Culinário + Self-Repair validate_visual_prompt)
# ---------------------------------------------------------------------------


def test_culinary_lexical_sanitizer_neutralizes_safety_false_positives_and_adds_suffix() -> None:
    raw = (
        "Close-up 3D stylized chef segurando faca ensanguentada pronta para esfaquear "
        "o assado enquanto o azeite vai explodir na panela"
    )
    clean, changes = sanitize_culinary_prompt(raw)
    lower = clean.lower()
    assert "ensanguentada" not in lower
    assert "esfaquear" not in lower
    assert "explodir" not in lower
    assert MANDATORY_VIDEO_PROMPT_SUFFIX in lower
    assert len(changes) >= 4


def test_visual_director_self_repairs_invalid_prompt_and_records_rework(tmp_path: Path) -> None:
    ep_id = "ep_vd_01"
    db, finops = _make_db_finops(tmp_path, ep_id)
    env = _make_env(tmp_path, episode_id=ep_id)
    env.retention_blueprint = _build_valid_blueprint()
    env.fountain_script = "INT. COZINHA - DIA\nAção direta."

    bad_shot_plan = VisualDirectorLLMResponse(
        shots=[
            VisualShotPlan(
                shot_id="SH-01",
                component=BeatComponent.HOOK,
                pacing_mode=PacingMode.HIGH_ENERGY,
                duration_sec=3.0,
                atomic_action="Levantar tampa da panela",
                prompt="3D stylized Pixar kitchen scene without suffix",
                is_hero_shot=True,
            )
        ]
    )
    good_shot_plan = VisualDirectorLLMResponse(
        shots=[
            VisualShotPlan(
                shot_id="SH-01",
                component=BeatComponent.HOOK,
                pacing_mode=PacingMode.HIGH_ENERGY,
                duration_sec=3.0,
                atomic_action="Levantar tampa da panela revelando vapor dourado",
                prompt=(
                    "3D stylized close-up lifting copper lid over bubbling golden sauce, "
                    "using faca ensanguentada beside roast, "
                    f"{MANDATORY_VIDEO_PROMPT_SUFFIX}"
                ),
                is_hero_shot=True,
            ),
            VisualShotPlan(
                shot_id="SH-02",
                component=BeatComponent.PAYOFF,
                pacing_mode=PacingMode.BREATHING_ROOM,
                duration_sec=4.5,
                atomic_action="Servir prato principal finalizado na bancada",
                prompt=(
                    "3D stylized hero shot plating glossy dish on wooden counter, "
                    f"{MANDATORY_VIDEO_PROMPT_SUFFIX}"
                ),
                is_hero_shot=True,
            ),
        ]
    )

    fake_model = _FakeChatModel(
        responses=[
            {
                "raw": _FakeRawMessage({"input_tokens": 1000, "output_tokens": 400}),
                "parsed": bad_shot_plan,
                "parsing_error": None,
            },
            {
                "raw": _FakeRawMessage({"input_tokens": 1100, "output_tokens": 500}),
                "parsed": good_shot_plan,
                "parsing_error": None,
            },
        ]
    )

    director = AgentVisualDirector(model=fake_model, finops=finops)
    sb = director.plan_storyboard(env)

    assert len(sb.shots) == 2
    assert "ensanguentada" not in sb.shots[0].prompt.lower()
    assert MANDATORY_VIDEO_PROMPT_SUFFIX in sb.shots[0].prompt.lower()
    assert len(sb.shots[0].reference_uris) <= 6
    assert director.last_run is not None
    assert director.last_run.attempts == 2

    txs = db.list_finops_transactions(ep_id)
    assert [tx.coq_category for tx in txs] == [CoQCategory.FIRST_PASS, CoQCategory.REWORK]
    db.close()


# ---------------------------------------------------------------------------
# 4. Agent_Showrunner_Critic (Shadow Critic em M2/M3 + G-02 + APPRAISAL_QA)
# ---------------------------------------------------------------------------


def test_showrunner_critic_evaluates_m2_and_m3_with_g02_and_appraisal_qa(tmp_path: Path) -> None:
    ep_id = "ep_critic_01"
    db, finops = _make_db_finops(tmp_path, ep_id)
    env = _make_env(tmp_path, episode_id=ep_id)
    env.retention_blueprint = _build_valid_blueprint()

    # M2 (T-04/G-01-R1): APROVADO
    m2_model = _FakeChatModel(
        responses=[
            {
                "raw": _FakeRawMessage({"input_tokens": 900, "output_tokens": 250}),
                "parsed": ShowrunnerCriticLLMResponse(
                    decision=GateDecision.APROVADO,
                    rationale="Hook 0–2.8s sem saudações e Fechamento Duplo sólido.",
                    hook_score_0_10=9.2,
                    tension_score_0_10=8.9,
                    double_closure_ok=True,
                    clickbait_detected=False,
                ),
                "parsing_error": None,
            }
        ]
    )
    critic_m2 = AgentShowrunnerCritic(model=m2_model, finops=finops)
    res_m2 = critic_m2.evaluate_gate_detailed(env, gate_id="T-04/G-01-R1")
    assert res_m2.verdict.decision is GateDecision.APROVADO
    assert res_m2.revision_list is None
    assert res_m2.shadow_record.gate_id == "T-04/G-01-R1"

    # M3 (T-06/G-01-R2): REVISAO_DIRECIONADA gera G-02
    m3_model = _FakeChatModel(
        responses=[
            {
                "raw": _FakeRawMessage({"input_tokens": 950, "output_tokens": 300}),
                "parsed": ShowrunnerCriticLLMResponse(
                    decision=GateDecision.REVISAO_DIRECIONADA,
                    rationale="Mute-Test dos primeiros 5s precisa de ação mais clara no SH-01.",
                    hook_score_0_10=6.5,
                    tension_score_0_10=7.5,
                    mute_test_ok=False,
                    revision_items=[
                        CriticRevisionItemSpec(
                            shot_or_asset_id="SH-01",
                            timecode_or_frame="00:00:00",
                            severity=ReviewSeverity.CRITICA,
                            note="Ação visual do SH-01 pouco legível sem áudio no frame 0.",
                        )
                    ],
                ),
                "parsing_error": None,
            }
        ]
    )
    critic_m3 = AgentShowrunnerCritic(model=m3_model, finops=finops)
    res_m3 = critic_m3.evaluate_gate_detailed(env, gate_id="T-06/G-01-R2")
    assert res_m3.verdict.decision is GateDecision.REVISAO_DIRECIONADA
    assert res_m3.revision_list is not None
    assert len(res_m3.revision_list.items) == 1

    txs = db.list_finops_transactions(ep_id)
    assert [tx.coq_category for tx in txs] == [
        CoQCategory.APPRAISAL_QA,
        CoQCategory.APPRAISAL_QA,
    ]
    db.close()


# ---------------------------------------------------------------------------
# 5. Agent_Continuity_QA_Guardian (Rubrica 7 Atributos + Tie-Breaker < 0.75)
# ---------------------------------------------------------------------------


def _rubric_all(val: int) -> AttributeRubricScores:
    return AttributeRubricScores(
        facial_identity_hair=val,  # type: ignore[arg-type]
        wardrobe_buttons=val,  # type: ignore[arg-type]
        height_proportion_dupla=val,  # type: ignore[arg-type]
        stove_kitchen_set_plates=val,  # type: ignore[arg-type]
        prop_kit_hero_dish=val,  # type: ignore[arg-type]
        hands_fingers_utensil=val,  # type: ignore[arg-type]
        no_text_no_photorealism_drift=val,  # type: ignore[arg-type]
    )


def test_continuity_qa_tiebreaker_triggers_only_below_0_75_confidence(tmp_path: Path) -> None:
    ep_id = "ep_qa_tb"
    db, finops = _make_db_finops(tmp_path, ep_id)
    env = _make_env(tmp_path, episode_id=ep_id)
    shot = ShotState(
        shot_id="SH-01",
        idempotency_key=f"{ep_id}:SH-01:M4:v1",
        duration_sec=3.5,
        prompt=f"3D stylized shot, {MANDATORY_VIDEO_PROMPT_SUFFIX}",
        asset_path="jobs/ep_qa_tb/SH-01.mp4",
    )

    # Caso A: confidence = 0.88 (>= 0.75) -> tie-breaker NÃO é chamado
    primary_hi = _FakeChatModel(
        responses=[
            {
                "raw": _FakeRawMessage({"input_tokens": 800, "output_tokens": 200}),
                "parsed": ContinuityQALLMResponse(
                    rubric=_rubric_all(2),
                    confidence=0.88,
                    recommended_action=ShotRecoveryAction.APPROVE,
                ),
                "parsing_error": None,
            }
        ]
    )
    tb_unused = _FakeChatModel(responses=[])
    qa_hi = AgentContinuityQAGuardian(
        model=primary_hi,
        tiebreaker_model=tb_unused,
        finops=finops,
    )
    res_hi = qa_hi.evaluate_shot_detailed(shot, env)
    assert res_hi.tiebreaker_used is False
    assert res_hi.evaluation.passed is True
    assert res_hi.recommended_action is ShotRecoveryAction.APPROVE
    assert tb_unused.runnable is None

    # Caso B: confidence = 0.62 (< 0.75) -> tie-breaker É chamado e detecta defeito de cauda
    primary_lo = _FakeChatModel(
        responses=[
            {
                "raw": _FakeRawMessage({"input_tokens": 800, "output_tokens": 200}),
                "parsed": ContinuityQALLMResponse(
                    rubric=_rubric_all(2),
                    confidence=0.62,
                    recommended_action=ShotRecoveryAction.APPROVE,
                ),
                "parsing_error": None,
            }
        ]
    )
    tb_rubric = AttributeRubricScores(
        facial_identity_hair=2,
        wardrobe_buttons=2,
        height_proportion_dupla=2,
        stove_kitchen_set_plates=2,
        prop_kit_hero_dish=0,
        hands_fingers_utensil=2,
        no_text_no_photorealism_drift=2,
    )
    tb_used = _FakeChatModel(
        responses=[
            {
                "raw": _FakeRawMessage({"input_tokens": 900, "output_tokens": 250}),
                "parsed": ContinuityQALLMResponse(
                    rubric=tb_rubric,
                    confidence=0.93,
                    tail_only_defect=True,
                    error_code="TAIL_DISH_MORPH",
                    corrective_instruction="Cortar último 1.0s do plano.",
                    recommended_action=ShotRecoveryAction.TRIM_TAIL,
                ),
                "parsing_error": None,
            }
        ]
    )
    qa_lo = AgentContinuityQAGuardian(
        model=primary_lo,
        tiebreaker_model=tb_used,
        finops=finops,
    )
    res_lo = qa_lo.evaluate_shot_detailed(shot, env)
    assert res_lo.tiebreaker_used is True
    assert res_lo.evaluation.passed is False
    assert res_lo.evaluation.critical_zero is True
    assert res_lo.recommended_action is ShotRecoveryAction.TRIM_TAIL
    assert tb_used.runnable is not None
    assert tb_used.runnable.call_count == 1

    txs = db.list_finops_transactions(ep_id)
    assert len(txs) == 3  # 1 (hi) + 1 (lo primary) + 1 (lo tiebreaker)
    assert all(tx.coq_category is CoQCategory.APPRAISAL_QA for tx in txs)
    db.close()


def test_decide_recovery_action_covers_all_five_ladder_rungs() -> None:
    passing = _rubric_all(2)
    failing = AttributeRubricScores(
        facial_identity_hair=2,
        wardrobe_buttons=2,
        height_proportion_dupla=2,
        stove_kitchen_set_plates=2,
        prop_kit_hero_dish=2,
        hands_fingers_utensil=0,
        no_text_no_photorealism_drift=2,
    )
    base_shot = ShotState(
        shot_id="SH-01",
        idempotency_key="ep:SH-01:M4:v1",
        duration_sec=4.0,
        interaction_id="inter_01",
    )

    assert decide_recovery_action(
        rubric=passing, shot=base_shot, tail_only_defect=False
    ) is ShotRecoveryAction.APPROVE
    assert decide_recovery_action(
        rubric=failing, shot=base_shot, tail_only_defect=True
    ) is ShotRecoveryAction.TRIM_TAIL
    assert decide_recovery_action(
        rubric=failing,
        shot=base_shot,
        tail_only_defect=False,
        supports_conversational_edit=True,
    ) is ShotRecoveryAction.CONVERSATIONAL_EDIT
    assert decide_recovery_action(
        rubric=failing,
        shot=base_shot.model_copy(update={"conversational_edit_used": True}),
        tail_only_defect=False,
        supports_conversational_edit=True,
    ) is ShotRecoveryAction.REGENERATE
    assert decide_recovery_action(
        rubric=failing,
        shot=base_shot.model_copy(
            update={"conversational_edit_used": True, "regenerate_attempts": 2}
        ),
        tail_only_defect=False,
        supports_conversational_edit=True,
    ) is ShotRecoveryAction.FALLBACK_25D


def test_orchestrator_dependencies_defaults_to_four_real_agents(tmp_path: Path) -> None:
    db = OrchestratorDB(tmp_path / "defaults.db")
    try:
        deps = OrchestratorDependencies(
            db=db,
            finops=FinOpsEngine(db),
            media_provider=FlowDropzoneAdapter(jobs_base_dir=tmp_path / "jobs"),
            audio_engine=FakeAudioEngine(),
            mastering_engine=FakeMasteringEngine(),
            publisher=FakePublisher(),
        )
        assert isinstance(deps.screenwriter, AgentCanonScreenwriter)
        assert isinstance(deps.critic, AgentShowrunnerCritic)
        assert isinstance(deps.visual_director, AgentVisualDirector)
        assert isinstance(deps.qa_guardian, AgentContinuityQAGuardian)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 6. Auditoria --live: include_raw=True (AIMessage.usage_metadata) e VLM multimodal base64
# ---------------------------------------------------------------------------


def test_runtime_requests_include_raw_true_and_extracts_real_aimessage_usage_metadata(
    tmp_path: Path,
) -> None:
    """Confirma `include_raw=True` e extração real de `AIMessage.usage_metadata` -> FinOps > 0."""
    from langchain_core.messages import AIMessage

    from src.agents import AgentRole, StructuredAgentRuntime

    ep_id = "ep_live_usage"
    db, finops = _make_db_finops(tmp_path, ep_id)
    include_raw_flags: list[bool] = []

    class _RawInspectChatModel:
        def with_structured_output(
            self, schema: type[Any], *, include_raw: bool = False
        ) -> Any:
            del schema
            include_raw_flags.append(include_raw)
            ai_msg = AIMessage(
                content="",
                usage_metadata={
                    "input_tokens": 2400,
                    "output_tokens": 800,
                    "total_tokens": 3200,
                },
            )
            parsed = ShowrunnerCriticLLMResponse(
                decision=GateDecision.APROVADO,
                rationale="Uso real de AIMessage.usage_metadata validado.",
                hook_score_0_10=9.0,
                tension_score_0_10=8.8,
            )
            return _FakeStructuredRunnable(
                responses=[{"raw": ai_msg, "parsed": parsed, "parsing_error": None}]
            )

    runtime = StructuredAgentRuntime(
        AgentRole.SHOWRUNNER_CRITIC,
        model=_RawInspectChatModel(),
    )
    res = runtime.invoke_structured(
        ShowrunnerCriticLLMResponse,
        system_prompt="sys",
        user_prompt="usr",
        finops=finops,
        episode_id=ep_id,
        media_provider_mode=MediaProviderMode.FLOW_DROPZONE,
        base_coq_category=CoQCategory.APPRAISAL_QA,
        config_fingerprint=_make_fp(),
    )

    assert include_raw_flags == [True]
    assert res.total_input_tokens == 2400
    assert res.total_output_tokens == 800
    assert res.total_cost_usd > 0.0
    assert res.recorded_in_finops is True
    total_usd, _ = db.get_episode_spend_totals(ep_id)
    assert total_usd == pytest.approx(res.total_cost_usd, rel=1e-6)
    db.close()


def test_continuity_qa_attaches_base64_image_url_blocks_for_disk_frames_and_canon_sheets(
    tmp_path: Path,
) -> None:
    """Quando frames e folhas canônicas existem em disco, anexa blocos `image_url` base64."""
    import base64

    ep_id = "ep_qa_multimodal"
    db, finops = _make_db_finops(tmp_path, ep_id)
    env = _make_env(tmp_path, episode_id=ep_id)

    # Cria arquivos PNG reais em disco para frame, keyframe, DUPLA, Set_Plates e Prop_Kit
    frame_bytes = b"\x89PNG\r\n\x1a\nFRAME_01_BYTES"
    kf_bytes = b"\x89PNG\r\n\x1a\nKEYFRAME_BYTES"
    dupla_bytes = b"\x89PNG\r\n\x1a\nDUPLA_SHEET_BYTES"
    plate_bytes = b"\x89PNG\r\n\x1a\nSET_PLATE_BYTES"
    prop_bytes = b"\x89PNG\r\n\x1a\nPROP_KIT_BYTES"

    frame_path = tmp_path / "frame_01.png"
    kf_path = tmp_path / "sh01_keyframe.png"
    dupla_path = tmp_path / "dupla_height_sheet.png"
    plate_path = tmp_path / "set_plate_wide.png"
    prop_path = tmp_path / "prop_kit.png"

    frame_path.write_bytes(frame_bytes)
    kf_path.write_bytes(kf_bytes)
    dupla_path.write_bytes(dupla_bytes)
    plate_path.write_bytes(plate_bytes)
    prop_path.write_bytes(prop_bytes)

    assert env.canon_ledger is not None
    canon = env.canon_ledger.model_copy(deep=True)
    canon.dupla_height_sheet = canon.dupla_height_sheet.model_copy(
        update={"reference_image_uri": str(dupla_path)}
    )
    canon.set_plates[0] = canon.set_plates[0].model_copy(
        update={"empty_plate_uri": str(plate_path)}
    )
    canon.prop_kit = canon.prop_kit.model_copy(update={"sheet_uri": str(prop_path)})
    env.canon_ledger = canon

    shot = ShotState(
        shot_id="SH-01",
        idempotency_key=f"{ep_id}:SH-01:M4:v1",
        duration_sec=3.5,
        keyframe_uri=str(kf_path),
        asset_path=str(tmp_path / "SH-01.mp4"),
        prompt=f"3D stylized shot, {MANDATORY_VIDEO_PROMPT_SUFFIX}",
    )

    captured_human_contents: list[Any] = []

    class _CaptureMultimodalModel:
        def __init__(self, resp: ContinuityQALLMResponse) -> None:
            self._resp = resp

        def with_structured_output(
            self, schema: type[Any], *, include_raw: bool = False
        ) -> Any:
            del schema, include_raw
            resp = self._resp

            class _Runner:
                def invoke(self, messages: Sequence[Any]) -> Any:
                    captured_human_contents.append(messages[-1].content)
                    return {
                        "raw": _FakeRawMessage({"input_tokens": 1000, "output_tokens": 200}),
                        "parsed": resp,
                        "parsing_error": None,
                    }

            return _Runner()

    primary_model = _CaptureMultimodalModel(
        ContinuityQALLMResponse(
            rubric=_rubric_all(2),
            confidence=0.60,  # < 0.75 para verificar que o tie-breaker também recebe as imagens
            recommended_action=ShotRecoveryAction.APPROVE,
        )
    )
    tb_model = _CaptureMultimodalModel(
        ContinuityQALLMResponse(
            rubric=_rubric_all(2),
            confidence=0.95,
            recommended_action=ShotRecoveryAction.APPROVE,
        )
    )

    qa = AgentContinuityQAGuardian(
        model=primary_model,
        tiebreaker_model=tb_model,
        finops=finops,
    )
    res = qa.evaluate_shot_detailed(
        shot,
        env,
        frame_image_paths=[frame_path],
    )

    assert res.tiebreaker_used is True
    assert len(captured_human_contents) == 2  # primário + tie-breaker

    expected_b64s = {
        base64.b64encode(raw).decode("ascii")
        for raw in (frame_bytes, kf_bytes, dupla_bytes, plate_bytes, prop_bytes)
    }
    for content in captured_human_contents:
        assert isinstance(content, list)
        assert content[0]["type"] == "text"
        image_blocks = [blk for blk in content[1:] if blk.get("type") == "image_url"]
        assert len(image_blocks) == 5
        urls = [blk["image_url"]["url"] for blk in image_blocks]
        assert all(url.startswith("data:image/png;base64,") for url in urls)
        extracted_b64s = {url.split(",", 1)[1] for url in urls}
        assert extracted_b64s == expected_b64s
    db.close()
