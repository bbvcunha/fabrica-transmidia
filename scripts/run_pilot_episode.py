"""CLI Piloto `flow_dropzone` (`M1 -> M4`): gera `outbox_flow/shot_manifest.json` para o Flow."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from src.agents import (
    AgentCanonScreenwriter,
    AgentContinuityQAGuardian,
    AgentShowrunnerCritic,
    AgentVisualDirector,
    LLMSettings,
)
from src.agents.prompts import screenwriter as sw_prompts
from src.agents.visual_director import sanitize_culinary_prompt
from src.domain.canon import CanonStateLedger
from src.domain.enums import (
    AutonomyStage,
    BeatComponent,
    EndingStrategy,
    ExecutionProfile,
    GateDecision,
    MediaProviderMode,
    PacingMode,
    SourceGenre,
)
from src.domain.governance import AutonomyPolicy, ConfigFingerprint
from src.domain.retention import RetentionBeat, RetentionBlueprint, RTMTraceabilityItem
from src.finops.engine import FinOpsEngine
from src.notifications.hitl import InMemoryNotifier
from src.orchestrator.db import OrchestratorDB
from src.orchestrator.graph import CoreDAGOrchestrator
from src.orchestrator.nodes.common import (
    AudioMixOutput,
    MasteringOutput,
    OrchestratorDependencies,
    PublishResult,
    QAEvaluation,
    ScreenwriterOutput,
    ShadowCriticVerdict,
    StoryboardOutput,
    build_default_handover_pack,
)
from src.orchestrator.state import EpisodeInput, PipelineEnvelope, ShotState, build_idempotency_key
from src.providers.flow_dropzone import FlowDropzoneAdapter, compute_file_sha256
from src.validators.g03_checks import (
    MANDATORY_VIDEO_PROMPT_SUFFIX,
    BoundingBox,
    CaptionBlockSpec,
    SocialAudioInput,
    VideoSafeZoneInput,
)


@dataclass(frozen=True, slots=True)
class PilotRunResult:
    """Resumo serializável da execução piloto `M1 -> M4` em `flow_dropzone`."""

    episode_id: str
    mode: str
    current_stage: str
    job_status: str
    completed_stages: list[str]
    manifest_path: str
    manifest_exists: bool
    manifest_shot_entries: int
    pending_gates: list[str]
    total_spent_usd: float


class _DryRunScreenwriter:
    def __init__(self, canon: CanonStateLedger) -> None:
        self._canon = canon

    def generate(self, env: PipelineEnvelope, *, attempt: int) -> ScreenwriterOutput:
        del attempt
        ep = env.episode_input
        canon_refs = sorted(self._canon.all_canon_refs())[:4]

        beats = [
            RetentionBeat(
                beat_id="B01",
                component=BeatComponent.HOOK,
                start_sec=0.0,
                end_sec=2.8,
                visual_disruptor="Plano fechado na frigideira chiando com fumaça aromática.",
                spoken_line="Olha o ponto exato antes do molho queimar na panela.",
                pacing_mode=PacingMode.HIGH_ENERGY,
                open_loop_opened="LOOP_MOLHO",
                mapped_shot_ids=["SH-01"],
            ),
            RetentionBeat(
                beat_id="B02",
                component=BeatComponent.PROMESSA,
                start_sec=2.8,
                end_sec=10.0,
                visual_disruptor="Mãos ajustam a chama baixa com precisão.",
                spoken_line=(
                    "Em trinta segundos você descobre o gesto simples que salva "
                    "o ponto do preparo sem perder o brilho dourado."
                ),
                pacing_mode=PacingMode.HIGH_ENERGY,
                mapped_shot_ids=["SH-01"],
            ),
            RetentionBeat(
                beat_id="B03",
                component=BeatComponent.REHOOK,
                start_sec=10.0,
                end_sec=18.0,
                visual_disruptor="Insert da colher girando o caldo brilhante na borda.",
                spoken_line=(
                    "Mas quase todo cozinheiro erra justamente na virada da "
                    "manteiga fria e perde toda a emulsão cremosa."
                ),
                pacing_mode=PacingMode.HIGH_ENERGY,
                mapped_shot_ids=["SH-02"],
            ),
            RetentionBeat(
                beat_id="B04",
                component=BeatComponent.PAYOFF,
                start_sec=18.0,
                end_sec=28.0,
                visual_disruptor="Prato principal finalizado com brilho uniforme no centro.",
                spoken_line=(
                    "Fora do fogo direto a emulsão firma em segundos e o prato "
                    "brilha como num bistrô clássico pronto para servir."
                ),
                pacing_mode=PacingMode.BREATHING_ROOM,
                open_loop_closed="LOOP_MOLHO",
                mapped_shot_ids=["SH-03"],
            ),
            RetentionBeat(
                beat_id="B05",
                component=BeatComponent.CONTINUIDADE,
                start_sec=28.0,
                end_sec=32.0,
                visual_disruptor="Tampa levantada revela vapor dourado e olhar surpreso.",
                spoken_line="Só falta o toque secreto do próximo episódio na cozinha.",
                pacing_mode=PacingMode.CONTROLLED,
                open_loop_opened="LOOP_SERIAL_NEXT",
                mapped_shot_ids=["SH-03"],
            ),
        ]
        rtm = [
            RTMTraceabilityItem(
                beat_id=b.beat_id,
                shot_id=b.mapped_shot_ids[0],
                canon_refs=canon_refs,
                qc_gate="G-01-R2",
            )
            for b in beats
        ]
        bp = RetentionBlueprint(
            target_profile=ep.execution_profile,
            duration_target_sec=32,
            source_genre=SourceGenre.CULINARY_STORY,
            core_misconception_or_conflict=(
                "Manteiga fria fora do fogo salva a emulsão sem talhar."
            ),
            canon_refs=canon_refs,
            ending_strategy=ep.ending_strategy,
            beats=beats,
            micro_promise_closed_in_payoff=(
                "Emulsão brilhante salva fora do fogo direto no PAYOFF."
            ),
            macro_cliffhanger_opened="Qual ingrediente secreto muda o sabor no próximo episódio?",
            out_of_scope_constraints=[
                "Sem receitas paralelas fora do cânone D-09.",
                "Sem fotos de pessoas reais ou legendas embutidas no vídeo bruto.",
            ],
            rtm_traceability=rtm,
        )
        return ScreenwriterOutput(
            canon_ledger=self._canon,
            retention_blueprint=bp,
            fountain_script="INT. COZINHA - DIA\nAção culinária direta no frame zero.",
            has_real_conflict=True,
            cost_usd=0.0,
        )


class _DryRunCritic:
    def evaluate_gate(self, env: PipelineEnvelope, *, gate_id: str) -> ShadowCriticVerdict:
        del env, gate_id
        return ShadowCriticVerdict(
            decision=GateDecision.APROVADO,
            rationale="Dry-run piloto aprovado (Fechamento Duplo e Mute-Test válidos).",
            cost_usd=0.0,
        )


class _DryRunVisualDirector:
    def plan_storyboard(self, env: PipelineEnvelope) -> StoryboardOutput:
        ep = env.episode_input
        refs: list[str] = []
        if env.canon_ledger is not None:
            refs = [
                env.canon_ledger.dupla_height_sheet.reference_image_uri,
                env.canon_ledger.prop_kit.sheet_uri,
            ]
            if env.canon_ledger.hero_dishes:
                refs.append(env.canon_ledger.hero_dishes[0].anchor_image_uri)
        shots = [
            ShotState(
                shot_id="SH-01",
                idempotency_key=build_idempotency_key(ep.episode_id, "SH-01", "M4", 1),
                duration_sec=3.0,
                component=BeatComponent.HOOK,
                pacing_mode=PacingMode.HIGH_ENERGY,
                is_hero_shot=True,
                prompt=sanitize_culinary_prompt(
                    "Close-up 3D stylized kitchen pan searing golden sauce with gentle steam, "
                    f"{MANDATORY_VIDEO_PROMPT_SUFFIX}"
                )[0],
                reference_uris=refs,
            ),
            ShotState(
                shot_id="SH-02",
                idempotency_key=build_idempotency_key(ep.episode_id, "SH-02", "M4", 1),
                duration_sec=3.5,
                component=BeatComponent.REHOOK,
                pacing_mode=PacingMode.HIGH_ENERGY,
                is_hero_shot=False,
                prompt=sanitize_culinary_prompt(
                    "Medium 3D stylized shot of chef hands whisking glossy sauce off heat, "
                    f"{MANDATORY_VIDEO_PROMPT_SUFFIX}"
                )[0],
                reference_uris=refs,
            ),
            ShotState(
                shot_id="SH-03",
                idempotency_key=build_idempotency_key(ep.episode_id, "SH-03", "M4", 1),
                duration_sec=4.5,
                component=BeatComponent.PAYOFF,
                pacing_mode=PacingMode.BREATHING_ROOM,
                is_hero_shot=True,
                prompt=sanitize_culinary_prompt(
                    "Hero 3D stylized plating shot revealing glossy finished dish on warm counter, "
                    f"{MANDATORY_VIDEO_PROMPT_SUFFIX}"
                )[0],
                reference_uris=refs,
            ),
        ]
        return StoryboardOutput(shots=shots, cost_usd=0.0)


class _StubQA:
    def evaluate_shot(self, shot: ShotState, env: PipelineEnvelope) -> QAEvaluation:
        del shot, env
        return QAEvaluation(score=0.95, cost_usd=0.0)


class _StubAudio:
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
            cost_usd=0.0,
        )


class _StubMastering:
    def master_episode(self, env: PipelineEnvelope) -> MasteringOutput:
        ep_id = env.episode_input.episode_id
        uri = f"jobs/{ep_id}/master_1080x1920.mp4"
        sha = hashlib.sha256(uri.encode()).hexdigest()
        return MasteringOutput(
            master_video_uri=uri,
            master_video_sha256=sha,
            safe_zone_metrics=VideoSafeZoneInput(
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
                        text="Ponto perfeito",
                        box=BoundingBox(x=140, y=1180, width=700, height=120),
                        fg_hex="#FFFFFF",
                        bg_hex="#101010",
                    )
                ],
            ),
            handover_pack=build_default_handover_pack(
                episode_id=ep_id,
                master_video_uri=uri,
                master_sha256=sha,
                audio_license_ref=env.episode_input.audio_commercial_license_ref,
                config_fingerprint=env.config_fingerprint,
            ),
        )


class _StubPublisher:
    def publish_resumable(
        self,
        *,
        episode_id: str,
        idempotency_key: str,
        handover: Any,
    ) -> PublishResult:
        del idempotency_key, handover
        return PublishResult(
            published_media_id=f"pilot_media_{episode_id}",
            remote_job_id=f"pilot_container_{episode_id}",
            post_publish_3s_hold_rate=0.70,
        )

    def reconcile_publish(
        self,
        *,
        episode_id: str,
        idempotency_key: str,
        remote_job_id: str | None,
    ) -> PublishResult | None:
        del episode_id, idempotency_key, remote_job_id
        return None


def run_pilot_episode(
    *,
    source_path: Path,
    canon_path: Path,
    episode_id: str,
    program_id: str = "prog_pilot_01",
    jobs_dir: Path = Path("jobs"),
    db_path: Path | None = None,
    live: bool = False,
    auto_approve_hitl: bool = True,
) -> PilotRunResult:
    """Executa um episódio piloto de `M1 -> M4` em `flow_dropzone` gerando `shot_manifest.json`."""
    if not source_path.is_file():
        raise FileNotFoundError(f"Arquivo fonte D-00A não encontrado: {source_path}")
    if not canon_path.is_file():
        raise FileNotFoundError(f"Arquivo cânone D-09 não encontrado: {canon_path}")

    canon = CanonStateLedger.model_validate_json(canon_path.read_text(encoding="utf-8"))
    resolved_db = db_path if db_path is not None else jobs_dir / "pilot_orchestrator.db"
    db = OrchestratorDB(resolved_db)
    finops = FinOpsEngine(db)
    dropzone = FlowDropzoneAdapter(jobs_base_dir=jobs_dir)

    try:
        if live:
            settings = LLMSettings()
            screenwriter: Any = AgentCanonScreenwriter(
                settings=settings,
                default_canon_ledger=canon,
            )
            critic: Any = AgentShowrunnerCritic(settings=settings)
            visual_director: Any = AgentVisualDirector(settings=settings)
            qa_guardian: Any = AgentContinuityQAGuardian(settings=settings)
            llm_model_id = settings.llm_model_pro
        else:
            screenwriter = _DryRunScreenwriter(canon)
            critic = _DryRunCritic()
            visual_director = _DryRunVisualDirector()
            qa_guardian = _StubQA()
            llm_model_id = "dry-run-fake-llm"

        deps = OrchestratorDependencies(
            db=db,
            finops=finops,
            media_provider=dropzone,
            screenwriter=screenwriter,
            critic=critic,
            visual_director=visual_director,
            qa_guardian=qa_guardian,
            audio_engine=_StubAudio(),
            mastering_engine=_StubMastering(),
            publisher=_StubPublisher(),
            notifier=InMemoryNotifier(),
        )
        orch = CoreDAGOrchestrator(deps)
        fp = ConfigFingerprint(
            git_commit="pilot_cli",
            prompt_template_version=f"{sw_prompts.PROMPT_VERSION}-{sw_prompts.prompt_fingerprint()}",
            llm_model_id=llm_model_id,
            media_provider_mode=MediaProviderMode.FLOW_DROPZONE,
            media_model_id="google-flow-manual",
            seed=42,
            ffmpeg_version="7.0",
        )
        ep_input = EpisodeInput(
            program_id=program_id,
            episode_id=episode_id,
            source_text_path=str(source_path),
            execution_profile=ExecutionProfile.PROFILE_REEL_VIRAL,
            media_provider=MediaProviderMode.FLOW_DROPZONE,
            ending_strategy=EndingStrategy.SERIAL_CLIFFHANGER,
            duration_target_sec=32,
            is_self_owned_ip=True,
        )
        policy = AutonomyPolicy(
            current_stage=(
                AutonomyStage.STAGE_3_FULL_AUTO
                if auto_approve_hitl
                else AutonomyStage.STAGE_1_CALIBRATION_HITL
            )
        )

        env = orch.start_episode(
            episode_input=ep_input,
            config_fingerprint=fp,
            autonomy_policy=policy,
        )

        # Em dry-run, deposita keyframes sintéticos para avançar M3 -> M4 e gerar manifest de vídeo
        if not live:
            pending = orch.pending_interrupts(episode_id)
            if pending and pending[0].get("gate_id") == "M3/FLOW_DROPZONE_KEYFRAMES":
                inbox_dir = dropzone.episode_inbox_dir(episode_id)
                manifest_data = json.loads(
                    dropzone.manifest_path(episode_id).read_text(encoding="utf-8")
                )
                for entry in manifest_data.get("shots", []):
                    if entry.get("kind") == "keyframe":
                        sid = str(entry["shot_id"])
                        kf_file = inbox_dir / f"{sid}_keyframe.png"
                        kf_file.write_bytes(f"DRY_RUN_KEYFRAME_{sid}".encode())
                        sha = compute_file_sha256(kf_file)
                        (inbox_dir / f"{sid}_keyframe.png.sha256").write_text(
                            sha, encoding="utf-8"
                        )
                env = orch.resume_episode(episode_id, {"status": "keyframes_deposited"})

        manifest_path = dropzone.manifest_path(episode_id)
        entries_count = 0
        if manifest_path.is_file():
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            entries_count = len(payload.get("shots", []))

        pending_gates = [
            str(item.get("gate_id", "unknown")) for item in orch.pending_interrupts(episode_id)
        ]
        db_row = db.get_episode(episode_id)
        active_stage = str(db_row["current_stage"]) if db_row is not None else env.current_stage
        return PilotRunResult(
            episode_id=episode_id,
            mode="live" if live else "dry-run",
            current_stage=active_stage,
            job_status=env.job_status.value,
            completed_stages=list(env.completed_stages),
            manifest_path=str(manifest_path),
            manifest_exists=manifest_path.is_file(),
            manifest_shot_entries=entries_count,
            pending_gates=pending_gates,
            total_spent_usd=env.total_spent_usd,
        )
    finally:
        db.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CLI Piloto flow_dropzone (M1 -> M4) gerando outbox_flow/shot_manifest.json."
    )
    parser.add_argument("--source", type=Path, required=True, help="Arquivo D-00A (.txt ou .md).")
    parser.add_argument("--canon", type=Path, required=True, help="Arquivo D-09 (canon.json).")
    parser.add_argument("--episode-id", type=str, required=True, help="ID do episódio (ex.: EP01).")
    parser.add_argument("--program-id", type=str, default="prog_pilot_01", help="ID do programa.")
    parser.add_argument(
        "--jobs-dir", type=Path, default=Path("jobs"), help="Diretório base de jobs/."
    )
    parser.add_argument("--db-path", type=Path, default=None, help="Caminho SQLite WAL opcional.")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Execução offline com fakes determinísticos (padrão seguro, US$ 0).",
    )
    mode_group.add_argument(
        "--live",
        action="store_true",
        default=False,
        help="Execução real usando LLMs configurados no .env.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = run_pilot_episode(
        source_path=args.source,
        canon_path=args.canon,
        episode_id=args.episode_id,
        program_id=args.program_id,
        jobs_dir=args.jobs_dir,
        db_path=args.db_path,
        live=bool(args.live),
    )
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
