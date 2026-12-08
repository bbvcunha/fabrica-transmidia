"""Testes E2E determinísticos offline do `Core_DAG_Orchestrator` (7 cenários obrigatórios)."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from src.domain import (
    AutonomyPolicy,
    AutonomyStage,
    BeatComponent,
    ConfigFingerprint,
    DistributionHandoverPack,
    EndingStrategy,
    GateDecision,
    HITLChannel,
    JobStatus,
    MediaProviderMode,
    PacingMode,
    ShotRecoveryAction,
)
from src.finops import FinOpsEngine
from src.notifications import InMemoryNotifier
from src.orchestrator import (
    AudioMixOutput,
    CoreDAGOrchestrator,
    EpisodeInput,
    GraduationMetricsTracker,
    IdempotencyStatus,
    MasteringOutput,
    OrchestratorDB,
    OrchestratorDependencies,
    PipelineEnvelope,
    PublishResult,
    QAEvaluation,
    ScreenwriterOutput,
    ShadowCriticVerdict,
    ShotState,
    StoryboardOutput,
    UnknownIdempotencyError,
    WIPLimitExceededError,
    build_default_handover_pack,
    build_idempotency_key,
)
from src.providers import (
    ConversationalEditRequest,
    FlowDropzoneAdapter,
    KeyframeRequest,
    MediaArtifactResult,
    MediaProviderAdapter,
    ProviderTimeoutError,
    VideoShotRequest,
    compute_file_sha256,
)
from src.validators import (
    MANDATORY_VIDEO_PROMPT_SUFFIX,
    BoundingBox,
    CaptionBlockSpec,
    SocialAudioInput,
    VideoSafeZoneInput,
)
from tests.test_domain import _build_valid_blueprint, _build_valid_canon

# ---------------------------------------------------------------------------
# Fakes Determinísticos (Zero chamadas de rede / Zero LLM real)
# ---------------------------------------------------------------------------


def _test_fp(mode: MediaProviderMode = MediaProviderMode.GEMINI_API) -> ConfigFingerprint:
    return ConfigFingerprint(
        git_commit="1ed1f51",
        prompt_template_version="v2.0.0",
        llm_model_id="gemini-2.5-pro",
        media_provider_mode=mode,
        media_model_id="gemini-omni-1.2-flash",
        seed=101,
        ffmpeg_version="6.1.1",
    )


@dataclass
class FakeGeminiProvider(MediaProviderAdapter):
    """Provedor fake `gemini_api` com suporte a timeout simulado e `CONVERSATIONAL_EDIT`."""

    timeout_on_shots: set[str] = field(default_factory=set)
    reconcile_succeeds_for: set[str] = field(default_factory=set)
    generate_calls: list[str] = field(default_factory=list)
    edit_calls: list[str] = field(default_factory=list)
    reconcile_calls: list[str] = field(default_factory=list)
    video_cost_per_call_usd: float = 0.20

    @property
    def mode(self) -> MediaProviderMode:
        return MediaProviderMode.GEMINI_API

    @property
    def supports_conversational_edit(self) -> bool:
        return True

    def generate_keyframe(self, request: KeyframeRequest) -> MediaArtifactResult:
        uri = f"jobs/{request.episode_id}/kf_{request.shot_id}.png"
        return MediaArtifactResult(
            status=JobStatus.COMPLETED,
            asset_path=uri,
            asset_sha256=hashlib.sha256(uri.encode()).hexdigest(),
            remote_job_id=f"kf-{request.shot_id}",
            cost_usd=0.03,
            model_id="gemini-nano-banana-2.1",
        )

    def generate_video(self, request: VideoShotRequest) -> MediaArtifactResult:
        self.generate_calls.append(request.idempotency_key)
        if request.shot_id in self.timeout_on_shots:
            self.timeout_on_shots.remove(request.shot_id)
            raise ProviderTimeoutError(
                f"Timeout HTTP simulado em {request.shot_id}",
                remote_job_id=f"omni-job-{request.shot_id}",
            )
        uri = f"jobs/{request.episode_id}/vid_{request.shot_id}_v{len(self.generate_calls)}.mp4"
        return MediaArtifactResult(
            status=JobStatus.COMPLETED,
            asset_path=uri,
            asset_sha256=hashlib.sha256(uri.encode()).hexdigest(),
            remote_job_id=f"omni-job-{request.shot_id}",
            interaction_id=f"inter-{request.shot_id}",
            cost_usd=self.video_cost_per_call_usd,
            model_id="gemini-omni-1.2-flash",
        )

    def reconcile_job(
        self,
        *,
        episode_id: str,
        shot_id: str,
        idempotency_key: str,
        remote_job_id: str | None,
    ) -> MediaArtifactResult:
        self.reconcile_calls.append(idempotency_key)
        if shot_id in self.reconcile_succeeds_for:
            uri = f"jobs/{episode_id}/reconciled_{shot_id}.mp4"
            return MediaArtifactResult(
                status=JobStatus.COMPLETED,
                asset_path=uri,
                asset_sha256=hashlib.sha256(uri.encode()).hexdigest(),
                remote_job_id=remote_job_id or f"omni-job-{shot_id}",
                interaction_id=f"inter-{shot_id}",
                cost_usd=self.video_cost_per_call_usd,
                model_id="gemini-omni-1.2-flash",
            )
        return MediaArtifactResult(
            status=JobStatus.FAILED,
            asset_path=None,
            asset_sha256=None,
            remote_job_id=remote_job_id,
        )

    def conversational_edit(self, request: ConversationalEditRequest) -> MediaArtifactResult:
        self.edit_calls.append(request.idempotency_key)
        uri = f"jobs/{request.episode_id}/edited_{request.shot_id}.mp4"
        return MediaArtifactResult(
            status=JobStatus.COMPLETED,
            asset_path=uri,
            asset_sha256=hashlib.sha256(uri.encode()).hexdigest(),
            remote_job_id=f"edit-{request.shot_id}",
            interaction_id=f"{request.previous_interaction_id}-r1",
            cost_usd=0.08,
            model_id="gemini-omni-1.2-flash",
        )


@dataclass
class FakeScreenwriter:
    has_conflict: bool = True

    def generate(self, env: PipelineEnvelope, *, attempt: int) -> ScreenwriterOutput:
        del env, attempt
        canon = _build_valid_canon()
        bp = _build_valid_blueprint() if self.has_conflict else None
        return ScreenwriterOutput(
            canon_ledger=canon,
            retention_blueprint=bp,
            fountain_script="INT. COZINHA - GOLDEN HOUR\nMarina controla o fogo.",
            has_real_conflict=self.has_conflict,
            cost_usd=0.05,
        )


@dataclass
class FakeCritic:
    decision_by_gate: dict[str, GateDecision] = field(default_factory=dict)

    def evaluate_gate(self, env: PipelineEnvelope, *, gate_id: str) -> ShadowCriticVerdict:
        del env
        dec = self.decision_by_gate.get(gate_id, GateDecision.APROVADO)
        return ShadowCriticVerdict(
            decision=dec,
            rationale=f"Avaliação determinística para {gate_id}: {dec.value}.",
            cost_usd=0.02,
        )


@dataclass
class FakeVisualDirector:
    shot_count: int = 3
    shot_duration_sec: float = 3.5

    def plan_storyboard(self, env: PipelineEnvelope) -> StoryboardOutput:
        ep_id = env.episode_input.episode_id
        prompt = (
            "Stylized 3D culinary kitchen action at golden hour, expressive characters, "
            f"{MANDATORY_VIDEO_PROMPT_SUFFIX}."
        )
        shots: list[ShotState] = []
        for idx in range(1, self.shot_count + 1):
            sid = f"SH-{idx:02d}"
            is_payoff = idx == self.shot_count
            shots.append(
                ShotState(
                    shot_id=sid,
                    beat_id=f"B0{idx}",
                    component=BeatComponent.PAYOFF if is_payoff else BeatComponent.PROGRESSAO,
                    pacing_mode=PacingMode.BREATHING_ROOM if is_payoff else PacingMode.HIGH_ENERGY,
                    prompt=prompt,
                    reference_uris=["assets/d15/cozinha_wide.png"],
                    idempotency_key=build_idempotency_key(ep_id, sid, "M4", 1),
                    duration_sec=self.shot_duration_sec,
                    is_hero_shot=(idx == 1),
                )
            )
        return StoryboardOutput(shots=shots, cost_usd=0.04)


@dataclass
class ScriptedQAGuardian:
    """Permite roteirizar sequência exata de avaliações QA por `shot_id`."""

    script_by_shot: dict[str, list[QAEvaluation]] = field(default_factory=dict)
    call_counts: dict[str, int] = field(default_factory=dict)

    def evaluate_shot(self, shot: ShotState, env: PipelineEnvelope) -> QAEvaluation:
        del env
        idx = self.call_counts.get(shot.shot_id, 0)
        self.call_counts[shot.shot_id] = idx + 1
        seq = self.script_by_shot.get(shot.shot_id)
        if not seq:
            return QAEvaluation(score=0.94, cost_usd=0.01)
        if idx < len(seq):
            return seq[idx]
        return seq[-1]


@dataclass
class FakeAudioEngine:
    def produce_and_mix(self, env: PipelineEnvelope) -> AudioMixOutput:
        ep_id = env.episode_input.episode_id
        return AudioMixOutput(
            voice_track_uri=f"jobs/{ep_id}/voice_ptbr.wav",
            mixed_audio_uri=f"jobs/{ep_id}/mix_master.wav",
            audio_metrics=SocialAudioInput(
                target_artifact=f"jobs/{ep_id}/mix_master.wav",
                integrated_lufs=-14.0,
                true_peak_dbtp=-1.2,
                mono_vocal_correlation=0.95,
                tail_silence_ms=60.0,
                ending_strategy=env.episode_input.ending_strategy,
            ),
            cost_usd=0.08,
        )


@dataclass
class FakeMasteringEngine:
    def master_episode(self, env: PipelineEnvelope) -> MasteringOutput:
        ep_id = env.episode_input.episode_id
        uri = f"jobs/{ep_id}/master_1080x1920.mp4"
        sha = hashlib.sha256(uri.encode()).hexdigest()
        safe = VideoSafeZoneInput(
            target_artifact=uri,
            width=1080,
            height=1920,
            codec="h264",
            pix_fmt="yuv420p",
            fps=30.0,
            faststart=True,
            subject_boxes=[BoundingBox(x=180, y=350, width=600, height=700)],
            face_boxes=[BoundingBox(x=360, y=420, width=260, height=300)],
            caption_blocks=[
                CaptionBlockSpec(
                    block_id="CAP-01",
                    text="Fogo baixo sempre",
                    box=BoundingBox(x=140, y=1180, width=700, height=120),
                    fg_hex="#FFFFFF",
                    bg_hex="#101010",
                )
            ],
        )
        handover = build_default_handover_pack(
            episode_id=ep_id,
            master_video_uri=uri,
            master_sha256=sha,
            audio_license_ref=env.episode_input.audio_commercial_license_ref,
            config_fingerprint=env.config_fingerprint,
        )
        return MasteringOutput(
            master_video_uri=uri,
            master_video_sha256=sha,
            safe_zone_metrics=safe,
            handover_pack=handover,
        )


@dataclass
class FakePublisher:
    timeout_once: bool = False
    reconcile_returns_published: bool = True
    hold_rate_3s: float = 0.72
    publish_calls: list[str] = field(default_factory=list)
    reconcile_calls: list[str] = field(default_factory=list)

    def publish_resumable(
        self,
        *,
        episode_id: str,
        idempotency_key: str,
        handover: DistributionHandoverPack,
    ) -> PublishResult:
        assert handover.ai_disclosure.is_ai_generated is True
        self.publish_calls.append(idempotency_key)
        if self.timeout_once:
            self.timeout_once = False
            raise ProviderTimeoutError(
                "Timeout simulado em Instagram media_publish",
                remote_job_id=f"ig-container-{episode_id}",
            )
        return PublishResult(
            published_media_id=f"ig_media_{episode_id}",
            remote_job_id=f"ig-container-{episode_id}",
            post_publish_3s_hold_rate=self.hold_rate_3s,
        )

    def reconcile_publish(
        self,
        *,
        episode_id: str,
        idempotency_key: str,
        remote_job_id: str | None,
    ) -> PublishResult | None:
        self.reconcile_calls.append(idempotency_key)
        if self.reconcile_returns_published:
            return PublishResult(
                published_media_id=f"ig_media_reconciled_{episode_id}",
                remote_job_id=remote_job_id or f"ig-container-{episode_id}",
                post_publish_3s_hold_rate=self.hold_rate_3s,
            )
        return None


def _build_orchestrator(
    tmp_path: Path,
    *,
    db_name: str = "orch.db",
    media_provider: MediaProviderAdapter | None = None,
    screenwriter: FakeScreenwriter | None = None,
    critic: FakeCritic | None = None,
    visual_director: FakeVisualDirector | None = None,
    qa_guardian: ScriptedQAGuardian | None = None,
    publisher: FakePublisher | None = None,
    tracker: GraduationMetricsTracker | None = None,
) -> tuple[CoreDAGOrchestrator, OrchestratorDependencies, InMemoryNotifier]:
    db = OrchestratorDB(tmp_path / db_name)
    finops = FinOpsEngine(db, fx_usd_brl=5.80)
    notifier = InMemoryNotifier()
    deps = OrchestratorDependencies(
        db=db,
        finops=finops,
        media_provider=media_provider or FakeGeminiProvider(),
        screenwriter=screenwriter or FakeScreenwriter(),
        critic=critic or FakeCritic(),
        visual_director=visual_director or FakeVisualDirector(),
        qa_guardian=qa_guardian or ScriptedQAGuardian(),
        audio_engine=FakeAudioEngine(),
        mastering_engine=FakeMasteringEngine(),
        publisher=publisher or FakePublisher(),
        notifier=notifier,
        graduation_tracker=tracker or GraduationMetricsTracker(),
    )
    return CoreDAGOrchestrator(deps), deps, notifier


# ---------------------------------------------------------------------------
# Cenário 1: Pausa e retomada HITL real no Estágio 1 persistida em SQLite WAL
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_scenario_1_hitl_stage1_pause_and_resume_persisted_in_sqlite_wal(
    tmp_path: Path,
) -> None:
    """M2 -> pausa HITL -> M3 -> pausa HITL -> M4..M7 -> pausa HITL T-31 -> M8 (reabrindo DB)."""
    orch, deps, notifier = _build_orchestrator(tmp_path, db_name="hitl_wal.db")
    assert deps.db.journal_mode() == "wal"
    assert orch.critical_path() == ["M1", "M2", "M3", "M4", "M5", "M7", "M8"]

    ep_in = EpisodeInput(
        program_id="prog_cozinha_01",
        episode_id="ep_hitl_01",
        source_text_path="inputs/cap01.md",
        media_provider=MediaProviderMode.GEMINI_API,
        ending_strategy=EndingStrategy.SERIAL_CLIFFHANGER,
    )

    # 1) Pausa em M2 (T-04/G-01-R1)
    env_m2 = orch.start_episode(episode_input=ep_in, config_fingerprint=_test_fp())
    int_m2 = orch.pending_interrupts("ep_hitl_01")
    assert len(int_m2) == 1
    assert int_m2[0]["gate_id"] == "T-04/G-01-R1"
    assert env_m2.job_status is JobStatus.WAITING_HITL

    # Valida payloads Telegram + WhatsApp enviados
    hitl_events = [e for e in notifier.events if e.kind == "HITL_REQUEST"]
    assert len(hitl_events) == 1
    tg_payload = hitl_events[0].payloads[HITLChannel.TELEGRAM]
    wa_payload = hitl_events[0].payloads[HITLChannel.WHATSAPP]
    assert "http://127.0.0.1:8000/episodes/ep_hitl_01/gates/T-04/G-01-R1" in tg_payload["text"]
    assert len(tg_payload["reply_markup"]["inline_keyboard"][0]) == 3
    assert wa_payload["interactive"]["type"] == "button"

    # Fecha conexão e reabre novo CoreDAGOrchestrator sobre o mesmo arquivo SQLite WAL!
    deps.db.close()
    orch2, deps2, _ = _build_orchestrator(tmp_path, db_name="hitl_wal.db")

    # 2) Retoma M2 -> avança até M3 e pausa em T-06/G-01-R2
    orch2.resume_episode("ep_hitl_01", {"decision": "APROVADO"})
    int_m3 = orch2.pending_interrupts("ep_hitl_01")
    assert len(int_m3) == 1
    assert int_m3[0]["gate_id"] == "T-06/G-01-R2"

    # 3) Retoma M3 -> roda M4, M5, M6 e pausa em M7 (T-31/Master_Release)
    orch2.resume_episode("ep_hitl_01", {"decision": "APROVADO"})
    int_m7 = orch2.pending_interrupts("ep_hitl_01")
    assert len(int_m7) == 1
    assert int_m7[0]["gate_id"] == "T-31/Master_Release"

    # 4) Retoma M7 -> executa M8 e encerra COMPLETED
    final_env = orch2.resume_episode("ep_hitl_01", {"decision": "APROVADO"})
    assert orch2.pending_interrupts("ep_hitl_01") == []
    assert final_env.job_status is JobStatus.COMPLETED
    assert final_env.completed_stages == ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8"]
    assert final_env.handover_pack is not None
    assert final_env.handover_pack.ai_disclosure.is_ai_generated is True
    assert final_env.published_media_id == "ig_media_ep_hitl_01"
    assert final_env.archive_bundle_sha256 is not None
    assert deps2.db.count_active_wip() == 0
    deps2.db.close()


# ---------------------------------------------------------------------------
# Cenário 2: Fluxo completo `flow_dropzone` (outbox_flow -> inbox_flow SHA-256)
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_scenario_2_flow_dropzone_outbox_manifest_and_inbox_sha256_resume(
    tmp_path: Path,
) -> None:
    """Gera `outbox_flow/shot_manifest.json`, pausa, ingere `inbox_flow/` com SHA-256 até M8."""
    jobs_dir = tmp_path / "jobs"
    dropzone = FlowDropzoneAdapter(jobs_base_dir=jobs_dir)
    orch, deps, _ = _build_orchestrator(
        tmp_path,
        db_name="dropzone.db",
        media_provider=dropzone,
        visual_director=FakeVisualDirector(shot_count=2, shot_duration_sec=3.5),
    )

    # Cria arquivo real de referência para validar cópia em outbox_flow/shots/<shot>/references/
    ref_img = tmp_path / "cozinha_wide.png"
    ref_img.write_bytes(b"PNG_CANON_SET_PLATE")

    ep_in = EpisodeInput(
        program_id="prog_drop_01",
        episode_id="ep_drop_01",
        source_text_path="inputs/cap02.md",
        media_provider=MediaProviderMode.FLOW_DROPZONE,
    )
    # Usa STAGE_3_FULL_AUTO para isolar apenas as pausas físicas do flow_dropzone
    policy = AutonomyPolicy(current_stage=AutonomyStage.STAGE_3_FULL_AUTO)

    # 1) Inicia -> M1, M2 auto -> M3 pausa aguardando keyframes em inbox_flow/
    orch.start_episode(
        episode_input=ep_in,
        config_fingerprint=_test_fp(MediaProviderMode.FLOW_DROPZONE),
        autonomy_policy=policy,
    )
    int_kf = orch.pending_interrupts("ep_drop_01")
    assert len(int_kf) == 1
    assert int_kf[0]["gate_id"] == "M3/FLOW_DROPZONE_KEYFRAMES"

    manifest_path = dropzone.manifest_path("ep_drop_01")
    assert manifest_path.is_file()
    inbox_dir = dropzone.episode_inbox_dir("ep_drop_01")

    # Deposita keyframes com arquivo .sha256 sidecar válido
    for sid in ("SH-01", "SH-02"):
        kf_file = inbox_dir / f"{sid}_keyframe.png"
        kf_file.write_bytes(f"KEYFRAME_DATA_{sid}".encode())
        sha = compute_file_sha256(kf_file)
        (inbox_dir / f"{sid}_keyframe.png.sha256").write_text(sha, encoding="utf-8")

    # 2) Retoma M3 -> valida keyframes, passa G-01-R2 -> chega em M4 e pausa aguardando MP4
    orch.resume_episode("ep_drop_01", {"status": "keyframes_deposited"})
    int_vid = orch.pending_interrupts("ep_drop_01")
    assert len(int_vid) == 1
    assert int_vid[0]["gate_id"] == "M4/FLOW_DROPZONE_VIDEOS"

    manifest_json: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    video_entries = [s for s in manifest_json["shots"] if s.get("kind") == "video"]
    assert len(video_entries) == 2

    # Deposita clipes MP4 + sidecars SHA-256 em inbox_flow/
    expected_hashes: dict[str, str] = {}
    for sid in ("SH-01", "SH-02"):
        mp4_file = inbox_dir / f"{sid}.mp4"
        mp4_file.write_bytes(f"MP4_VIDEO_STREAM_{sid}".encode())
        sha = compute_file_sha256(mp4_file)
        expected_hashes[sid] = sha
        (inbox_dir / f"{sid}.mp4.sha256").write_text(f"{sha}  {sid}.mp4\n", encoding="utf-8")

    # Cold Restart: fecha a instância e cria NOVO CoreDAGOrchestrator + adapter no mesmo WAL
    deps.db.close()
    del orch
    dropzone2 = FlowDropzoneAdapter(jobs_base_dir=jobs_dir)
    orch2, deps2, _ = _build_orchestrator(
        tmp_path,
        db_name="dropzone.db",
        media_provider=dropzone2,
        visual_director=FakeVisualDirector(shot_count=2, shot_duration_sec=3.5),
    )
    assert orch2.pending_interrupts("ep_drop_01")[0]["gate_id"] == "M4/FLOW_DROPZONE_VIDEOS"

    # 3) Retoma M4 (Command(resume=...)) -> valida hashes SHA-256 e conclui M5, M6, M7 e M8!
    done = orch2.resume_episode("ep_drop_01", {"status": "videos_deposited"})
    assert done.job_status is JobStatus.COMPLETED
    assert done.completed_stages == ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8"]
    for shot in done.shots:
        assert shot.asset_sha256 == expected_hashes[shot.shot_id]
    assert orch2.pending_interrupts("ep_drop_01") == []
    assert deps2.db.count_active_wip() == 0
    deps2.db.close()


# ---------------------------------------------------------------------------
# Cenário 3 & 4 no Grafo: Pre-Flight Cost Gate + Hard Stop FinOps G-04 (90%)
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_scenario_3_and_4_graph_preflight_compression_and_finops_90_hard_stop(
    tmp_path: Path,
) -> None:
    """Valida compressão automática em M3 no grafo e bloqueio duro G-04 ao atingir 90%."""
    # Parte A: 12 planos de 3.8s em gemini_api (~US$ 10.03 > US$ 8.50 baseline) -> comprime em M3
    provider = FakeGeminiProvider(video_cost_per_call_usd=0.10)
    orch, deps, _ = _build_orchestrator(
        tmp_path,
        db_name="preflight_graph.db",
        media_provider=provider,
        visual_director=FakeVisualDirector(shot_count=12, shot_duration_sec=3.8),
    )
    ep_comp = EpisodeInput(
        program_id="prog_pf",
        episode_id="ep_pf_01",
        source_text_path="inputs/cap03.md",
        media_provider=MediaProviderMode.GEMINI_API,
    )
    done = orch.start_episode(
        episode_input=ep_comp,
        config_fingerprint=_test_fp(),
        autonomy_policy=AutonomyPolicy(current_stage=AutonomyStage.STAGE_3_FULL_AUTO),
    )
    assert done.job_status is JobStatus.COMPLETED
    # Planos secundários foram comprimidos para 2.5s pelo Pre-Flight Cost Gate
    secondary_durations = [s.duration_sec for s in done.shots if not s.is_hero_shot]
    assert any(d == 2.5 for d in secondary_durations)
    deps.db.close()

    # Parte B: custo alto em M4 ultrapassa 90% de US$ 14.00 (US$ 12.60) -> BLOCKED_FINOPS + G-04
    expensive_provider = FakeGeminiProvider(video_cost_per_call_usd=6.50)
    orch_b, deps_b, notifier_b = _build_orchestrator(
        tmp_path,
        db_name="hardstop_graph.db",
        media_provider=expensive_provider,
        visual_director=FakeVisualDirector(shot_count=3, shot_duration_sec=3.0),
    )
    blocked = orch_b.start_episode(
        episode_input=EpisodeInput(
            program_id="prog_pf",
            episode_id="ep_hardstop_01",
            source_text_path="inputs/cap03.md",
            media_provider=MediaProviderMode.GEMINI_API,
        ),
        config_fingerprint=_test_fp(),
        autonomy_policy=AutonomyPolicy(current_stage=AutonomyStage.STAGE_2_SEMI_AUTO),
    )
    assert blocked.job_status is JobStatus.BLOCKED_FINOPS
    assert blocked.current_stage == "M4"
    assert "M4" not in blocked.completed_stages
    assert "M5" not in blocked.completed_stages
    assert len(blocked.g04_tickets) == 1
    # Circuit Breaker fez rollback automático para Estágio 1
    assert blocked.autonomy_policy.current_stage is AutonomyStage.STAGE_1_CALIBRATION_HITL
    assert any(e.kind == "ALERT" and "G-04" in e.message for e in notifier_b.events)
    episode_row_b = deps_b.db.get_episode("ep_hardstop_01")
    assert episode_row_b is not None
    assert episode_row_b["status"] == JobStatus.BLOCKED_FINOPS.value
    assert episode_row_b["current_stage"] == "M4"
    deps_b.db.close()

    # Parte C: M4 barato, mas gasto APPRAISAL_QA em M5 cruza 90% (US$ 12.60) dentro do grafo
    qa_burn = ScriptedQAGuardian(
        script_by_shot={"SH-01": [QAEvaluation(score=0.94, cost_usd=13.00)]}
    )
    orch_c, deps_c, notifier_c = _build_orchestrator(
        tmp_path,
        db_name="hardstop_m5_graph.db",
        media_provider=FakeGeminiProvider(video_cost_per_call_usd=0.10),
        visual_director=FakeVisualDirector(shot_count=3, shot_duration_sec=3.0),
        qa_guardian=qa_burn,
    )
    blocked_m5 = orch_c.start_episode(
        episode_input=EpisodeInput(
            program_id="prog_pf",
            episode_id="ep_hardstop_m5_01",
            source_text_path="inputs/cap03.md",
            media_provider=MediaProviderMode.GEMINI_API,
        ),
        config_fingerprint=_test_fp(),
        autonomy_policy=AutonomyPolicy(current_stage=AutonomyStage.STAGE_2_SEMI_AUTO),
    )
    assert blocked_m5.job_status is JobStatus.BLOCKED_FINOPS
    assert blocked_m5.current_stage == "M5"
    assert "M4" in blocked_m5.completed_stages
    assert "M5" not in blocked_m5.completed_stages
    assert "M6" not in blocked_m5.completed_stages
    # Interrompeu no 1º plano: os demais nunca foram auditados (sem gasto adicional)
    assert qa_burn.call_counts == {"SH-01": 1}
    assert len(blocked_m5.g04_tickets) == 1
    assert blocked_m5.autonomy_policy.current_stage is AutonomyStage.STAGE_1_CALIBRATION_HITL
    assert any(e.kind == "ALERT" and "G-04" in e.message for e in notifier_c.events)
    assert orch_c.pending_interrupts("ep_hardstop_m5_01") == []
    episode_row_c = deps_c.db.get_episode("ep_hardstop_m5_01")
    assert episode_row_c is not None
    assert episode_row_c["status"] == JobStatus.BLOCKED_FINOPS.value
    assert episode_row_c["current_stage"] == "M5"
    deps_c.db.close()


# ---------------------------------------------------------------------------
# Cenário 5: Idempotência em Timeout (`UNKNOWN`) em M4 e em M8 (`media_publish`)
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_scenario_5_timeout_marks_unknown_blocks_blind_retry_and_reconciles_m4_and_m8(
    tmp_path: Path,
) -> None:
    """Timeout em M4 e M8 grava `UNKNOWN`, bloqueia retry cego e exige `reconcile_job`."""
    provider = FakeGeminiProvider(
        timeout_on_shots={"SH-02"},
        reconcile_succeeds_for={"SH-02"},
    )
    publisher = FakePublisher(timeout_once=True, reconcile_returns_published=True)
    orch, deps, _ = _build_orchestrator(
        tmp_path,
        db_name="unknown_idem.db",
        media_provider=provider,
        publisher=publisher,
        visual_director=FakeVisualDirector(shot_count=2, shot_duration_sec=3.0),
    )

    ep_in = EpisodeInput(
        program_id="prog_idem",
        episode_id="ep_idem_01",
        source_text_path="inputs/cap04.md",
        media_provider=MediaProviderMode.GEMINI_API,
    )

    # 1) Roda até M4 -> SH-02 sofre timeout -> estado UNKNOWN no SQLite e grafo interrompido
    orch.start_episode(
        episode_input=ep_in,
        config_fingerprint=_test_fp(),
        autonomy_policy=AutonomyPolicy(current_stage=AutonomyStage.STAGE_3_FULL_AUTO),
    )
    int_m4 = orch.pending_interrupts("ep_idem_01")
    assert len(int_m4) == 1
    assert int_m4[0]["gate_id"] == "M4/RECONCILE_UNKNOWN_TIMEOUT"

    m4_key = "ep_idem_01:SH-02:M4:v1"
    rec_m4 = deps.db.get_idempotency_record(m4_key)
    assert rec_m4 is not None and rec_m4.status is IdempotencyStatus.UNKNOWN

    # Prova física: tentativa direta de novo envio sem reconciliar levanta UnknownIdempotencyError!
    with pytest.raises(UnknownIdempotencyError, match="Proibido retry cego"):
        deps.db.begin_idempotent_call(
            idempotency_key=m4_key,
            episode_id="ep_idem_01",
            shot_id="SH-02",
            stage="M4",
        )

    # 2) Retoma M4 -> reconcilia SH-02 no provedor remoto SEM chamar generate_video de novo!
    # Avança M5, M6, M7 e sofre timeout em M8 (media_publish) -> pausa em UNKNOWN!
    gen_calls_before = len(provider.generate_calls)
    orch.resume_episode("ep_idem_01", {"action": "reconcile"})
    assert provider.reconcile_calls == [m4_key]
    assert len(provider.generate_calls) == gen_calls_before  # Zero cobrança dupla!

    int_m8 = orch.pending_interrupts("ep_idem_01")
    assert len(int_m8) == 1
    assert int_m8[0]["gate_id"] == "M8/RECONCILE_PUBLISH_UNKNOWN"

    m8_key = "ep_idem_01:MASTER:M8_PUBLISH:v1"
    rec_m8 = deps.db.get_idempotency_record(m8_key)
    assert rec_m8 is not None and rec_m8.status is IdempotencyStatus.UNKNOWN
    with pytest.raises(UnknownIdempotencyError):
        deps.db.begin_idempotent_call(
            idempotency_key=m8_key,
            episode_id="ep_idem_01",
            shot_id="MASTER",
            stage="M8_PUBLISH",
        )

    # 3) Retoma M8 -> reconcilia container Instagram sem republicar (zero postagem duplicada)
    pub_calls_before = len(publisher.publish_calls)
    final_env = orch.resume_episode("ep_idem_01", {"action": "reconcile_publish"})
    assert publisher.reconcile_calls == [m8_key]
    assert len(publisher.publish_calls) == pub_calls_before
    assert final_env.job_status is JobStatus.COMPLETED
    assert final_env.published_media_id == "ig_media_reconciled_ep_idem_01"
    deps.db.close()


# ---------------------------------------------------------------------------
# Cenário 6: Escada QA M5 (`TRIM_TAIL -> EDIT -> REGEN -> 2.5D`), >2 2.5D e Anti-Loop 3x
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_scenario_6_qa_recovery_ladder_max_25d_pause_and_3x_antiloop_breaker(
    tmp_path: Path,
) -> None:
    """Valida todos os degraus da escada QA, pausa > 2 FALLBACK_25D e trava anti-loop 3x."""
    # Parte A: 4 planos exercitando toda a escada e caindo em 3x FALLBACK_25D (> 2 -> G-04 + pausa)
    # SH-01: tail_only_defect -> TRIM_TAIL -> passa!
    # SH-02..SH-04: falha -> EDIT -> falha -> REGEN #1 -> falha -> REGEN #2 -> FALLBACK_25D
    always_fail = [
        QAEvaluation(score=0.55, critical_zero=True, error_code="HAND_MUTATION")
        for _ in range(5)
    ]
    qa = ScriptedQAGuardian(
        script_by_shot={
            "SH-01": [
                QAEvaluation(score=0.70, tail_only_defect=True, error_code="TAIL_MORPH"),
                QAEvaluation(score=0.92),
            ],
            "SH-02": always_fail,
            "SH-03": always_fail,
            "SH-04": always_fail,
        }
    )
    provider = FakeGeminiProvider(video_cost_per_call_usd=0.05)
    orch, deps, _ = _build_orchestrator(
        tmp_path,
        db_name="qa_ladder.db",
        media_provider=provider,
        visual_director=FakeVisualDirector(shot_count=4, shot_duration_sec=3.6),
        qa_guardian=qa,
    )

    orch.start_episode(
        episode_input=EpisodeInput(
            program_id="prog_qa",
            episode_id="ep_qa_01",
            source_text_path="inputs/cap05.md",
            media_provider=MediaProviderMode.GEMINI_API,
        ),
        config_fingerprint=_test_fp(),
        autonomy_policy=AutonomyPolicy(current_stage=AutonomyStage.STAGE_3_FULL_AUTO),
    )

    # Deve pausar em M5 porque 3 planos (> 2) caíram em FALLBACK_25D!
    int_m5 = orch.pending_interrupts("ep_qa_01")
    assert len(int_m5) == 1
    assert int_m5[0]["gate_id"] == "T-25/G-04_MAX_FALLBACK_25D"

    done = orch.resume_episode("ep_qa_01", {"decision": "APROVADO"})
    assert done.job_status is JobStatus.COMPLETED
    by_id = {s.shot_id: s for s in done.shots}

    assert by_id["SH-01"].trim_tail_applied is True
    assert by_id["SH-01"].recovery_action is ShotRecoveryAction.TRIM_TAIL
    assert by_id["SH-01"].duration_sec == pytest.approx(2.6)

    for sid in ("SH-02", "SH-03", "SH-04"):
        assert by_id[sid].conversational_edit_used is True
        assert by_id[sid].regenerate_attempts == 2
        assert by_id[sid].fallback_25d_used is True
        assert by_id[sid].recovery_action is ShotRecoveryAction.FALLBACK_25D

    assert done.fallback_25d_count == 3
    assert len(provider.edit_calls) == 3
    assert any("G04-25D" in t.ticket_id for t in done.g04_tickets)
    deps.db.close()

    # Parte B: Trava Anti-Loop 3x no mesmo portão -> abre G-04 e interrompe para #03
    rejecting_critic = FakeCritic(decision_by_gate={"T-04/G-01-R1": GateDecision.REJEITADO})
    orch_loop, deps_loop, _ = _build_orchestrator(
        tmp_path,
        db_name="antiloop.db",
        critic=rejecting_critic,
    )
    orch_loop.start_episode(
        episode_input=EpisodeInput(
            program_id="prog_loop",
            episode_id="ep_loop_01",
            source_text_path="inputs/cap05.md",
            media_provider=MediaProviderMode.GEMINI_API,
        ),
        config_fingerprint=_test_fp(),
        autonomy_policy=AutonomyPolicy(current_stage=AutonomyStage.STAGE_2_SEMI_AUTO),
    )
    int_loop = orch_loop.pending_interrupts("ep_loop_01")
    assert len(int_loop) == 1
    assert int_loop[0]["gate_id"] == "T-04/G-01-R1/G-04-CIRCUIT-BREAKER"
    g04_db = deps_loop.db.list_governance_records("ep_loop_01", artifact_class="G-04")
    assert len(g04_db) == 1
    deps_loop.db.close()


# ---------------------------------------------------------------------------
# Cenário 7: Early Termination (M2), Limite WIP <= 2, Graduação 1->2 e Rollback
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_scenario_7_kill_switch_wip_limit_graduation_and_circuit_breaker_rollback(
    tmp_path: Path,
) -> None:
    """Kill Switch 2x em M2, trava física WIP <= 2, graduação STAGE_1->2 e rollback <45%."""
    # 1) Early Termination (Kill Switch em M2 após 2 falhas sem conflito real)
    orch_kill, deps_kill, _ = _build_orchestrator(
        tmp_path,
        db_name="kill.db",
        screenwriter=FakeScreenwriter(has_conflict=False),
    )
    killed = orch_kill.start_episode(
        episode_input=EpisodeInput(
            program_id="prog_kill",
            episode_id="ep_kill_01",
            source_text_path="inputs/sem_conflito.md",
            media_provider=MediaProviderMode.GEMINI_API,
        ),
        config_fingerprint=_test_fp(),
    )
    assert killed.job_status is JobStatus.KILLED
    assert killed.m2_no_conflict_failures == 2
    assert "M3" not in killed.completed_stages
    deps_kill.db.close()

    # 2) Limite físico WIP <= 2 (dois episódios pausados em HITL bloqueiam o 3º)
    orch_wip, deps_wip, _ = _build_orchestrator(tmp_path, db_name="wip.db")
    for idx in (1, 2):
        orch_wip.start_episode(
            episode_input=EpisodeInput(
                program_id="prog_wip",
                episode_id=f"ep_wip_{idx}",
                source_text_path="inputs/cap.md",
                media_provider=MediaProviderMode.GEMINI_API,
            ),
            config_fingerprint=_test_fp(),
        )
    assert deps_wip.db.count_active_wip() == 2

    with pytest.raises(WIPLimitExceededError, match="WIP=2"):
        orch_wip.start_episode(
            episode_input=EpisodeInput(
                program_id="prog_wip",
                episode_id="ep_wip_3",
                source_text_path="inputs/cap.md",
                media_provider=MediaProviderMode.GEMINI_API,
            ),
            config_fingerprint=_test_fp(),
        )
    deps_wip.db.close()

    # 3) Graduação STAGE_1 -> STAGE_2 (5 aprovações first-pass + >=90% concordância + >=60% hold)
    #    seguida de Rollback automático para STAGE_1 após 2 Reels consecutivos com hold < 45%
    publisher = FakePublisher(hold_rate_3s=0.72)
    tracker = GraduationMetricsTracker()
    orch_grad, deps_grad, notifier_grad = _build_orchestrator(
        tmp_path,
        db_name="graduation.db",
        publisher=publisher,
        tracker=tracker,
    )

    policy = AutonomyPolicy(current_stage=AutonomyStage.STAGE_1_CALIBRATION_HITL)
    for idx in range(1, 6):
        ep_id = f"ep_grad_{idx}"
        orch_grad.start_episode(
            episode_input=EpisodeInput(
                program_id="prog_grad",
                episode_id=ep_id,
                source_text_path="inputs/cap.md",
                media_provider=MediaProviderMode.GEMINI_API,
            ),
            config_fingerprint=_test_fp(),
            autonomy_policy=policy,
        )
        # No Estágio 1 há 3 pausas HITL: M2, M3 e M7
        orch_grad.resume_episode(ep_id, {"decision": "APROVADO"})
        orch_grad.resume_episode(ep_id, {"decision": "APROVADO"})
        done_ep = orch_grad.resume_episode(ep_id, {"decision": "APROVADO"})
        policy = done_ep.autonomy_policy

    assert policy.current_stage is AutonomyStage.STAGE_2_SEMI_AUTO

    # Agora em STAGE_2 (M2 e M3 rodam sem pausa humana; só pausa em M7/T-31),
    # simulamos 2 Reels consecutivos com 3s_hold_rate < 45% -> Circuit Breaker faz rollback!
    publisher.hold_rate_3s = 0.38
    for idx in (6, 7):
        ep_id = f"ep_grad_{idx}"
        orch_grad.start_episode(
            episode_input=EpisodeInput(
                program_id="prog_grad",
                episode_id=ep_id,
                source_text_path="inputs/cap.md",
                media_provider=MediaProviderMode.GEMINI_API,
            ),
            config_fingerprint=_test_fp(),
            autonomy_policy=policy,
        )
        # Confirma comportamento STAGE_2: pulou M2/M3 direto para pausa única em T-31!
        ints = orch_grad.pending_interrupts(ep_id)
        assert len(ints) == 1
        assert ints[0]["gate_id"] == "T-31/Master_Release"
        done_ep = orch_grad.resume_episode(ep_id, {"decision": "APROVADO"})
        policy = done_ep.autonomy_policy

    assert policy.current_stage is AutonomyStage.STAGE_1_CALIBRATION_HITL
    assert any(
        e.kind == "ALERT" and "CIRCUIT_BREAKER_ROLLBACK" in e.message
        for e in notifier_grad.events
    )
    deps_grad.db.close()


# ---------------------------------------------------------------------------
# Auditoria: reserva de slot WIP <= 2 atômica via `BEGIN IMMEDIATE` sob concorrência
# ---------------------------------------------------------------------------


def _widen_wip_race_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """Injeta latência APÓS o `COUNT(*)` para escancarar a janela de race condition."""
    original = OrchestratorDB.count_active_wip

    def _slow_count(self: OrchestratorDB, *, exclude_episode_id: str | None = None) -> int:
        value = original(self, exclude_episode_id=exclude_episode_id)
        time.sleep(0.05)
        return value

    monkeypatch.setattr(OrchestratorDB, "count_active_wip", _slow_count)


def _race_register(
    dbs: list[OrchestratorDB],
) -> tuple[list[str], list[str], list[BaseException]]:
    barrier = threading.Barrier(len(dbs))
    lock = threading.Lock()
    granted: list[str] = []
    denied: list[str] = []
    unexpected: list[BaseException] = []

    def _worker(idx: int, db: OrchestratorDB) -> None:
        ep_id = f"ep_race_{idx}"
        barrier.wait()
        try:
            db.register_or_activate_episode(
                episode_id=ep_id,
                program_id="prog_race",
                execution_profile="PROFILE_REEL_VIRAL",
                media_provider=MediaProviderMode.FLOW_DROPZONE,
                status=JobStatus.RUNNING,
            )
        except WIPLimitExceededError:
            with lock:
                denied.append(ep_id)
        except BaseException as exc:  # noqa: BLE001 - coleta para asserção explícita
            with lock:
                unexpected.append(exc)
        else:
            with lock:
                granted.append(ep_id)

    threads = [threading.Thread(target=_worker, args=(i, db)) for i, db in enumerate(dbs)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=30)
    return granted, denied, unexpected


def test_wip_slot_reservation_uses_begin_immediate_and_rolls_back_on_denial(
    tmp_path: Path,
) -> None:
    """`register_or_activate_episode` emite `BEGIN IMMEDIATE` e faz ROLLBACK ao negar slot."""
    db = OrchestratorDB(tmp_path / "wip_trace.db")
    statements: list[str] = []
    db.connection.set_trace_callback(statements.append)
    for idx in (1, 2):
        db.register_or_activate_episode(
            episode_id=f"ep_tr_{idx}",
            program_id="prog_tr",
            execution_profile="PROFILE_REEL_VIRAL",
            media_provider=MediaProviderMode.FLOW_DROPZONE,
        )
    assert sum(1 for s in statements if s.strip().upper() == "BEGIN IMMEDIATE") == 2

    with pytest.raises(WIPLimitExceededError):
        db.register_or_activate_episode(
            episode_id="ep_tr_3",
            program_id="prog_tr",
            execution_profile="PROFILE_REEL_VIRAL",
            media_provider=MediaProviderMode.FLOW_DROPZONE,
        )
    assert any(s.strip().upper() == "ROLLBACK" for s in statements)
    assert db.connection.in_transaction is False
    assert db.get_episode("ep_tr_3") is None
    assert db.count_active_wip() == 2
    db.close()


@pytest.mark.integration
def test_wip_limit_atomic_under_concurrency_across_independent_connections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """8 conexões independentes (workers FastAPI) disputam slot no mesmo WAL: só 2 entram."""
    _widen_wip_race_window(monkeypatch)
    db_path = tmp_path / "wip_race_multi.db"
    dbs = [OrchestratorDB(db_path) for _ in range(8)]
    try:
        granted, denied, unexpected = _race_register(dbs)
        assert unexpected == []
        assert len(granted) == 2
        assert len(denied) == 6
        assert dbs[0].count_active_wip() == 2
    finally:
        for db in dbs:
            db.close()


@pytest.mark.integration
def test_wip_limit_atomic_under_concurrency_on_shared_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """8 threads compartilhando a mesma instância `OrchestratorDB`: só 2 entram."""
    _widen_wip_race_window(monkeypatch)
    shared = OrchestratorDB(tmp_path / "wip_race_shared.db")
    try:
        granted, denied, unexpected = _race_register([shared] * 8)
        assert unexpected == []
        assert len(granted) == 2
        assert len(denied) == 6
        assert shared.count_active_wip() == 2
        assert shared.connection.in_transaction is False
    finally:
        shared.close()
