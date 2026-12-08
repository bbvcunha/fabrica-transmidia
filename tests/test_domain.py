"""Testes unitários dos schemas de domínio Pydantic v2 (`src/domain/`)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from src.domain import (
    AIDisclosure,
    AssumptionEntry,
    AssumptionLog,
    AutonomyPolicy,
    AutonomyStage,
    BeatComponent,
    CanonStateLedger,
    CharacterCanonEntry,
    ConfigFingerprint,
    CoQCategory,
    CoverFrames,
    DistributionHandoverPack,
    DUPLAHeightSheet,
    EndingStrategy,
    EpisodeChainEntry,
    ExceptionPriority,
    ExceptionTicket,
    ExecutionProfile,
    GateDecision,
    GateDecisionRecord,
    HandsSheet,
    HeroDish,
    HITLChannel,
    JobStatus,
    LegalAccessRecord,
    LegalAccessStatus,
    MediaProviderMode,
    PacingMode,
    PropItem,
    PropKit,
    RetentionBeat,
    RetentionBlueprint,
    ReviewRevisionItem,
    ReviewRevisionList,
    ReviewSeverity,
    ReviewStatus,
    RiskEntry,
    RiskRegister,
    RiskType,
    RTMTraceabilityItem,
    SetPlate,
    ShotRecoveryAction,
    SourceGenre,
    TechnicalControlLog,
)


def _sample_fingerprint() -> ConfigFingerprint:
    return ConfigFingerprint(
        git_commit="96684cd",
        prompt_template_version="v2.0.0",
        llm_model_id="gemini-2.5-pro",
        media_provider_mode=MediaProviderMode.FLOW_DROPZONE,
        media_model_id="gemini-omni-1.2-flash",
        seed=42,
        ffmpeg_version="6.1.1",
    )


def _build_valid_canon() -> CanonStateLedger:
    return CanonStateLedger(
        program_id="prog_cozinha_01",
        characters=[
            CharacterCanonEntry(
                canon_ref="D-09#char_01",
                name="Marina",
                visual_attributes_desc=(
                    "3D estilizado cinematográfico, olhos expressivos, cabelo castanho."
                ),
                wardrobe_lock="Dólmã branco abotoamento duplo 2x3 e avental azul-marinho.",
                height_cm=165.0,
                voice_cast_id="voice_ptbr_marina_01",
            ),
            CharacterCanonEntry(
                canon_ref="D-09#char_02",
                name="Lucas",
                visual_attributes_desc=(
                    "3D estilizado cinematográfico, barba curta bem definida, luz quente."
                ),
                wardrobe_lock="Camisa linho bege com mangas dobradas e avental caramelo.",
                height_cm=182.0,
                voice_cast_id="voice_ptbr_lucas_01",
            ),
        ],
        dupla_height_sheet=DUPLAHeightSheet(
            character_refs=["D-09#char_01", "D-09#char_02"],
            height_ratios={"D-09#char_01": 1.0, "D-09#char_02": 1.103},
            reference_image_uri="assets/d16/dupla_height_sheet.png",
        ),
        set_plates=[
            SetPlate(
                canon_ref="D-09#set_cozinha_wide",
                location_ref="D-09#set_cozinha",
                camera_angle="WIDE_MASTER",
                lighting_profile="golden_hour_warm",
                empty_plate_uri="assets/d15/cozinha_wide.png",
                top_down_map_uri="assets/d15/cozinha_planta.png",
            ),
            SetPlate(
                canon_ref="D-09#set_cozinha_table",
                location_ref="D-09#set_cozinha",
                camera_angle="TABLE_2SHOT",
                lighting_profile="golden_hour_warm",
                empty_plate_uri="assets/d15/cozinha_table.png",
                top_down_map_uri="assets/d15/cozinha_planta.png",
            ),
            SetPlate(
                canon_ref="D-09#set_cozinha_stove",
                location_ref="D-09#set_cozinha",
                camera_angle="STOVE_SIDE",
                lighting_profile="golden_hour_warm",
                empty_plate_uri="assets/d15/cozinha_stove.png",
                top_down_map_uri="assets/d15/cozinha_planta.png",
            ),
            SetPlate(
                canon_ref="D-09#set_cozinha_overhead",
                location_ref="D-09#set_cozinha",
                camera_angle="COUNTER_OVERHEAD",
                lighting_profile="golden_hour_warm",
                empty_plate_uri="assets/d15/cozinha_overhead.png",
                top_down_map_uri="assets/d15/cozinha_planta.png",
            ),
        ],
        prop_kit=PropKit(
            kit_id="kit_cozinha_v1",
            sheet_uri="assets/d15/prop_kit_sheet.png",
            items=[
                PropItem(
                    canon_ref="D-09#prop_frigideira",
                    name="Frigideira Ferro Fundido",
                    description="Frigideira preta fosca 26cm com cabo curto.",
                    reference_uri="assets/d15/prop_frigideira.png",
                ),
            ],
        ),
        hero_dishes=[
            HeroDish(
                canon_ref="D-09#hero_dish_ep01",
                episode_id="ep_01",
                dish_name="Omelete Cremosa de Ervas",
                anchor_image_uri="assets/d10/ep01_hero_dish.png",
                visual_state_notes="Dourado suave uniforme, ervas frescas picadas e vapor leve.",
            )
        ],
        hands_sheets=[
            HandsSheet(
                canon_ref="D-09#hands_char_01",
                character_ref="D-09#char_01",
                skin_and_sleeve_notes="Punho branco do dólmã visível, pele com SSS suave.",
                reference_image_uri="assets/d16/hands_marina.png",
            )
        ],
        episode_chain=[
            EpisodeChainEntry(
                ep_id="ep_01",
                micro_payoff_closed="Temperatura baixa e manteiga fria salvam a cremosidade.",
                macro_cliffhanger_opened="O molho secreto do jantar começa a talhar no fogão.",
                next_ep_hook_seed="Como recuperar um molho emulsionado talhado em 30 segundos.",
            )
        ],
        config_fingerprint=_sample_fingerprint(),
    )


def _words(n: int, prefix: str = "palavra") -> str:
    return " ".join(f"{prefix}{i}" for i in range(1, n + 1))


def _build_valid_blueprint(
    *,
    duration: int = 55,
    ending: EndingStrategy = EndingStrategy.SERIAL_CLIFFHANGER,
    hook_line: str | None = None,
    hook_start: float = 0.0,
    hook_end: float = 2.8,
    strict_word_rate: bool = False,
) -> RetentionBlueprint:
    """Constroi `D-53B` válido com ~2.6 palavras/s e todas as 7 regras atendidas."""
    # ~143 palavras para 55s (~2.60 pal/s)
    beats = [
        RetentionBeat(
            beat_id="B01",
            component=BeatComponent.HOOK,
            start_sec=hook_start,
            end_sec=hook_end,
            visual_disruptor="Frigideira soltando fumaça enquanto ovo resseca no frame 0.",
            spoken_line=hook_line
            or "Quase todo mundo estraga a omelete nos primeiros cinco segundos de fogo alto.",
            pacing_mode=PacingMode.HIGH_ENERGY,
            open_loop_opened="LOOP_01",
            mapped_shot_ids=["SH-01"],
        ),
        RetentionBeat(
            beat_id="B02",
            component=BeatComponent.PROMESSA,
            start_sec=3.0,
            end_sec=7.0,
            visual_disruptor="Lucas puxa a frigideira do fogo e mostra o erro clássico.",
            spoken_line=_words(16, "promessa"),
            pacing_mode=PacingMode.HIGH_ENERGY,
            mapped_shot_ids=["SH-02"],
        ),
        RetentionBeat(
            beat_id="B03",
            component=BeatComponent.PROGRESSAO,
            start_sec=7.0,
            end_sec=22.0,
            visual_disruptor="Comparação lado a lado da coagulação das proteínas do ovo.",
            spoken_line=_words(36, "progresso"),
            pacing_mode=PacingMode.CONTROLLED,
            mapped_shot_ids=["SH-03"],
        ),
        RetentionBeat(
            beat_id="B04",
            component=BeatComponent.REHOOK,
            start_sec=22.0,
            end_sec=28.0,
            visual_disruptor="Close-up da manteiga fria entrando fora da chama.",
            spoken_line=_words(16, "rehooka"),
            pacing_mode=PacingMode.HIGH_ENERGY,
            open_loop_opened="LOOP_02",
            mapped_shot_ids=["SH-04"],
        ),
        RetentionBeat(
            beat_id="B05",
            component=BeatComponent.REHOOK,
            start_sec=28.0,
            end_sec=34.0,
            visual_disruptor="Movimento contínuo do fouet criando emulsão brilhante.",
            spoken_line=_words(16, "rehookb"),
            pacing_mode=PacingMode.HIGH_ENERGY,
            open_loop_closed="LOOP_02",
            mapped_shot_ids=["SH-05"],
        ),
        RetentionBeat(
            beat_id="B06",
            component=BeatComponent.PAYOFF,
            start_sec=34.0,
            end_sec=52.0,
            visual_disruptor="Corte lento revelando centro cremoso do Hero_Dish.",
            spoken_line=_words(34, "payoff"),
            pacing_mode=PacingMode.BREATHING_ROOM,
            open_loop_closed="LOOP_01",
            mapped_shot_ids=["SH-06"],
        ),
        RetentionBeat(
            beat_id="B07",
            component=BeatComponent.CONTINUIDADE,
            start_sec=52.0,
            end_sec=55.0,
            visual_disruptor="Panela ao fundo ferve e ameaça talhar o molho seguinte.",
            spoken_line=_words(10, "cont"),
            pacing_mode=PacingMode.HIGH_ENERGY,
            open_loop_opened="LOOP_SERIAL_02"
            if ending is EndingStrategy.SERIAL_CLIFFHANGER
            else None,
            mapped_shot_ids=["SH-07"],
        ),
    ]
    rtm = [
        RTMTraceabilityItem(
            beat_id=b.beat_id,
            shot_id=b.mapped_shot_ids[0],
            canon_refs=["D-09#char_01", "D-09#set_cozinha"],
            qc_gate="G-01-R2",
        )
        for b in beats
    ]
    return RetentionBlueprint(
        duration_target_sec=duration,
        source_genre=SourceGenre.CULINARY_STORY,
        core_misconception_or_conflict="Achar que fogo alto faz omelete mais macia e rápida.",
        canon_refs=["D-09#char_01", "D-09#char_02", "D-09#set_cozinha"],
        ending_strategy=ending,
        micro_promise_closed_in_payoff=(
            "Omelete cremosa servida no ponto exato com técnica de fogo controlado."
            if ending is EndingStrategy.SERIAL_CLIFFHANGER
            else None
        ),
        macro_cliffhanger_opened=(
            "No próximo episódio, o molho do jantar talha diante da dupla."
            if ending is EndingStrategy.SERIAL_CLIFFHANGER
            else None
        ),
        out_of_scope_constraints=[
            "Proibido lip-sync prolongado de diálogo em close-up",
            "Proibido utensílio fora do Prop_Kit",
        ],
        beats=beats,
        rtm_traceability=rtm,
        strict_word_rate=strict_word_rate,
    )


# ---------------------------------------------------------------------------
# Enums & Governança (G-01..G-06, D-01B, ConfigFingerprint, AutonomyPolicy)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_domain_enums_expose_mandatory_values() -> None:
    """Confirma presença dos valores obrigatórios congelados em Doc 08/09."""
    assert JobStatus.UNKNOWN == "UNKNOWN"
    assert ExecutionProfile.PROFILE_REEL_VIRAL == "PROFILE_REEL_VIRAL"
    assert MediaProviderMode.FLOW_DROPZONE == "flow_dropzone"
    assert EndingStrategy.SERIAL_CLIFFHANGER == "SERIAL_CLIFFHANGER"
    assert ShotRecoveryAction.FALLBACK_25D == "FALLBACK_25D"
    assert CoQCategory.APPRAISAL_QA == "APPRAISAL_QA"
    assert RiskType.OPPORTUNITY == "OPPORTUNITY"


@pytest.mark.unit
def test_governance_schemas_valid_and_rejections() -> None:
    """Valida `G-01`..`G-06`, `D-01B` e travas de consistência interna."""
    fp = _sample_fingerprint()

    g01 = GateDecisionRecord(
        gate_id="G-01-R1",
        task_id="T-04",
        artifact_versions=["D-53B:v001", "D-08:v001"],
        decision=GateDecision.APROVADO,
        approvers=["#03 EP"],
        config_fingerprint=fp,
    )
    assert g01.artifact_id == "G-01"

    with pytest.raises(ValidationError, match="APROVADO_COM_CORTES"):
        GateDecisionRecord(
            gate_id="G-01-R2",
            task_id="T-06",
            artifact_versions=["D-13:v001"],
            decision=GateDecision.APROVADO_COM_CORTES,
            approvers=["#03 EP"],
            conditions=[],
        )

    g02 = ReviewRevisionList(
        review_id="REV-001",
        task_id="T-06",
        items=[
            ReviewRevisionItem(
                shot_or_asset_id="SH-03",
                timecode_or_frame="00:00:12:04",
                severity=ReviewSeverity.CRITICA,
                note="Ajustar proporção de altura conforme DUPLA_Height_Sheet.",
                status=ReviewStatus.ABERTA,
            )
        ],
    )
    assert g02.open_critical_count == 1

    with pytest.raises(ValidationError, match="pass_fail=False"):
        TechnicalControlLog(
            check_id="G-03-R3",
            validator_tool="test",
            target_artifact="ep01.mp4",
            pass_fail=False,
            errors=[],
        )

    with pytest.raises(ValidationError, match="pass_fail=True"):
        TechnicalControlLog(
            check_id="G-03-R3",
            validator_tool="test",
            target_artifact="ep01.mp4",
            pass_fail=True,
            errors=["erro inesperado"],
        )

    g04 = ExceptionTicket(
        ticket_id="EXC-001",
        priority=ExceptionPriority.P0,
        origin_task="T-25",
        impacted_tasks=["T-26", "T-31"],
        cost_schedule_impact="+US$ 1.20 / +15min",
        cost_delta_usd=1.20,
        mitigation_plan="Aplicar FALLBACK_25D no SH-05.",
    )
    assert g04.artifact_id == "G-04"

    g05 = LegalAccessRecord(
        record_id="LIC-001",
        entity_or_asset="Epidemic Sound Track #991",
        rights_scope="Mundial, perpétuo, redes sociais comerciais",
        commercial_use_allowed=True,
        access_status=LegalAccessStatus.ATIVO,
    )
    assert g05.artifact_id == "G-05"

    g06 = RiskRegister(
        program_id="prog_cozinha_01",
        entries=[
            RiskEntry(
                risk_id="R-01",
                risk_type=RiskType.THREAT,
                title="Deprecação de modelo",
                trigger="HTTP 404 ou mudança de tarifa",
                pre_approved_response="Trocar model_id no MediaProviderAdapter",
                owner="Core_Pipeline_FinOps",
            )
        ],
    )
    assert g06.artifact_id == "G-06"

    with pytest.raises(ValidationError, match="duplicados"):
        RiskRegister(
            program_id="prog_cozinha_01",
            entries=[g06.entries[0], g06.entries[0]],
        )

    d01b = AssumptionLog(
        program_id="prog_cozinha_01",
        assumptions=[
            AssumptionEntry(
                assumption_id="A-01",
                category="finops",
                statement="Tarifa Omni 1.2 Flash ~US$ 0.07/s em 720p.",
                validation_method="Teste empírico Semana 1",
                owner="#03 EP",
            )
        ],
    )
    assert d01b.artifact_id == "D-01B"


@pytest.mark.unit
def test_autonomy_policy_graduation_and_circuit_breaker() -> None:
    """Valida transição HITL Estágio 1->2->3 e rollback automático por Circuit Breaker."""
    policy = AutonomyPolicy()
    assert policy.current_stage is AutonomyStage.STAGE_1_CALIBRATION_HITL
    assert HITLChannel.TELEGRAM in policy.hitl_notification_channels
    assert HITLChannel.WHATSAPP in policy.hitl_notification_channels
    assert policy.requires_human_approval("T-04/G-01-R1") is True
    assert policy.requires_human_approval("T-31/Master_Release") is True

    assert (
        policy.can_graduate_to_stage_2(
            consecutive_first_pass_approvals=5,
            shadow_critic_agreement_rate=0.92,
            post_publish_3s_hold_rate_avg=0.65,
        )
        is True
    )
    assert (
        policy.can_graduate_to_stage_2(
            consecutive_first_pass_approvals=4,
            shadow_critic_agreement_rate=0.95,
            post_publish_3s_hold_rate_avg=0.70,
        )
        is False
    )

    stage2 = policy.model_copy(update={"current_stage": AutonomyStage.STAGE_2_SEMI_AUTO})
    assert stage2.requires_human_approval("T-04/G-01-R1") is False
    assert stage2.requires_human_approval("T-31/Master_Release") is True
    assert (
        stage2.can_graduate_to_stage_3(
            consecutive_t31_first_pass_approvals=5,
            qc_escapes_count=0,
        )
        is True
    )
    assert (
        stage2.can_graduate_to_stage_3(
            consecutive_t31_first_pass_approvals=5,
            qc_escapes_count=1,
        )
        is False
    )

    triggers = stage2.evaluate_circuit_breaker(
        recent_3s_hold_rates=[0.62, 0.41, 0.39],
        finops_consumption_pct=0.91,
        internal_rejection_rounds=3,
    )
    assert len(triggers) == 3


# ---------------------------------------------------------------------------
# Canon (D-09) & Ativos Canônicos do Benchmark
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_canon_state_ledger_valid_and_ref_collection() -> None:
    """Ledger canônico válido reúne todas as referências `D-09#...`."""
    canon = _build_valid_canon()
    refs = canon.all_canon_refs()
    assert "D-09#char_01" in refs
    assert "D-09#char_02" in refs
    assert "D-09#set_cozinha" in refs
    assert "D-09#prop_frigideira" in refs
    assert "D-09#hero_dish_ep01" in refs
    assert "D-09#hands_char_01" in refs


@pytest.mark.unit
@pytest.mark.parametrize(
    ("model_cls", "payload"),
    [
        (
            CharacterCanonEntry,
            {
                "canon_ref": "D-09#char_01",
                "name": "Marina",
                "visual_attributes_desc": "3D estilizado cinematográfico expressivo.",
                "wardrobe_lock": "Dólmã branco duplo 2x3.",
                "height_cm": 165.0,
                "is_real_person_photo": True,
            },
        ),
        (
            DUPLAHeightSheet,
            {
                "character_refs": ["D-09#char_01", "D-09#char_02"],
                "height_ratios": {"D-09#char_01": 1.0, "D-09#char_02": 1.1},
                "reference_image_uri": "assets/dupla.png",
                "is_real_person_photo": True,
            },
        ),
        (
            SetPlate,
            {
                "canon_ref": "D-09#set_cozinha_wide",
                "location_ref": "D-09#set_cozinha",
                "camera_angle": "WIDE_MASTER",
                "lighting_profile": "golden_hour",
                "empty_plate_uri": "assets/wide.png",
                "top_down_map_uri": "assets/map.png",
                "is_real_person_photo": True,
            },
        ),
        (
            PropKit,
            {
                "kit_id": "kit_01",
                "sheet_uri": "assets/kit.png",
                "items": [
                    {
                        "canon_ref": "D-09#prop_01",
                        "name": "Espátula",
                        "description": "Espátula de silicone cinza.",
                        "reference_uri": "assets/esp.png",
                    }
                ],
                "is_real_person_photo": True,
            },
        ),
        (
            HeroDish,
            {
                "canon_ref": "D-09#hero_01",
                "episode_id": "ep_01",
                "dish_name": "Prato",
                "anchor_image_uri": "assets/dish.png",
                "visual_state_notes": "Finalizado com ervas frescas.",
                "is_real_person_photo": True,
            },
        ),
        (
            HandsSheet,
            {
                "canon_ref": "D-09#hands_01",
                "character_ref": "D-09#char_01",
                "skin_and_sleeve_notes": "Punho branco dobrado e pele SSS.",
                "reference_image_uri": "assets/hands.png",
                "is_real_person_photo": True,
            },
        ),
    ],
)
def test_canon_assets_forbid_real_person_photos(
    model_cls: type[Any], payload: dict[str, Any]
) -> None:
    """Todos os ativos canônicos devem rejeitar `is_real_person_photo=True`."""
    with pytest.raises(ValidationError):
        model_cls.model_validate(payload)


@pytest.mark.unit
def test_canon_requires_at_least_four_set_plates() -> None:
    """`CanonStateLedger` exige no mínimo 4 `SetPlate` (Doc 08 Seção 3)."""
    canon = _build_valid_canon()
    data = canon.model_dump()
    data["set_plates"] = data["set_plates"][:3]
    with pytest.raises(ValidationError):
        CanonStateLedger.model_validate(data)


# ---------------------------------------------------------------------------
# RetentionBlueprint (D-53B) — Todas as 7 Regras Duras Zero-LLM
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_retention_blueprint_valid_55s_serial_cliffhanger() -> None:
    """Blueprint completo de 55s atende todas as 7 regras e fica na janela ótima PT-BR."""
    bp = _build_valid_blueprint(strict_word_rate=True)
    assert bp.artifact_id == "D-53B"
    assert bp.is_within_optimal_word_rate is True
    assert bp.word_rate_warnings == []


@pytest.mark.unit
def test_retention_rule_1_hook_timing_and_component() -> None:
    """Regra 1: primeiro beat deve ser HOOK, começar em 0.0s e terminar <= 3.0s."""
    with pytest.raises(ValidationError, match="Regra 1"):
        _build_valid_blueprint(hook_start=0.5, hook_end=2.8)

    with pytest.raises(ValidationError, match="Regra 1"):
        _build_valid_blueprint(hook_start=0.0, hook_end=3.2)


@pytest.mark.unit
@pytest.mark.parametrize(
    "forbidden_line",
    [
        "Olá pessoal, vamos cozinhar a omelete perfeita com fogo baixo hoje na cozinha!",
        "OI GENTE, você provavelmente sempre errou o ponto dessa omelete cremosa!",
        "Hoje eu vou falar sobre o segredo real da omelete cremosa de restaurante!",
        "Nesse video você descobre como nunca mais queimar sua omelete de manhã!",
    ],
)
def test_retention_rule_2_blocks_forbidden_hook_openers(forbidden_line: str) -> None:
    """Regra 2: bloqueia saudações e preâmbulos no HOOK (case-insensitive e sem acento)."""
    with pytest.raises(ValidationError, match="Regra 2"):
        _build_valid_blueprint(hook_line=forbidden_line)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("duration", "rehook_count"),
    [
        (30, 0),
        (55, 1),
        (90, 2),
    ],
)
def test_retention_rule_3_enforces_minimum_rehooks_by_duration(
    duration: int, rehook_count: int
) -> None:
    """Regra 3: exige 1 REHOOK (<=40s), 2 (41-75s) e 3 (76-120s)."""
    words_needed = int(duration * 2.5)
    beats: list[RetentionBeat] = [
        RetentionBeat(
            beat_id="B01",
            component=BeatComponent.HOOK,
            start_sec=0.0,
            end_sec=2.5,
            visual_disruptor="Corte abrupto no erro culinário.",
            spoken_line="Esse erro destrói o prato antes mesmo de aquecer a panela.",
            pacing_mode=PacingMode.HIGH_ENERGY,
            open_loop_opened="L1",
            mapped_shot_ids=["SH-01"],
        )
    ]
    cursor = 2.5
    for idx in range(rehook_count):
        beats.append(
            RetentionBeat(
                beat_id=f"R{idx + 1}",
                component=BeatComponent.REHOOK,
                start_sec=cursor,
                end_sec=cursor + 4.0,
                visual_disruptor="Virada de textura na frigideira.",
                spoken_line=_words(10, f"rh{idx}"),
                pacing_mode=PacingMode.HIGH_ENERGY,
                mapped_shot_ids=[f"SH-R{idx + 1}"],
            )
        )
        cursor += 4.0

    remaining_words = max(10, words_needed - 11 - rehook_count * 10)
    beats.append(
        RetentionBeat(
            beat_id="B_PAY",
            component=BeatComponent.PAYOFF,
            start_sec=cursor,
            end_sec=duration - 3.0,
            visual_disruptor="Prato finalizado com brilho.",
            spoken_line=_words(remaining_words - 6, "pay"),
            pacing_mode=PacingMode.BREATHING_ROOM,
            open_loop_closed="L1",
            mapped_shot_ids=["SH-PAY"],
        )
    )
    beats.append(
        RetentionBeat(
            beat_id="B_CONT",
            component=BeatComponent.CONTINUIDADE,
            start_sec=duration - 3.0,
            end_sec=float(duration),
            visual_disruptor="Gancho para o próximo episódio.",
            spoken_line=_words(6, "fim"),
            pacing_mode=PacingMode.HIGH_ENERGY,
            mapped_shot_ids=["SH-CONT"],
        )
    )
    rtm = [
        RTMTraceabilityItem(
            beat_id=b.beat_id,
            shot_id=b.mapped_shot_ids[0],
            canon_refs=["D-09#char_01"],
            qc_gate="G-01-R2",
        )
        for b in beats
    ]

    with pytest.raises(ValidationError, match="Regra 3"):
        RetentionBlueprint(
            duration_target_sec=duration,
            source_genre=SourceGenre.CULINARY_STORY,
            core_misconception_or_conflict="Conflito culinário direto.",
            canon_refs=["D-09#char_01"],
            ending_strategy=EndingStrategy.SERIAL_CLIFFHANGER,
            micro_promise_closed_in_payoff="Micro-promessa fechada.",
            macro_cliffhanger_opened="Macro-tensão aberta nos últimos 3s.",
            out_of_scope_constraints=["Sem lip-sync"],
            beats=beats,
            rtm_traceability=rtm,
        )


@pytest.mark.unit
def test_retention_rule_4_open_loops_must_close() -> None:
    """Regra 4: loop aberto fora de CONTINUIDADE sem fechamento deve falhar."""
    bp = _build_valid_blueprint()
    data = bp.model_dump()
    # Remove fechamento de LOOP_01 em B06
    data["beats"][5]["open_loop_closed"] = None
    with pytest.raises(ValidationError, match="Regra 4"):
        RetentionBlueprint.model_validate(data)


@pytest.mark.unit
def test_retention_rule_5_serial_cliffhanger_requires_double_close() -> None:
    """Regra 5: SERIAL_CLIFFHANGER exige Fechamento Duplo completo."""
    bp = _build_valid_blueprint()
    data = bp.model_dump()
    data["micro_promise_closed_in_payoff"] = ""
    with pytest.raises(ValidationError, match="Regra 5"):
        RetentionBlueprint.model_validate(data)

    data2 = bp.model_dump()
    data2["macro_cliffhanger_opened"] = None
    with pytest.raises(ValidationError, match="Regra 5"):
        RetentionBlueprint.model_validate(data2)


@pytest.mark.unit
def test_retention_rule_6_word_rate_hard_and_strict_limits() -> None:
    """Regra 6: rejeita fora de 2.0-3.0 pal/s e suporta modo estrito 2.4-2.8 com aviso."""
    bp = _build_valid_blueprint()
    # Abaixo de 2.0 pal/s -> falha dura
    sparse = bp.model_dump()
    for beat in sparse["beats"][1:]:
        beat["spoken_line"] = "Texto curto demais."
    with pytest.raises(ValidationError, match="Regra 6"):
        RetentionBlueprint.model_validate(sparse)

    # Entre 2.0 e 2.4 (~2.15 pal/s -> 118 palavras em 55s): passa no modo padrão com aviso,
    # mas falha com strict_word_rate=True.
    mid_low = bp.model_dump()
    mid_low["beats"][2]["spoken_line"] = _words(11, "progresso")  # reduz 25 palavras (~118 total)
    accepted = RetentionBlueprint.model_validate(mid_low)
    assert accepted.is_within_optimal_word_rate is False
    assert len(accepted.word_rate_warnings) == 1

    mid_low["strict_word_rate"] = True
    with pytest.raises(ValidationError, match="Regra 6"):
        RetentionBlueprint.model_validate(mid_low)


@pytest.mark.unit
def test_retention_rule_7_constraints_and_rtm_coverage() -> None:
    """Regra 7: exige out_of_scope_constraints não vazio e RTM cobrindo todos os beats."""
    bp = _build_valid_blueprint()

    missing_rtm = bp.model_dump()
    missing_rtm["rtm_traceability"] = missing_rtm["rtm_traceability"][:-1]
    with pytest.raises(ValidationError, match="Regra 7"):
        RetentionBlueprint.model_validate(missing_rtm)

    empty_constraints = bp.model_dump()
    empty_constraints["out_of_scope_constraints"] = []
    with pytest.raises(ValidationError):
        RetentionBlueprint.model_validate(empty_constraints)


# ---------------------------------------------------------------------------
# DistributionHandoverPack (D-48B)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_handover_pack_locks_ai_disclosure_and_validates_fields() -> None:
    """`D-48B` trava `is_ai_generated=True`, valida SHA-256, capas e hashtags."""
    pack = DistributionHandoverPack(
        episode_id="ep_01",
        master_video_uri="jobs/ep_01/master_ep01_1080x1920.mp4",
        master_sha256="a" * 64,
        title_hook="O erro de 5 segundos na omelete",
        cover_frames=CoverFrames(
            frame_9x16_uri="jobs/ep_01/cover_9x16.png",
            crop_4x5_uri="jobs/ep_01/cover_4x5.png",
        ),
        caption_copy="Você também aumentava o fogo no início? Parte 2 amanhã!",
        hashtags=["#culinaria", "#omelete", "#animacao3d"],
        episode_chain_ref="D-09#episode_chain/ep_01",
        audio_license_ref="G-05#LIC-001",
    )
    assert pack.ai_disclosure.is_ai_generated is True
    assert pack.ai_disclosure.policy == "ALWAYS_DECLARE_NATIVELY"

    with pytest.raises(ValidationError):
        AIDisclosure.model_validate({"is_ai_generated": False})

    with pytest.raises(ValidationError, match="SHA-256"):
        DistributionHandoverPack.model_validate(
            {**pack.model_dump(), "master_sha256": "curto"}
        )

    with pytest.raises(ValidationError, match="Hashtag inválida"):
        DistributionHandoverPack.model_validate(
            {**pack.model_dump(), "hashtags": ["sem_cerquilha"]}
        )


@pytest.mark.unit
def test_domain_models_json_roundtrip() -> None:
    """Garante round-trip JSON (`model_validate_json(obj.model_dump_json()) == obj`)."""
    fp = _sample_fingerprint()
    instances: list[Any] = [
        fp,
        _build_valid_canon(),
        _build_valid_blueprint(),
        AutonomyPolicy(),
        GateDecisionRecord(
            gate_id="G-01-R1",
            task_id="T-04",
            artifact_versions=["D-53B:v001"],
            decision=GateDecision.APROVADO,
            approvers=["#03 EP"],
            config_fingerprint=fp,
        ),
        ReviewRevisionList(
            review_id="REV-RT-01",
            task_id="T-06",
            items=[
                ReviewRevisionItem(
                    shot_or_asset_id="SH-01",
                    timecode_or_frame="00:00:01:00",
                    severity=ReviewSeverity.MEDIA,
                    note="Ajustar enquadramento da bancada.",
                )
            ],
        ),
        TechnicalControlLog(
            check_id="G-03-R3",
            validator_tool="pytest",
            target_artifact="master.mp4",
            pass_fail=True,
            metrics={"fps": 30},
        ),
        ExceptionTicket(
            ticket_id="EXC-RT-01",
            priority=ExceptionPriority.P1,
            origin_task="T-23",
            impacted_tasks=["T-26"],
            cost_schedule_impact="+US$ 0.80",
            cost_delta_usd=0.80,
            mitigation_plan="Comprimir plano secundário.",
        ),
        LegalAccessRecord(
            record_id="LIC-RT-01",
            entity_or_asset="D-00A Livro Original",
            rights_scope="Obra própria mundial",
        ),
        RiskRegister(
            program_id="prog_cozinha_01",
            entries=[
                RiskEntry(
                    risk_id="R-01",
                    risk_type=RiskType.THREAT,
                    title="Mudança de tarifa",
                    trigger="Reajuste de API",
                    pre_approved_response="Trocar modelo no adapter",
                    owner="#03 EP",
                )
            ],
        ),
        AssumptionLog(
            program_id="prog_cozinha_01",
            assumptions=[
                AssumptionEntry(
                    assumption_id="A-01",
                    category="finops",
                    statement="Crédito mensal GCP disponível.",
                    validation_method="Fatura Semana 1",
                    owner="#03 EP",
                )
            ],
        ),
        DistributionHandoverPack(
            episode_id="ep_01",
            master_video_uri="jobs/ep_01/master.mp4",
            master_sha256="b" * 64,
            title_hook="Segredo da omelete cremosa",
            cover_frames=CoverFrames(
                frame_9x16_uri="jobs/ep_01/c916.png",
                crop_4x5_uri="jobs/ep_01/c45.png",
            ),
            caption_copy="Continua no próximo episódio!",
            hashtags=["#culinaria", "#reels"],
            episode_chain_ref="D-09#episode_chain/ep_01",
            audio_license_ref="G-05#LIC-001",
            config_fingerprint=fp,
        ),
    ]

    for obj in instances:
        cls = type(obj)
        restored = cls.model_validate_json(obj.model_dump_json())
        assert restored == obj

