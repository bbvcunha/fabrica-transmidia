"""Suite 100% offline da Sprint 6: Provedores Remotos, Notificações, IG Resumable e FastAPI HITL."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path
from typing import Any

import pytest

from src.domain import (
    ConfigFingerprint,
    CoQCategory,
    JobStatus,
    MediaProviderMode,
)
from src.finops import FinOpsEngine
from src.orchestrator import (
    IdempotencyStatus,
    OrchestratorDB,
    UnknownIdempotencyError,
    build_idempotency_key,
)
from src.providers import (
    ConversationalEditRequest,
    KeyframeRequest,
    ProviderTimeoutError,
    VideoShotRequest,
    compute_file_sha256,
)
from src.providers.gemini_api import GeminiApiAdapter, GeminiMediaSettings


def _make_fp(mode: MediaProviderMode = MediaProviderMode.GEMINI_API) -> ConfigFingerprint:
    return ConfigFingerprint(
        git_commit="2c5dd18",
        prompt_template_version="2.0.0",
        llm_model_id="gemini-2.5-pro",
        media_provider_mode=mode,
        media_model_id="gemini-omni-1.2-flash",
        seed=42,
        ffmpeg_version="6.1.1",
    )


class _FakeInteractionObj:
    def __init__(
        self,
        *,
        interaction_id: str,
        status: str = "completed",
        image_bytes: bytes | None = None,
        video_uri: str | None = None,
        error: str | None = None,
    ) -> None:
        self.id = interaction_id
        self.status = status
        self.error = error
        self.output_image = (
            type(
                "_Img",
                (),
                {
                    "data": base64.b64encode(image_bytes).decode("ascii"),
                    "mime_type": "image/png",
                },
            )()
            if image_bytes is not None
            else None
        )
        self.output_video = (
            type("_Vid", (), {"uri": video_uri, "mime_type": "video/mp4"})()
            if video_uri is not None
            else None
        )


class _FakeUploadedFileObj:
    def __init__(self, name: str, uri: str, mime_type: str, state: str = "ACTIVE") -> None:
        self.name = name
        self.uri = uri
        self.mime_type = mime_type
        self.state = type("_State", (), {"name": state})()


class _FakeGenAIClient:
    """Fake determinístico offline do `google.genai.Client` (`interactions` + `files`)."""

    def __init__(
        self,
        *,
        png_payload: bytes = b"\x89PNG\r\n\x1a\nFAKE_KEYFRAME_9X16",
        mp4_payload: bytes = b"\x00\x00\x00\x18ftypmp42FAKE_VIDEO_9X16",
        poll_statuses_by_id: dict[str, list[str]] | None = None,
    ) -> None:
        self.png_payload = png_payload
        self.mp4_payload = mp4_payload
        self.poll_statuses_by_id = dict(poll_statuses_by_id or {})
        self.create_calls: list[dict[str, Any]] = []
        self.get_calls: list[str] = []
        self.uploaded_files: list[str] = []
        self.downloaded_uris: list[str] = []
        self._counter = 0
        self._stored: dict[str, _FakeInteractionObj] = {}

        outer = self

        class _InteractionsAPI:
            def create(self, **kwargs: Any) -> _FakeInteractionObj:
                outer._counter += 1
                outer.create_calls.append(kwargs)
                model = str(kwargs.get("model", ""))
                inter_id = f"inter_{outer._counter:03d}"
                if "nano-banana" in model or (
                    isinstance(kwargs.get("response_format"), dict)
                    and kwargs["response_format"].get("type") == "image"
                ):
                    obj = _FakeInteractionObj(
                        interaction_id=inter_id,
                        status="completed",
                        image_bytes=outer.png_payload,
                    )
                    outer._stored[inter_id] = obj
                    return obj

                statuses = outer.poll_statuses_by_id.get(inter_id)
                init_status = statuses.pop(0) if statuses else "in_progress"
                video_uri = (
                    f"https://generativelanguage.googleapis.com/files/vid_{outer._counter:03d}"
                )
                obj = _FakeInteractionObj(
                    interaction_id=inter_id,
                    status=init_status,
                    video_uri=video_uri if init_status == "completed" else None,
                )
                outer._stored[inter_id] = obj
                return obj

            def get(self, interaction_id: str | None = None, *, id: str | None = None) -> Any:
                target_id = interaction_id or id or ""
                outer.get_calls.append(target_id)
                statuses = outer.poll_statuses_by_id.get(target_id)
                next_status = statuses.pop(0) if statuses else "completed"
                video_uri = f"https://generativelanguage.googleapis.com/files/vid_for_{target_id}"
                obj = _FakeInteractionObj(
                    interaction_id=target_id,
                    status=next_status,
                    video_uri=video_uri if next_status == "completed" else None,
                    error="generation failed" if next_status == "failed" else None,
                )
                outer._stored[target_id] = obj
                return obj

        class _FilesAPI:
            def upload(self, *, file: Any, config: Any = None) -> _FakeUploadedFileObj:
                path_str = str(file)
                outer.uploaded_files.append(path_str)
                idx = len(outer.uploaded_files)
                mime = getattr(config, "mime_type", None) or "image/png"
                return _FakeUploadedFileObj(
                    name=f"files/ref_{idx:03d}",
                    uri=f"https://generativelanguage.googleapis.com/files/ref_{idx:03d}",
                    mime_type=mime,
                    state="ACTIVE",
                )

            def get(self, *, name: str) -> _FakeUploadedFileObj:
                return _FakeUploadedFileObj(
                    name=name,
                    uri=f"https://generativelanguage.googleapis.com/{name}",
                    mime_type="image/png",
                    state="ACTIVE",
                )

            def download(self, *, file: Any) -> bytes:
                uri = getattr(file, "uri", str(file))
                outer.downloaded_uris.append(str(uri))
                return outer.mp4_payload

        self.interactions = _InteractionsAPI()
        self.files = _FilesAPI()


@pytest.mark.unit
def test_gemini_api_generate_keyframe_records_sha256_and_finops(tmp_path: Path) -> None:
    db = OrchestratorDB(tmp_path / "test.db")
    db.register_or_activate_episode(
        episode_id="EP_GEM_01",
        program_id="PROG_01",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.GEMINI_API,
    )
    finops = FinOpsEngine(db)
    fp = _make_fp()

    set_plate = tmp_path / "set_plate_kitchen.png"
    dupla_sheet = tmp_path / "dupla_height_sheet.png"
    set_plate.write_bytes(b"\x89PNG\r\n\x1a\nSET_PLATE")
    dupla_sheet.write_bytes(b"\x89PNG\r\n\x1a\nDUPLA_SHEET")

    fake_client = _FakeGenAIClient(png_payload=b"\x89PNG\r\n\x1a\nKEYFRAME_S01_BYTES")
    adapter = GeminiApiAdapter(
        jobs_base_dir=tmp_path / "jobs",
        finops=finops,
        config_fingerprint=fp,
        media_settings=GeminiMediaSettings(gemini_image_cost_usd=0.042),
        client=fake_client,
    )

    res = adapter.generate_keyframe(
        KeyframeRequest(
            episode_id="EP_GEM_01",
            shot_id="S01",
            idempotency_key=build_idempotency_key("EP_GEM_01", "S01", "M3_KF", 1),
            prompt="Chef 3D estilizado cortando ervas na bancada; Set_Plate angulo A.",
            reference_uris=[str(set_plate), str(dupla_sheet)],
            seed=42,
        )
    )

    assert res.status is JobStatus.COMPLETED
    assert res.asset_path is not None
    saved_kf = Path(res.asset_path)
    assert saved_kf.is_file()
    assert saved_kf.read_bytes() == b"\x89PNG\r\n\x1a\nKEYFRAME_S01_BYTES"
    assert res.asset_sha256 == hashlib.sha256(b"\x89PNG\r\n\x1a\nKEYFRAME_S01_BYTES").hexdigest()
    assert res.asset_sha256 == compute_file_sha256(saved_kf)
    assert res.model_id == "gemini-nano-banana-2.1"
    assert res.cost_usd == pytest.approx(0.042)
    assert res.recorded_in_finops is True

    txs = db.list_finops_transactions("EP_GEM_01")
    assert len(txs) == 1
    assert txs[0].coq_category is CoQCategory.FIRST_PASS
    assert txs[0].cost_usd == pytest.approx(0.042)
    assert txs[0].shot_id == "S01"

    # Reject > 6 references per Nano Banana / Set_Plates constraint in Sprint 6 spec
    with pytest.raises(ValueError, match="6"):
        adapter.generate_keyframe(
            KeyframeRequest(
                episode_id="EP_GEM_01",
                shot_id="S02",
                idempotency_key=build_idempotency_key("EP_GEM_01", "S02", "M3_KF", 1),
                prompt="Plano com excesso de referências",
                reference_uris=[str(set_plate)] * 7,
            )
        )
    db.close()


@pytest.mark.unit
def test_gemini_api_generate_video_respects_omni_frame_with_refs_flag_and_polls(
    tmp_path: Path,
) -> None:
    db = OrchestratorDB(tmp_path / "test_vid.db")
    db.register_or_activate_episode(
        episode_id="EP_GEM_02",
        program_id="PROG_01",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.GEMINI_API,
    )
    finops = FinOpsEngine(db)
    fp = _make_fp()

    kf = tmp_path / "S01_kf.png"
    ref_prop = tmp_path / "prop_kit.png"
    kf.write_bytes(b"\x89PNG\r\n\x1a\nKF_START")
    ref_prop.write_bytes(b"\x89PNG\r\n\x1a\nPROP_REF")

    expected_mp4 = b"\x00\x00\x00\x18ftypmp42OMNI_VIDEO_BYTES_720P"
    fake_client = _FakeGenAIClient(
        mp4_payload=expected_mp4,
        poll_statuses_by_id={
            "inter_001": ["in_progress", "in_progress", "completed"],
            "inter_002": ["in_progress", "completed"],
        },
    )

    # Case A: OMNI_ALLOW_FRAME_WITH_REFS=False -> omits reference_uris when keyframe_uri is present
    adapter_exclusive = GeminiApiAdapter(
        jobs_base_dir=tmp_path / "jobs",
        finops=finops,
        config_fingerprint=fp,
        media_settings=GeminiMediaSettings(
            omni_allow_frame_with_refs=False,
            gemini_video_resolution="720p",
            gemini_video_cost_per_sec_720p_usd=0.07,
            poll_interval_sec=0.0,
        ),
        client=fake_client,
    )
    res_a = adapter_exclusive.generate_video(
        VideoShotRequest(
            episode_id="EP_GEM_02",
            shot_id="S01",
            idempotency_key=build_idempotency_key("EP_GEM_02", "S01", "M4", 1),
            prompt="Chef vira a frigideira em movimento único.",
            duration_sec=5.0,
            keyframe_uri=str(kf),
            reference_uris=[str(ref_prop)],
        )
    )
    assert res_a.status is JobStatus.COMPLETED
    assert res_a.asset_path is not None
    assert Path(res_a.asset_path).read_bytes() == expected_mp4
    assert res_a.asset_sha256 == hashlib.sha256(expected_mp4).hexdigest()
    assert res_a.interaction_id == "inter_001"
    assert res_a.cost_usd == pytest.approx(0.35)
    call_a_inputs = fake_client.create_calls[0]["input"]
    image_inputs_a = [p for p in call_a_inputs if p.get("type") == "image"]
    assert len(image_inputs_a) == 1  # Only keyframe_uri uploaded!
    assert fake_client.create_calls[0]["response_format"]["aspect_ratio"] == "9:16"
    assert fake_client.create_calls[0]["response_format"]["duration"] == "5s"
    assert fake_client.create_calls[0]["response_format"]["resolution"] == "720p"

    # Case B: OMNI_ALLOW_FRAME_WITH_REFS=True -> includes keyframe_uri + reference_uris
    adapter_combined = GeminiApiAdapter(
        jobs_base_dir=tmp_path / "jobs",
        finops=finops,
        config_fingerprint=fp,
        media_settings=GeminiMediaSettings(
            omni_allow_frame_with_refs=True,
            gemini_video_resolution="360p",
            poll_interval_sec=0.0,
        ),
        client=fake_client,
    )
    res_b = adapter_combined.generate_video(
        VideoShotRequest(
            episode_id="EP_GEM_02",
            shot_id="S02",
            idempotency_key=build_idempotency_key("EP_GEM_02", "S02", "M4", 1),
            prompt=" Vapor subindo da caçarola sobre o fogão canônico.",
            duration_sec=4.0,
            keyframe_uri=str(kf),
            reference_uris=[str(ref_prop)],
        )
    )
    assert res_b.status is JobStatus.COMPLETED
    call_b_inputs = fake_client.create_calls[1]["input"]
    image_inputs_b = [p for p in call_b_inputs if p.get("type") == "image"]
    assert len(image_inputs_b) == 2  # keyframe_uri + prop_kit!
    assert fake_client.create_calls[1]["response_format"]["resolution"] == "360p"
    db.close()


@pytest.mark.unit
def test_gemini_api_conversational_edit_uses_previous_interaction_id_and_rework_coq(
    tmp_path: Path,
) -> None:
    db = OrchestratorDB(tmp_path / "test_edit.db")
    db.register_or_activate_episode(
        episode_id="EP_GEM_03",
        program_id="PROG_01",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.GEMINI_API,
    )
    finops = FinOpsEngine(db)
    fp = _make_fp()
    edited_mp4 = b"\x00\x00\x00\x18ftypmp42EDITED_CLIP_BYTES"
    fake_client = _FakeGenAIClient(
        mp4_payload=edited_mp4,
        poll_statuses_by_id={"inter_001": ["in_progress", "completed"]},
    )
    adapter = GeminiApiAdapter(
        jobs_base_dir=tmp_path / "jobs",
        finops=finops,
        config_fingerprint=fp,
        media_settings=GeminiMediaSettings(poll_interval_sec=0.0),
        client=fake_client,
    )
    assert adapter.supports_conversational_edit is True

    edit_res = adapter.conversational_edit(
        ConversationalEditRequest(
            episode_id="EP_GEM_03",
            shot_id="S01",
            idempotency_key=build_idempotency_key("EP_GEM_03", "S01", "M5_EDIT", 2),
            previous_interaction_id="inter_orig_s01",
            corrective_instruction="Fix the left hand grip on the wooden spoon.",
        )
    )

    assert edit_res.status is JobStatus.COMPLETED
    assert edit_res.asset_path is not None
    assert Path(edit_res.asset_path).read_bytes() == edited_mp4
    assert edit_res.interaction_id == "inter_001"
    assert fake_client.create_calls[0]["previous_interaction_id"] == "inter_orig_s01"

    txs = db.list_finops_transactions("EP_GEM_03")
    assert len(txs) == 1
    assert txs[0].coq_category is CoQCategory.REWORK
    db.close()


@pytest.mark.unit
def test_gemini_api_timeout_marks_unknown_and_reconcile_job_recovers_without_double_billing(
    tmp_path: Path,
) -> None:
    db = OrchestratorDB(tmp_path / "test_reconcile.db")
    db.register_or_activate_episode(
        episode_id="EP_GEM_04",
        program_id="PROG_01",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.GEMINI_API,
    )
    finops = FinOpsEngine(db)
    fp = _make_fp()
    recovered_mp4 = b"\x00\x00\x00\x18ftypmp42RECONCILED_WITHOUT_DOUBLE_CHARGE"

    # First 5 polls remain in_progress -> triggers timeout; later reconcile poll returns completed
    fake_client = _FakeGenAIClient(
        mp4_payload=recovered_mp4,
        poll_statuses_by_id={
            "inter_001": ["in_progress", "in_progress", "in_progress", "completed"],
        },
    )
    adapter = GeminiApiAdapter(
        jobs_base_dir=tmp_path / "jobs",
        finops=finops,
        config_fingerprint=fp,
        media_settings=GeminiMediaSettings(
            poll_interval_sec=0.01,
            poll_timeout_sec=0.015,
            gemini_video_cost_per_sec_720p_usd=0.07,
        ),
        client=fake_client,
    )

    idem_key = build_idempotency_key("EP_GEM_04", "S01", "M4", 1)
    db.begin_idempotent_call(
        idempotency_key=idem_key,
        episode_id="EP_GEM_04",
        shot_id="S01",
        stage="M4",
    )

    with pytest.raises(ProviderTimeoutError) as exc_info:
        adapter.generate_video(
            VideoShotRequest(
                episode_id="EP_GEM_04",
                shot_id="S01",
                idempotency_key=idem_key,
                prompt="Plano lento do caldo fervendo na panela de cobre.",
                duration_sec=6.0,
                keyframe_uri=None,
                reference_uris=[],
            )
        )

    remote_id = exc_info.value.remote_job_id
    assert remote_id == "inter_001"
    # Zero FinOps charge recorded during unresolved timeout
    assert len(db.list_finops_transactions("EP_GEM_04")) == 0

    db.mark_idempotency_unknown(idem_key, remote_job_id=remote_id)
    with pytest.raises(UnknownIdempotencyError):
        db.begin_idempotent_call(
            idempotency_key=idem_key,
            episode_id="EP_GEM_04",
            shot_id="S01",
            stage="M4",
        )

    # Reconcile queries remote_job_id without calling interactions.create again
    create_count_before = len(fake_client.create_calls)
    reconciled = adapter.reconcile_job(
        episode_id="EP_GEM_04",
        shot_id="S01",
        idempotency_key=idem_key,
        remote_job_id=remote_id,
    )
    assert len(fake_client.create_calls) == create_count_before  # ZERO new paid generation!
    assert reconciled.status is JobStatus.COMPLETED
    assert reconciled.asset_path is not None
    assert Path(reconciled.asset_path).read_bytes() == recovered_mp4
    assert reconciled.asset_sha256 == hashlib.sha256(recovered_mp4).hexdigest()

    db.reconcile_unknown_call(
        idem_key,
        resolved_status=IdempotencyStatus.SUCCEEDED,
        remote_job_id=reconciled.remote_job_id,
        result={"asset_path": reconciled.asset_path, "asset_sha256": reconciled.asset_sha256},
    )
    txs = db.list_finops_transactions("EP_GEM_04")
    assert len(txs) == 1
    assert txs[0].coq_category is CoQCategory.FIRST_PASS
    db.close()


# ===========================================================================
# 2. FlowMcpBridgeAdapter (Conta Secundária Isolada + Circuit Breaker R-02)
# ===========================================================================


@pytest.mark.unit
def test_flow_mcp_bridge_blocks_without_secondary_account_confirmation(tmp_path: Path) -> None:
    from src.providers.flow_mcp_bridge import (
        FlowMcpAccountIsolationError,
        FlowMcpBridgeAdapter,
        FlowMcpBridgeSettings,
    )

    with pytest.raises(FlowMcpAccountIsolationError, match="FLOW_MCP_SECONDARY_ACCOUNT_CONFIRMED"):
        FlowMcpBridgeAdapter(
            jobs_base_dir=tmp_path / "jobs",
            settings=FlowMcpBridgeSettings(
                flow_mcp_secondary_account_confirmed=False,
                flow_mcp_bridge_url="http://127.0.0.1:8787",
            ),
        )


@pytest.mark.unit
def test_flow_mcp_bridge_trips_circuit_breaker_on_dom_or_unusual_activity_and_logs_g06(
    tmp_path: Path,
) -> None:
    import httpx

    from src.domain import RiskStatus
    from src.providers.flow_dropzone import FlowDropzoneAdapter
    from src.providers.flow_mcp_bridge import FlowMcpBridgeAdapter, FlowMcpBridgeSettings

    db = OrchestratorDB(tmp_path / "test_mcp.db")
    db.register_or_activate_episode(
        episode_id="EP_MCP_01",
        program_id="PROG_01",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.FLOW_MCP_BRIDGE,
    )
    finops = FinOpsEngine(db)
    fp = _make_fp(MediaProviderMode.FLOW_MCP_BRIDGE)

    bridge_calls: list[str] = []

    def _mock_bridge(request: httpx.Request) -> httpx.Response:
        bridge_calls.append(str(request.url))
        return httpx.Response(
            403,
            json={
                "error": "Unusual Activity detected on Flow UI; DOM selector #prompt-input missing"
            },
        )

    http_client = httpx.Client(transport=httpx.MockTransport(_mock_bridge))
    dropzone = FlowDropzoneAdapter(jobs_base_dir=tmp_path / "jobs")

    adapter = FlowMcpBridgeAdapter(
        jobs_base_dir=tmp_path / "jobs",
        db=db,
        finops=finops,
        config_fingerprint=fp,
        dropzone_fallback=dropzone,
        settings=FlowMcpBridgeSettings(
            flow_mcp_secondary_account_confirmed=True,
            flow_mcp_bridge_url="http://127.0.0.1:8787",
        ),
        http_client=http_client,
    )

    res_1 = adapter.generate_video(
        VideoShotRequest(
            episode_id="EP_MCP_01",
            shot_id="S01",
            idempotency_key=build_idempotency_key("EP_MCP_01", "S01", "M4", 1),
            prompt="Chef salteando legumes em movimento único.",
            duration_sec=4.0,
            keyframe_uri=None,
            reference_uris=[],
        )
    )
    assert adapter.circuit_breaker_tripped is True
    assert len(bridge_calls) == 1
    assert res_1.status is JobStatus.WAITING_DROPZONE
    assert dropzone.manifest_path("EP_MCP_01").is_file()

    # Subsequent shot must NOT touch broken Flow MCP bridge again (zero DOM waste)
    res_2 = adapter.generate_video(
        VideoShotRequest(
            episode_id="EP_MCP_01",
            shot_id="S02",
            idempotency_key=build_idempotency_key("EP_MCP_01", "S02", "M4", 1),
            prompt="Prato empratado na bancada canônica.",
            duration_sec=4.0,
            keyframe_uri=None,
            reference_uris=[],
        )
    )
    assert len(bridge_calls) == 1
    assert res_2.status is JobStatus.WAITING_DROPZONE

    # Verify G-06 (R-02) was logged in governance_log
    g06_rows = db.list_governance_records("EP_MCP_01", artifact_class="G-06")
    assert len(g06_rows) == 1
    assert g06_rows[0]["artifact_id"] == "R-02"
    assert RiskStatus.TRIGGERED.value in g06_rows[0]["payload_json"]

    # Also verify fallback to GeminiApiAdapter when configured and within FinOps G-04 budget
    db.register_or_activate_episode(
        episode_id="EP_MCP_02",
        program_id="PROG_01",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.GEMINI_API,
    )
    fake_genai = _FakeGenAIClient(
        mp4_payload=b"\x00\x00\x00\x18ftypmp42GEMINI_FALLBACK_MP4",
        poll_statuses_by_id={"inter_001": ["completed"]},
    )
    gemini_fb = GeminiApiAdapter(
        jobs_base_dir=tmp_path / "jobs",
        finops=finops,
        config_fingerprint=_make_fp(MediaProviderMode.GEMINI_API),
        media_settings=GeminiMediaSettings(poll_interval_sec=0.0),
        client=fake_genai,
    )

    def _dom_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Flow MCP session timed out", request=request)

    adapter_with_gemini = FlowMcpBridgeAdapter(
        jobs_base_dir=tmp_path / "jobs",
        db=db,
        finops=finops,
        config_fingerprint=_make_fp(MediaProviderMode.GEMINI_API),
        dropzone_fallback=dropzone,
        gemini_fallback=gemini_fb,
        settings=FlowMcpBridgeSettings(
            flow_mcp_secondary_account_confirmed=True,
            flow_mcp_bridge_url="http://127.0.0.1:8787",
        ),
        http_client=httpx.Client(transport=httpx.MockTransport(_dom_timeout)),
    )
    res_gem = adapter_with_gemini.generate_video(
        VideoShotRequest(
            episode_id="EP_MCP_02",
            shot_id="S01",
            idempotency_key=build_idempotency_key("EP_MCP_02", "S01", "M4", 1),
            prompt="Close-up da colher de pau mexendo o molho.",
            duration_sec=4.0,
            keyframe_uri=None,
            reference_uris=[],
        )
    )
    assert adapter_with_gemini.circuit_breaker_tripped is True
    assert res_gem.status is JobStatus.COMPLETED
    assert res_gem.model_id == "gemini-omni-1.2-flash"
    http_client.close()
    db.close()


# ===========================================================================
# 3. Notificações Reais (Telegram / WhatsApp / Composite) & Webhook Parsers
# ===========================================================================


@pytest.mark.unit
def test_telegram_and_whatsapp_notifiers_dispatch_via_httpx_and_parse_callbacks() -> None:
    import hashlib as _hashlib
    import hmac
    import json

    import httpx

    from src.domain import GateDecision, HITLChannel
    from src.notifications import (
        CompositeNotifier,
        HITLApprovalRequest,
        TelegramNotifier,
        WebhookAuthError,
        WhatsAppNotifier,
        parse_telegram_callback,
        parse_whatsapp_webhook,
    )

    captured_requests: list[tuple[str, dict[str, Any], dict[str, str]]] = []

    def _mock_transport(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode("utf-8"))
        captured_requests.append((str(req.url), body, dict(req.headers)))
        return httpx.Response(200, json={"ok": True, "messages": [{"id": "wamid.001"}]})

    client = httpx.Client(transport=httpx.MockTransport(_mock_transport))
    tg = TelegramNotifier(
        bot_token="123456:TEST_BOT_TOKEN",
        chat_id="998877",
        http_client=client,
    )
    wa = WhatsAppNotifier(
        api_url="https://graph.facebook.com/v21.0/102030/messages",
        api_token="WA_BEARER_TOKEN",
        recipient_phone="5511988887777",
        http_client=client,
    )
    composite = CompositeNotifier(telegram=tg, whatsapp=wa)

    hitl_req = HITLApprovalRequest(
        episode_id="EP_NOTIF_01",
        program_id="PROG_01",
        macro_stage="M2",
        gate_id="T-04/G-01-R1",
        shadow_critic_verdict=GateDecision.APROVADO,
        shadow_critic_rationale="Fechamento duplo íntegro.",
        spent_usd=0.18,
        spent_brl=1.04,
        budget_cap_usd=2.50,
    )

    dispatched = composite.send_hitl_request(hitl_req)
    assert HITLChannel.TELEGRAM in dispatched
    assert HITLChannel.WHATSAPP in dispatched
    assert len(captured_requests) == 2
    assert "api.telegram.org/bot123456:TEST_BOT_TOKEN/sendMessage" in captured_requests[0][0]
    assert captured_requests[0][1]["chat_id"] == "998877"
    assert "graph.facebook.com/v21.0/102030/messages" in captured_requests[1][0]
    assert captured_requests[1][2]["authorization"] == "Bearer WA_BEARER_TOKEN"

    composite.send_alert(
        episode_id="EP_NOTIF_01",
        title="FINOPS_70",
        message="Consumo atingiu 72%",
    )
    assert len(captured_requests) == 4

    # Validate Telegram callback parser + secret validation
    tg_webhook_body = {
        "update_id": 5001,
        "callback_query": {
            "id": "cbq_99",
            "from": {"id": 998877, "username": "ep_03"},
            "data": "hitl:EP_NOTIF_01:T-04/G-01-R1:APPROVE",
        },
    }
    with pytest.raises(WebhookAuthError):
        parse_telegram_callback(
            tg_webhook_body,
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong_secret"},
            expected_secret_token="tg_top_secret",
        )

    parsed_tg = parse_telegram_callback(
        tg_webhook_body,
        headers={"x-telegram-bot-api-secret-token": "tg_top_secret"},
        expected_secret_token="tg_top_secret",
    )
    assert parsed_tg.episode_id == "EP_NOTIF_01"
    assert parsed_tg.gate_id == "T-04/G-01-R1"
    assert parsed_tg.decision is GateDecision.APROVADO
    assert parsed_tg.abort is False
    assert parsed_tg.to_resume_payload()["decision"] == "APROVADO"

    # Validate WhatsApp webhook parser + HMAC-SHA256 signature & abort action
    wa_webhook_body = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "WABA_1",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messages": [
                                {
                                    "from": "5511988887777",
                                    "id": "wamid.btn.1",
                                    "type": "interactive",
                                    "interactive": {
                                        "type": "button_reply",
                                        "button_reply": {
                                            "id": "hitl:EP_NOTIF_01:T-31/Master_Release:ABORT",
                                            "title": "Abortar",
                                        },
                                    },
                                }
                            ]
                        },
                    }
                ],
            }
        ],
    }
    raw_wa = json.dumps(wa_webhook_body).encode("utf-8")
    sig = "sha256=" + hmac.new(b"wa_app_secret", raw_wa, _hashlib.sha256).hexdigest()

    with pytest.raises(WebhookAuthError):
        parse_whatsapp_webhook(
            wa_webhook_body,
            headers={"X-Hub-Signature-256": "sha256=deadbeef"},
            expected_secret_token="wa_app_secret",
            raw_body=raw_wa,
        )

    parsed_wa = parse_whatsapp_webhook(
        wa_webhook_body,
        headers={"X-Hub-Signature-256": sig},
        expected_secret_token="wa_app_secret",
        raw_body=raw_wa,
    )
    assert parsed_wa.episode_id == "EP_NOTIF_01"
    assert parsed_wa.gate_id == "T-31/Master_Release"
    assert parsed_wa.decision is GateDecision.REJEITADO
    assert parsed_wa.abort is True
    assert parsed_wa.to_resume_payload() == {
        "decision": "REJEITADO",
        "abort": True,
        "channel": "whatsapp",
        "gate_id": "T-31/Master_Release",
        "sender_id": "5511988887777",
    }
    client.close()


# ===========================================================================
# 4. InstagramResumablePublisher (4 Passos + Idempotência UNKNOWN + T-32B/D-67)
# ===========================================================================


@pytest.mark.unit
def test_instagram_resumable_upload_4_steps_and_ai_disclosure(tmp_path: Path) -> None:
    import json

    import httpx

    from src.engines.instagram_publisher import (
        InstagramPublisherSettings,
        InstagramResumablePublisher,
    )
    from src.orchestrator import build_default_handover_pack

    db = OrchestratorDB(tmp_path / "test_ig_ok.db")
    db.register_or_activate_episode(
        episode_id="EP_IG_01",
        program_id="PROG_01",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.FLOW_DROPZONE,
    )

    mp4_bytes = b"\x00\x00\x00\x18ftypmp42FINAL_REEL_MASTER_1080X1920" * 64
    mp4_file = tmp_path / "EP_IG_01_master.mp4"
    mp4_file.write_bytes(mp4_bytes)
    mp4_sha = compute_file_sha256(mp4_file)

    handover = build_default_handover_pack(
        episode_id="EP_IG_01",
        master_video_uri=str(mp4_file),
        master_sha256=mp4_sha,
        audio_license_ref="G-05#LIC-COMMERCIAL-001",
        config_fingerprint=_make_fp(MediaProviderMode.FLOW_DROPZONE),
    )

    step_log: list[tuple[str, str, dict[str, Any]]] = []
    poll_count = 0

    def _ig_transport(req: httpx.Request) -> httpx.Response:
        nonlocal poll_count
        url = str(req.url)
        if req.method == "POST" and url.endswith("/17841400001/media"):
            body = json.loads(req.content.decode("utf-8"))
            step_log.append(("INIT_CONTAINER", url, body))
            return httpx.Response(
                200,
                json={
                    "id": "container_9001",
                    "uri": "https://rupload.facebook.com/ig-api-upload/v21.0/container_9001",
                },
            )
        if req.method == "POST" and "rupload.facebook.com/ig-api-upload/" in url:
            step_log.append(
                (
                    "RUPLOAD_BINARY",
                    url,
                    {
                        "offset": req.headers.get("offset"),
                        "file_size": req.headers.get("file_size"),
                        "byte_len": len(req.content),
                    },
                )
            )
            return httpx.Response(200, json={"success": True})
        if req.method == "GET" and "/v21.0/container_9001" in url:
            poll_count += 1
            status_code = "IN_PROGRESS" if poll_count == 1 else "FINISHED"
            step_log.append(("POLL_STATUS", url, {"status_code": status_code}))
            return httpx.Response(200, json={"id": "container_9001", "status_code": status_code})
        if req.method == "POST" and url.endswith("/17841400001/media_publish"):
            body = json.loads(req.content.decode("utf-8"))
            step_log.append(("MEDIA_PUBLISH", url, body))
            return httpx.Response(200, json={"id": "ig_published_777"})
        raise AssertionError(f"Chamada HTTP inesperada no teste IG: {req.method} {url}")

    client = httpx.Client(transport=httpx.MockTransport(_ig_transport))
    publisher = InstagramResumablePublisher(
        db=db,
        settings=InstagramPublisherSettings(
            instagram_ig_user_id="17841400001",
            instagram_access_token="IG_LONG_TOKEN_ABC",
            instagram_expose_is_ai_generated=True,
            poll_interval_sec=0.0,
        ),
        http_client=client,
    )

    idem_key = build_idempotency_key("EP_IG_01", "MASTER", "M8_PUBLISH", 1)
    result = publisher.publish_resumable(
        episode_id="EP_IG_01",
        idempotency_key=idem_key,
        handover=handover,
    )

    assert result.published_media_id == "ig_published_777"
    assert result.remote_job_id == "container_9001"
    assert [s[0] for s in step_log] == [
        "INIT_CONTAINER",
        "RUPLOAD_BINARY",
        "POLL_STATUS",
        "POLL_STATUS",
        "MEDIA_PUBLISH",
    ]
    init_body = step_log[0][2]
    assert init_body["upload_type"] == "resumable"
    assert init_body["media_type"] == "REELS"
    assert init_body["is_ai_generated"] is True
    assert "#culinaria" in init_body["caption"]
    assert "EP_IG_01" in init_body["caption"]

    rupload_meta = step_log[1][2]
    assert rupload_meta["offset"] == "0"
    assert rupload_meta["file_size"] == str(len(mp4_bytes))
    assert rupload_meta["byte_len"] == len(mp4_bytes)
    assert step_log[-1][2]["creation_id"] == "container_9001"
    client.close()
    db.close()


@pytest.mark.unit
def test_instagram_media_publish_timeout_marks_unknown_and_reconciles_without_duplicate_post(
    tmp_path: Path,
) -> None:
    import httpx

    from src.engines.instagram_publisher import (
        InstagramPublisherSettings,
        InstagramResumablePublisher,
    )
    from src.orchestrator import build_default_handover_pack

    db = OrchestratorDB(tmp_path / "test_ig_unknown.db")
    db.register_or_activate_episode(
        episode_id="EP_IG_02",
        program_id="PROG_01",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.FLOW_DROPZONE,
    )

    mp4_file = tmp_path / "EP_IG_02_master.mp4"
    mp4_file.write_bytes(b"\x00\x00\x00\x18ftypmp42REEL_EP_IG_02")
    handover = build_default_handover_pack(
        episode_id="EP_IG_02",
        master_video_uri=str(mp4_file),
        master_sha256=compute_file_sha256(mp4_file),
        audio_license_ref="G-05#LIC-COMMERCIAL-002",
        config_fingerprint=_make_fp(MediaProviderMode.FLOW_DROPZONE),
    )

    publish_calls = 0

    def _timeout_then_reconcile_transport(req: httpx.Request) -> httpx.Response:
        nonlocal publish_calls
        url = str(req.url)
        if req.method == "POST" and url.endswith("/17841400001/media"):
            return httpx.Response(
                200,
                json={
                    "id": "container_timeout_02",
                    "uri": "https://rupload.facebook.com/ig-api-upload/v21.0/container_timeout_02",
                },
            )
        if req.method == "POST" and "rupload.facebook.com" in url:
            return httpx.Response(200, json={"success": True})
        if req.method == "GET" and "/container_timeout_02" in url:
            return httpx.Response(
                200, json={"id": "container_timeout_02", "status_code": "FINISHED"}
            )
        if req.method == "POST" and url.endswith("/17841400001/media_publish"):
            publish_calls += 1
            raise httpx.ReadTimeout("Timeout aguardando media_publish da Meta", request=req)
        if req.method == "GET" and "/17841400001/media" in url:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "ig_already_live_888",
                            "media_type": "VIDEO",
                            "caption": (
                                "Episódio EP_IG_02 — Segredo na cozinha\n"
                                "Fechamento duplo entregue! [ref:EP_IG_02]"
                            ),
                            "timestamp": "2026-12-08T15:00:00+0000",
                        }
                    ]
                },
            )
        raise AssertionError(f"Rota inesperada: {req.method} {url}")

    client = httpx.Client(transport=httpx.MockTransport(_timeout_then_reconcile_transport))
    publisher = InstagramResumablePublisher(
        db=db,
        settings=InstagramPublisherSettings(
            instagram_ig_user_id="17841400001",
            instagram_access_token="IG_LONG_TOKEN_ABC",
            poll_interval_sec=0.0,
        ),
        http_client=client,
    )

    idem_key = build_idempotency_key("EP_IG_02", "MASTER", "M8_PUBLISH", 1)
    with pytest.raises(ProviderTimeoutError) as exc_info:
        publisher.publish_resumable(
            episode_id="EP_IG_02",
            idempotency_key=idem_key,
            handover=handover,
        )

    assert exc_info.value.remote_job_id == "container_timeout_02"
    rec = db.get_idempotency_record(idem_key)
    assert rec is not None
    assert rec.status is IdempotencyStatus.UNKNOWN

    # Blind retry MUST fail with UnknownIdempotencyError before touching network
    with pytest.raises(UnknownIdempotencyError):
        publisher.publish_resumable(
            episode_id="EP_IG_02",
            idempotency_key=idem_key,
            handover=handover,
        )
    assert publish_calls == 1

    # Reconcile finds the post already published on Instagram without calling media_publish again
    reconciled = publisher.reconcile_publish(
        episode_id="EP_IG_02",
        idempotency_key=idem_key,
        remote_job_id="container_timeout_02",
    )
    assert reconciled is not None
    assert reconciled.published_media_id == "ig_already_live_888"
    assert publish_calls == 1
    client.close()
    db.close()


@pytest.mark.unit
def test_instagram_refresh_long_lived_token_day_45_and_fetch_insights_t32b_d67(
    tmp_path: Path,
) -> None:
    from datetime import UTC, datetime, timedelta

    import httpx

    from src.engines.instagram_publisher import (
        InstagramPublisherSettings,
        InstagramResumablePublisher,
    )

    db = OrchestratorDB(tmp_path / "test_ig_t32b.db")
    db.register_or_activate_episode(
        episode_id="EP_IG_03",
        program_id="PROG_01",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.FLOW_DROPZONE,
    )

    oauth_calls = 0

    def _insights_and_oauth_transport(req: httpx.Request) -> httpx.Response:
        nonlocal oauth_calls
        url = str(req.url)
        if "/oauth/access_token" in url or "/refresh_access_token" in url:
            oauth_calls += 1
            return httpx.Response(
                200,
                json={
                    "access_token": "IG_REFRESHED_60D_TOKEN",
                    "token_type": "bearer",
                    "expires_in": 5184000,
                },
            )
        if "/ig_live_999/insights" in url:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"name": "views", "values": [{"value": 10000}]},
                        {"name": "ig_reels_avg_watch_time", "values": [{"value": 42000}]},
                        {"name": "reels_skip_rate", "values": [{"value": 20.0}]},
                        {"name": "shares", "values": [{"value": 450}]},
                        {"name": "saved", "values": [{"value": 350}]},
                    ]
                },
            )
        if "/ig_live_999/comments" in url:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "c1",
                            "username": "chef_fan",
                            "text": "Qual a temperatura exata da manteiga noisette?",
                            "timestamp": "2026-12-08T16:00:00+0000",
                        },
                        {
                            "id": "c2",
                            "username": "foodie_br",
                            "text": "Por que não queimou o alho no final?",
                            "timestamp": "2026-12-08T16:05:00+0000",
                        },
                    ]
                },
            )
        raise AssertionError(f"URL inesperada: {url}")

    client = httpx.Client(transport=httpx.MockTransport(_insights_and_oauth_transport))
    publisher = InstagramResumablePublisher(
        db=db,
        jobs_base_dir=tmp_path / "jobs",
        settings=InstagramPublisherSettings(
            instagram_ig_user_id="17841400001",
            instagram_access_token="IG_INITIAL_TOKEN",
            token_refresh_day_threshold=45,
        ),
        http_client=client,
    )

    now = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
    # Day 30 (< 45): preventive refresh must NOT fire
    skip_res = publisher.refresh_long_lived_token(
        token_issued_at=now - timedelta(days=30),
        now=now,
    )
    assert skip_res.refreshed is False
    assert oauth_calls == 0

    # Day 45 (>= 45 of 60 days): preventive refresh MUST fire and update token
    ref_res = publisher.refresh_long_lived_token(
        token_issued_at=now - timedelta(days=45),
        now=now,
    )
    assert ref_res.refreshed is True
    assert ref_res.access_token == "IG_REFRESHED_60D_TOKEN"
    assert oauth_calls == 1

    # T-32B Insights + comments -> D-67 Retention_Lessons_Ledger + R-06 Viral Opportunity
    telemetry, d67 = publisher.collect_t32b_and_update_d67(
        episode_id="EP_IG_03",
        program_id="PROG_01",
        media_id="ig_live_999",
        reel_duration_sec=40.0,
        baseline_share_save_rate=0.03,
    )
    assert telemetry.views == 10000
    assert telemetry.hold_rate_3s == pytest.approx(0.80)  # 1 - 20% skip rate
    assert telemetry.avg_watch_time_sec == pytest.approx(42.0)  # 42000 ms -> 42.0s
    assert telemetry.rewatch_ratio == pytest.approx(1.05)
    assert telemetry.share_save_rate == pytest.approx(0.08)  # (450+350)/10000 > 2x 0.03
    assert telemetry.viral_opportunity_r06 is True

    assert d67.artifact_id == "D-67"
    assert len(d67.audience_question_seeds) == 2
    assert (tmp_path / "jobs" / "EP_IG_03" / "d67_retention_lessons_ledger.json").is_file()

    ep_row = db.get_episode("EP_IG_03")
    assert ep_row is not None
    assert ep_row["hold_rate_3s"] == pytest.approx(0.80)
    d67_gov = db.list_governance_records("EP_IG_03", artifact_class="D-67")
    assert len(d67_gov) == 1
    g06_gov = db.list_governance_records("EP_IG_03", artifact_class="G-06")
    assert len(g06_gov) == 1
    assert g06_gov[0]["artifact_id"] == "R-06"
    client.close()
    db.close()


# ===========================================================================
# 5. FastAPI (127.0.0.1) + UI Web HITL (M-05) + Webhooks + Media Range/Traversal
# ===========================================================================


@pytest.mark.unit
def test_fastapi_refuses_non_loopback_bind_without_debug_override(tmp_path: Path) -> None:
    from src.api.app import APISettings, create_app, validate_bind_host

    with pytest.raises(ValueError, match="127.0.0.1"):
        validate_bind_host("0.0.0.0", allow_external_debug=False)

    with pytest.raises(ValueError, match="127.0.0.1"):
        create_app(
            settings=APISettings(
                api_host="0.0.0.0",
                api_allow_external_bind_debug=False,
                sqlite_db_path=str(tmp_path / "blocked.db"),
                jobs_base_dir=str(tmp_path / "jobs"),
                inputs_base_dir=str(tmp_path / "inputs"),
            )
        )

    assert validate_bind_host("0.0.0.0", allow_external_debug=True) == "0.0.0.0"


@pytest.mark.integration
def test_fastapi_e2e_flow_dropzone_hitl_ui_timecode_g02_and_webhooks(tmp_path: Path) -> None:
    import hashlib as _hashlib
    import hmac
    import json

    from fastapi.testclient import TestClient

    from src.api.app import APISettings, create_app
    from src.domain import (
        BeatComponent,
        GateDecision,
        PacingMode,
    )
    from src.engines.instagram_publisher import OfflineDryRunPublisher
    from src.notifications import InMemoryNotifier
    from src.orchestrator import (
        AudioMixOutput,
        MasteringOutput,
        OrchestratorDependencies,
        QAEvaluation,
        ScreenwriterOutput,
        ShadowCriticVerdict,
        ShotState,
        StoryboardOutput,
        build_default_handover_pack,
    )
    from src.providers.flow_dropzone import FlowDropzoneAdapter
    from src.validators import (
        MANDATORY_VIDEO_PROMPT_SUFFIX,
        BoundingBox,
        CaptionBlockSpec,
        SocialAudioInput,
        VideoSafeZoneInput,
    )
    from tests.test_domain import _build_valid_blueprint, _build_valid_canon

    class _StubScreenwriter:
        def generate(self, env: Any, *, attempt: int) -> ScreenwriterOutput:
            ep_id = env.episode_input.episode_id
            return ScreenwriterOutput(
                canon_ledger=_build_valid_canon(),
                retention_blueprint=_build_valid_blueprint(
                    ending=env.episode_input.ending_strategy
                ),
                fountain_script=f"INT. COZINHA - DIA (attempt {attempt} for {ep_id})\nFogo alto.",
                has_real_conflict=True,
                cost_usd=0.04,
            )

    class _StubCritic:
        def evaluate_gate(self, env: Any, *, gate_id: str) -> ShadowCriticVerdict:
            return ShadowCriticVerdict(
                decision=GateDecision.APROVADO,
                rationale=f"Shadow Critic aprovou {gate_id}.",
                cost_usd=0.01,
            )

    class _StubVisualDirector:
        def plan_storyboard(self, env: Any) -> StoryboardOutput:
            ep_id = env.episode_input.episode_id
            shots = [
                ShotState(
                    shot_id="S01",
                    beat_id="B01",
                    component=BeatComponent.HOOK,
                    pacing_mode=PacingMode.HIGH_ENERGY,
                    prompt=(
                        f"3D stylized chef slicing herbs on kitchen counter; "
                        f"{MANDATORY_VIDEO_PROMPT_SUFFIX}"
                    ),
                    reference_uris=[],
                    idempotency_key=build_idempotency_key(ep_id, "S01", "M4", 1),
                    duration_sec=3.0,
                    is_hero_shot=True,
                ),
                ShotState(
                    shot_id="S02",
                    beat_id="B05",
                    component=BeatComponent.PAYOFF,
                    pacing_mode=PacingMode.BREATHING_ROOM,
                    prompt=(
                        f"3D stylized glossy sauce glazing the hero dish on table; "
                        f"{MANDATORY_VIDEO_PROMPT_SUFFIX}"
                    ),
                    reference_uris=[],
                    idempotency_key=build_idempotency_key(ep_id, "S02", "M4", 1),
                    duration_sec=4.0,
                    is_hero_shot=True,
                ),
            ]
            return StoryboardOutput(shots=shots, cost_usd=0.02)

    class _StubQA:
        def evaluate_shot(self, shot: Any, env: Any) -> QAEvaluation:
            del shot, env
            return QAEvaluation(score=0.95, cost_usd=0.01)

    class _StubAudio:
        def produce_and_mix(self, env: Any) -> AudioMixOutput:
            ep_id = env.episode_input.episode_id
            return AudioMixOutput(
                voice_track_uri=f"{tmp_path}/jobs/{ep_id}/voice.wav",
                mixed_audio_uri=f"{tmp_path}/jobs/{ep_id}/mix.wav",
                audio_metrics=SocialAudioInput(
                    target_artifact=f"{ep_id}:mix.wav",
                    integrated_lufs=-14.0,
                    true_peak_dbtp=-1.2,
                    tail_silence_ms=60.0,
                    ending_strategy=env.episode_input.ending_strategy,
                    mono_vocal_correlation=0.95,
                ),
                cost_usd=0.05,
            )

    class _StubMastering:
        def master_episode(self, env: Any) -> MasteringOutput:
            ep_id = env.episode_input.episode_id
            master_dir = tmp_path / "jobs" / ep_id / "master"
            master_dir.mkdir(parents=True, exist_ok=True)
            mp4 = master_dir / "master_1080x1920.mp4"
            mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42FINAL_MASTER_STREAM_BYTES" * 20)
            sha = compute_file_sha256(mp4)
            return MasteringOutput(
                master_video_uri=str(mp4),
                master_video_sha256=sha,
                safe_zone_metrics=VideoSafeZoneInput(
                    target_artifact=str(mp4),
                    width=1080,
                    height=1920,
                    codec="h264",
                    pix_fmt="yuv420p",
                    fps=30.0,
                    faststart=True,
                    caption_blocks=[
                        CaptionBlockSpec(
                            block_id="C1",
                            text="Fogo alto agora",
                            box=BoundingBox(x=160, y=1180, width=760, height=180),
                            contrast_ratio=7.5,
                        )
                    ],
                ),
                handover_pack=build_default_handover_pack(
                    episode_id=ep_id,
                    master_video_uri=str(mp4),
                    master_sha256=sha,
                    audio_license_ref="G-05#LIC-AUDIO",
                    config_fingerprint=env.config_fingerprint,
                ),
                cost_usd=0.0,
            )

    db_path = tmp_path / "api_test.db"
    jobs_dir = tmp_path / "jobs"
    inputs_dir = tmp_path / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    source_txt = inputs_dir / "cap01.txt"
    source_txt.write_text("Capítulo 1: O segredo do molho na cozinha.", encoding="utf-8")

    db = OrchestratorDB(db_path)
    finops = FinOpsEngine(db)
    deps = OrchestratorDependencies(
        db=db,
        finops=finops,
        media_provider=FlowDropzoneAdapter(jobs_base_dir=jobs_dir),
        publisher=OfflineDryRunPublisher(),
        audio_engine=_StubAudio(),
        mastering_engine=_StubMastering(),
        screenwriter=_StubScreenwriter(),
        critic=_StubCritic(),
        visual_director=_StubVisualDirector(),
        qa_guardian=_StubQA(),
        notifier=InMemoryNotifier(),
    )

    api_settings = APISettings(
        api_host="127.0.0.1",
        api_port=8000,
        sqlite_db_path=str(db_path),
        jobs_base_dir=str(jobs_dir),
        inputs_base_dir=str(inputs_dir),
        telegram_webhook_secret="tg_secret_123",
        whatsapp_webhook_secret="wa_secret_456",
    )
    app = create_app(settings=api_settings, deps=deps)

    with TestClient(app) as client:
        # 1. Healthcheck
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["journal_mode"] == "wal"

        # 2. Create flow_dropzone episode -> pauses at M2 (T-04/G-01-R1)
        created = client.post(
            "/episodes",
            json={
                "program_id": "PROG_CULINARIA",
                "episode_id": "EP_API_01",
                "source_text_path": str(source_txt),
                "media_provider": "flow_dropzone",
                "ending_strategy": "SERIAL_CLIFFHANGER",
            },
        )
        assert created.status_code == 201
        ep_data = created.json()
        assert ep_data["episode_id"] == "EP_API_01"
        assert ep_data["current_stage"] == "M2"
        assert ep_data["status"] == "WAITING_HITL"
        assert ep_data["pending_hitl"][0]["gate_id"] == "T-04/G-01-R1"

        # 3. List & inspect episode
        listed = client.get("/episodes")
        assert listed.status_code == 200
        assert len(listed.json()["episodes"]) == 1

        detail = client.get("/episodes/EP_API_01")
        assert detail.status_code == 200
        assert detail.json()["finops"]["spent_usd"] > 0.0

        # 4. UI Web HITL (M-05) renders video tag, D-53B beats, Shadow Critic, FinOps & buttons
        ui_resp = client.get("/ui/episodes/EP_API_01")
        assert ui_resp.status_code == 200
        html = ui_resp.text
        assert "<video" in html
        assert "Shadow Critic" in html
        assert "FinOps" in html
        assert "HOOK" in html
        assert "PAYOFF" in html
        assert "Aprovar" in html
        assert "Revisar" in html
        assert "Abortar" in html

        # 5. Revise via gate decision endpoint with timecode G-02 note -> stays at M2 (round 2)
        rev_resp = client.post(
            "/episodes/EP_API_01/gates/T-04/G-01-R1/decision",
            json={
                "decision": "REVISE",
                "approver": "#03_EP",
                "notes": [
                    {
                        "shot_or_asset_id": "B01",
                        "timecode_or_frame": "00:01.800",
                        "severity": "CRITICA",
                        "note": "Cortar 0.4s iniciais para impacto imediato no Frame 0.",
                    }
                ],
            },
        )
        assert rev_resp.status_code == 200
        rev_json = rev_resp.json()
        assert rev_json["current_stage"] == "M2"
        assert rev_json["status"] == "WAITING_HITL"
        g02_list = rev_json["governance"]["G-02"]
        assert len(g02_list) == 1
        assert "00:01.800" in json.dumps(g02_list)

        # 6. Telegram webhook: reject invalid secret (401), then approve M2 with valid secret
        bad_tg = client.post(
            "/webhooks/telegram",
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong_secret"},
            json={
                "update_id": 1,
                "callback_query": {
                    "id": "cb1",
                    "from": {"id": 3, "username": "ep03"},
                    "data": "hitl:EP_API_01:T-04/G-01-R1:APPROVE",
                },
            },
        )
        assert bad_tg.status_code == 401

        ok_tg = client.post(
            "/webhooks/telegram",
            headers={"X-Telegram-Bot-Api-Secret-Token": "tg_secret_123"},
            json={
                "update_id": 2,
                "callback_query": {
                    "id": "cb2",
                    "from": {"id": 3, "username": "ep03"},
                    "data": "hitl:EP_API_01:T-04/G-01-R1:APPROVE",
                },
            },
        )
        assert ok_tg.status_code == 200
        assert ok_tg.json()["status"] == "accepted"
        after_tg = client.get("/episodes/EP_API_01").json()
        # Episode advances from M2 to M3 and pauses waiting for keyframes in inbox_flow/
        assert after_tg["current_stage"] == "M3"
        assert after_tg["status"] == "WAITING_DROPZONE"

        # 7. Deposit keyframes in inbox_flow/ and call /dropzone/ingest -> pauses at T-06/G-01-R2
        inbox = jobs_dir / "EP_API_01" / "inbox_flow"
        inbox.mkdir(parents=True, exist_ok=True)
        (inbox / "S01_keyframe.png").write_bytes(b"\x89PNG\r\n\x1a\nS01_KF")
        (inbox / "S02_keyframe.png").write_bytes(b"\x89PNG\r\n\x1a\nS02_KF")

        ing_kf = client.post("/episodes/EP_API_01/dropzone/ingest")
        assert ing_kf.status_code == 200
        assert ing_kf.json()["current_stage"] == "M3"
        assert ing_kf.json()["status"] == "WAITING_HITL"
        assert ing_kf.json()["pending_hitl"][0]["gate_id"] == "T-06/G-01-R2"

        # 8. Approve T-06/G-01-R2 via WhatsApp webhook with HMAC-SHA256 -> pauses at M4 dropzone
        wa_body = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "W1",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "messages": [
                                    {
                                        "from": "5511999999999",
                                        "id": "m1",
                                        "type": "interactive",
                                        "interactive": {
                                            "type": "button_reply",
                                            "button_reply": {
                                                "id": "hitl:EP_API_01:T-06/G-01-R2:APPROVE",
                                                "title": "Aprovar",
                                            },
                                        },
                                    }
                                ]
                            },
                        }
                    ],
                }
            ],
        }
        wa_raw = json.dumps(wa_body).encode("utf-8")
        wa_sig = "sha256=" + hmac.new(b"wa_secret_456", wa_raw, _hashlib.sha256).hexdigest()
        ok_wa = client.post(
            "/webhooks/whatsapp",
            content=wa_raw,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": wa_sig},
        )
        assert ok_wa.status_code == 200
        assert ok_wa.json()["status"] == "accepted"
        after_wa = client.get("/episodes/EP_API_01").json()
        assert after_wa["current_stage"] == "M4"
        assert after_wa["status"] == "WAITING_DROPZONE"

        # 9. Deposit MP4 clips in inbox_flow/, ingest -> runs M5 + M6 + M7 -> pauses at T-31
        (inbox / "S01.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42S01_CLIP")
        (inbox / "S02.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42S02_CLIP")
        ing_vid = client.post("/episodes/EP_API_01/dropzone/ingest")
        assert ing_vid.status_code == 200
        assert ing_vid.json()["current_stage"] == "M7"
        assert ing_vid.json()["status"] == "WAITING_HITL"
        assert ing_vid.json()["pending_hitl"][0]["gate_id"] == "T-31/Master_Release"

        # 10. Final approval at T-31 -> completes M8!
        rel_resp = client.post(
            "/episodes/EP_API_01/gates/T-31/Master_Release/decision",
            json={"decision": "APPROVE", "approver": "#03_EP"},
        )
        assert rel_resp.status_code == 200
        assert rel_resp.json()["status"] == "COMPLETED"
        assert rel_resp.json()["published_media_id"].startswith("dryrun_ig_")

    db.close()


@pytest.mark.unit
def test_fastapi_media_endpoint_blocks_path_traversal_and_supports_validated_range(
    tmp_path: Path,
) -> None:
    from fastapi.testclient import TestClient

    from src.api.app import APISettings, create_app

    db_path = tmp_path / "media_sec.db"
    jobs_dir = tmp_path / "jobs"
    secret_outside = tmp_path / "secret_outside.txt"
    secret_outside.write_text("TOP_SECRET_DO_NOT_LEAK", encoding="utf-8")

    ep_master_dir = jobs_dir / "EP_SEC_01" / "master"
    ep_master_dir.mkdir(parents=True, exist_ok=True)
    mp4_content = bytes(range(256)) * 4  # 1024 deterministic bytes
    (ep_master_dir / "preview.mp4").write_bytes(mp4_content)

    app = create_app(
        settings=APISettings(
            api_host="127.0.0.1",
            sqlite_db_path=str(db_path),
            jobs_base_dir=str(jobs_dir),
            inputs_base_dir=str(tmp_path / "inputs"),
        )
    )
    app.state.db.register_or_activate_episode(
        episode_id="EP_SEC_01",
        program_id="PROG_SEC",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.FLOW_DROPZONE,
    )

    with TestClient(app) as client:
        # 1. Path traversal attempts must be rejected (400/403) and never leak secret_outside.txt
        for malicious in (
            "%2e%2e%2f%2e%2e%2fsecret_outside.txt",
            "..%2F..%2Fsecret_outside.txt",
            "master/../../secret_outside.txt",
            "%2e%2e/secret_outside.txt",
        ):
            trav = client.get(f"/episodes/EP_SEC_01/media/{malicious}")
            assert trav.status_code in {400, 403, 404}
            assert "TOP_SECRET_DO_NOT_LEAK" not in trav.text

        # 2. Full file download (200 OK + Accept-Ranges: bytes)
        full = client.get("/episodes/EP_SEC_01/media/preview.mp4")
        assert full.status_code == 200
        assert full.headers.get("accept-ranges") == "bytes"
        assert full.content == mp4_content

        # 3. Valid Range request for <video> scrubbing -> 206 Partial Content
        partial = client.get(
            "/episodes/EP_SEC_01/media/preview.mp4",
            headers={"Range": "bytes=10-109"},
        )
        assert partial.status_code == 206
        assert partial.headers["content-range"] == f"bytes 10-109/{len(mp4_content)}"
        assert partial.headers["content-length"] == "100"
        assert partial.content == mp4_content[10:110]

        # Open-ended Range (bytes=1000-)
        tail = client.get(
            "/episodes/EP_SEC_01/media/preview.mp4",
            headers={"Range": "bytes=1000-"},
        )
        assert tail.status_code == 206
        assert tail.headers["content-range"] == f"bytes 1000-1023/{len(mp4_content)}"
        assert tail.content == mp4_content[1000:]

        # 4. Malformed or out-of-bounds Range headers -> 416 Range Not Satisfiable
        for bad_range in (
            "items=0-50",
            "bytes=abc-def",
            "bytes=500-100",
            "bytes=5000-6000",
            "bytes=-",
        ):
            bad_resp = client.get(
                "/episodes/EP_SEC_01/media/preview.mp4",
                headers={"Range": bad_range},
            )
            assert bad_resp.status_code == 416
            assert bad_resp.headers["content-range"] == f"bytes */{len(mp4_content)}"


@pytest.mark.integration
def test_fastapi_html_form_submission_and_default_provider_wiring(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient

    from src.api.app import APISettings, build_default_dependencies, create_app
    from src.domain import GateDecision
    from src.engines.instagram_publisher import InstagramResumablePublisher, OfflineDryRunPublisher
    from src.notifications import CompositeNotifier, InMemoryNotifier
    from src.orchestrator import (
        OrchestratorDependencies,
        ScreenwriterOutput,
        ShadowCriticVerdict,
    )
    from src.providers import RoutingMediaProviderAdapter
    from tests.test_domain import _build_valid_blueprint, _build_valid_canon

    # 1. Verify build_default_dependencies wires RoutingMediaProviderAdapter, CompositeNotifier,
    #    and InstagramResumablePublisher when IG credentials exist in env
    monkeypatch.setenv("INSTAGRAM_IG_USER_ID", "178414999")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", "IG_ENV_TOKEN")
    monkeypatch.setenv("FLOW_MCP_SECONDARY_ACCOUNT_CONFIRMED", "false")

    wired_settings = APISettings(
        api_host="127.0.0.1",
        sqlite_db_path=str(tmp_path / "wired.db"),
        jobs_base_dir=str(tmp_path / "wired_jobs"),
        inputs_base_dir=str(tmp_path / "wired_inputs"),
    )
    wired_deps = build_default_dependencies(wired_settings)
    assert isinstance(wired_deps.media_provider, RoutingMediaProviderAdapter)
    assert isinstance(wired_deps.notifier, CompositeNotifier)
    assert isinstance(wired_deps.publisher, InstagramResumablePublisher)
    wired_deps.db.close()

    # 2. Verify POST /episodes blocks flow_mcp_bridge (HTTP 403) when secondary account unconfirmed,
    #    and HTML <form> URL-encoded submission on /gates/.../decision records G-02 + aborts (303)
    class _StubSW:
        def generate(self, env: Any, *, attempt: int) -> ScreenwriterOutput:
            del attempt
            return ScreenwriterOutput(
                canon_ledger=_build_valid_canon(),
                retention_blueprint=_build_valid_blueprint(
                    ending=env.episode_input.ending_strategy
                ),
                fountain_script="INT. COZINHA - DIA\nConflito.",
                has_real_conflict=True,
                cost_usd=0.02,
            )

    class _StubCrit:
        def evaluate_gate(self, env: Any, *, gate_id: str) -> ShadowCriticVerdict:
            del env, gate_id
            return ShadowCriticVerdict(
                decision=GateDecision.APROVADO,
                rationale="Aprovado pelo Shadow Critic.",
                cost_usd=0.01,
            )

    db = OrchestratorDB(tmp_path / "form.db")
    finops = FinOpsEngine(db)
    router = RoutingMediaProviderAdapter(
        db=db,
        finops=finops,
        jobs_base_dir=tmp_path / "jobs",
    )
    deps = OrchestratorDependencies(
        db=db,
        finops=finops,
        media_provider=router,
        publisher=OfflineDryRunPublisher(),
        screenwriter=_StubSW(),
        critic=_StubCrit(),
        notifier=InMemoryNotifier(),
    )
    app = create_app(
        settings=APISettings(
            api_host="127.0.0.1",
            sqlite_db_path=str(tmp_path / "form.db"),
            jobs_base_dir=str(tmp_path / "jobs"),
            inputs_base_dir=str(tmp_path / "inputs"),
        ),
        deps=deps,
    )

    with TestClient(app) as client:
        blocked_mcp = client.post(
            "/episodes",
            json={
                "program_id": "PROG_01",
                "episode_id": "EP_MCP_BLOCKED",
                "source_text": "Trecho original D-00A.",
                "media_provider": "flow_mcp_bridge",
            },
        )
        assert blocked_mcp.status_code == 403

        created = client.post(
            "/episodes",
            json={
                "program_id": "PROG_01",
                "episode_id": "EP_FORM_01",
                "source_text": "Trecho original D-00A para teste de formulario HTML M-05.",
                "media_provider": "flow_dropzone",
            },
        )
        assert created.status_code == 201
        assert created.json()["status"] == "WAITING_HITL"

        form_post = client.post(
            "/episodes/EP_FORM_01/gates/T-04/G-01-R1/decision",
            content=(
                "decision=ABORT&shot_or_asset_id=B01&timecode_or_frame=00%3A02.100"
                "&severity=CRITICA&note=Abortar+episodio+via+form+M-05"
            ),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            follow_redirects=False,
        )
        assert form_post.status_code == 303
        assert form_post.headers["location"] == "/ui/episodes/EP_FORM_01"

        after = client.get("/episodes/EP_FORM_01").json()
        assert after["status"] == "KILLED"
        assert len(after["governance"]["G-02"]) == 1

    db.close()


# ===========================================================================
# 6. Auditoria de Produção Pré-Tag v0.1.0-mvp (Handshake, Dedup, XSS, FinOps 1x)
# ===========================================================================


@pytest.mark.unit
def test_whatsapp_get_handshake_and_webhook_deduplication_with_background_tasks(
    tmp_path: Path,
) -> None:
    import hashlib as _hashlib
    import hmac
    import json

    from fastapi.testclient import TestClient

    from src.api.app import APISettings, create_app
    from src.domain import GateDecision
    from src.engines.instagram_publisher import OfflineDryRunPublisher
    from src.notifications import InMemoryNotifier
    from src.orchestrator import (
        OrchestratorDependencies,
        ScreenwriterOutput,
        ShadowCriticVerdict,
    )
    from src.providers.flow_dropzone import FlowDropzoneAdapter
    from tests.test_domain import _build_valid_blueprint, _build_valid_canon

    class _StubSW:
        def generate(self, env: Any, *, attempt: int) -> ScreenwriterOutput:
            del attempt
            return ScreenwriterOutput(
                canon_ledger=_build_valid_canon(),
                retention_blueprint=_build_valid_blueprint(
                    ending=env.episode_input.ending_strategy
                ),
                fountain_script="INT. COZINHA - DIA\nConflito.",
                has_real_conflict=True,
                cost_usd=0.02,
            )

    class _StubCrit:
        def evaluate_gate(self, env: Any, *, gate_id: str) -> ShadowCriticVerdict:
            del env, gate_id
            return ShadowCriticVerdict(
                decision=GateDecision.APROVADO,
                rationale="Aprovado pelo Shadow Critic.",
                cost_usd=0.01,
            )

    db_path = tmp_path / "webhook_prod.db"
    jobs_dir = tmp_path / "jobs"
    db = OrchestratorDB(db_path)
    finops = FinOpsEngine(db)
    deps = OrchestratorDependencies(
        db=db,
        finops=finops,
        media_provider=FlowDropzoneAdapter(jobs_base_dir=jobs_dir),
        publisher=OfflineDryRunPublisher(),
        screenwriter=_StubSW(),
        critic=_StubCrit(),
        notifier=InMemoryNotifier(),
    )
    app = create_app(
        settings=APISettings(
            api_host="127.0.0.1",
            sqlite_db_path=str(db_path),
            jobs_base_dir=str(jobs_dir),
            inputs_base_dir=str(tmp_path / "inputs"),
            telegram_webhook_secret="tg_sec",
            whatsapp_webhook_secret="wa_sec",
            whatsapp_verify_token="meta_verify_token_xyz",
        ),
        deps=deps,
    )

    resume_calls: list[tuple[str, dict[str, Any]]] = []
    orig_resume = app.state.orchestrator.resume_episode

    def _spy_resume(ep_id: str, payload: dict[str, Any] | None = None) -> Any:
        resume_calls.append((ep_id, dict(payload or {})))
        return orig_resume(ep_id, payload)

    app.state.orchestrator.resume_episode = _spy_resume

    with TestClient(app) as client:
        # 1. Meta GET /webhooks/whatsapp handshake
        bad_token = client.get(
            "/webhooks/whatsapp",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "wrong_token",
                "hub.challenge": "99887766",
            },
        )
        assert bad_token.status_code == 403

        bad_mode = client.get(
            "/webhooks/whatsapp",
            params={
                "hub.mode": "unsubscribe",
                "hub.verify_token": "meta_verify_token_xyz",
                "hub.challenge": "99887766",
            },
        )
        assert bad_mode.status_code == 403

        ok_handshake = client.get(
            "/webhooks/whatsapp",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "meta_verify_token_xyz",
                "hub.challenge": "99887766",
            },
        )
        assert ok_handshake.status_code == 200
        assert ok_handshake.text == "99887766"
        assert ok_handshake.headers["content-type"].startswith("text/plain")

        # 2. Open episode paused at M2
        created = client.post(
            "/episodes",
            json={
                "program_id": "PROG_01",
                "episode_id": "EP_DEDUP_01",
                "source_text": "Trecho para teste de deduplicacao de webhook.",
                "media_provider": "flow_dropzone",
            },
        )
        assert created.status_code == 201

        # 3. Telegram POST: first delivery accepted & runs via BackgroundTasks; duplicate ignored
        tg_body = {
            "update_id": 100,
            "callback_query": {
                "id": "cbq_dup_001",
                "from": {"id": 3, "username": "ep03"},
                "data": "hitl:EP_DEDUP_01:T-04/G-01-R1:REVISE",
            },
        }
        tg_first = client.post(
            "/webhooks/telegram",
            headers={"X-Telegram-Bot-Api-Secret-Token": "tg_sec"},
            json=tg_body,
        )
        assert tg_first.status_code == 200
        assert tg_first.json()["status"] == "accepted"
        assert len(resume_calls) == 1

        tg_dup = client.post(
            "/webhooks/telegram",
            headers={"X-Telegram-Bot-Api-Secret-Token": "tg_sec"},
            json=tg_body,
        )
        assert tg_dup.status_code == 200
        assert tg_dup.json()["status"] == "duplicate_ignored"
        assert len(resume_calls) == 1

        # 4. WhatsApp POST: first delivery accepted; duplicate message.id ignored
        wa_body = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "W1",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "messages": [
                                    {
                                        "from": "5511999999999",
                                        "id": "wamid_dup_001",
                                        "type": "interactive",
                                        "interactive": {
                                            "type": "button_reply",
                                            "button_reply": {
                                                "id": "hitl:EP_DEDUP_01:T-04/G-01-R1:ABORT",
                                                "title": "Abortar",
                                            },
                                        },
                                    }
                                ]
                            },
                        }
                    ],
                }
            ],
        }
        wa_raw = json.dumps(wa_body).encode("utf-8")
        wa_sig = "sha256=" + hmac.new(b"wa_sec", wa_raw, _hashlib.sha256).hexdigest()

        wa_first = client.post(
            "/webhooks/whatsapp",
            content=wa_raw,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": wa_sig},
        )
        assert wa_first.status_code == 200
        assert wa_first.json()["status"] == "accepted"
        assert len(resume_calls) == 2

        wa_dup = client.post(
            "/webhooks/whatsapp",
            content=wa_raw,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": wa_sig},
        )
        assert wa_dup.status_code == 200
        assert wa_dup.json()["status"] == "duplicate_ignored"
        assert len(resume_calls) == 2

    db.close()


@pytest.mark.unit
def test_hitl_ui_escapes_html_script_injection_in_all_dynamic_fields() -> None:
    from src.api.templates import render_episode_hitl_html

    xss = "<script>alert(1)</script>"
    summary: dict[str, Any] = {
        "episode_id": "EP_XSS_01",
        "program_id": f"PROG_{xss}",
        "status": "WAITING_HITL",
        "current_stage": "M2",
        "media_provider": "flow_dropzone",
        "preview_media_filename": f'evil"{xss}.mp4',
        "finops": {
            "spent_usd": 0.25,
            "spent_brl": 1.45,
            "budget_cap_usd": 2.50,
            "cpi": 1.0,
        },
        "pending_hitl": [
            {
                "gate_id": "T-04/G-01-R1",
                "summary": f"Resumo com {xss}",
                "shadow_verdict": "APROVADO",
                "shadow_rationale": f"Rationale malicioso {xss}",
            }
        ],
        "retention_blueprint": {
            "beats": [
                {
                    "beat_id": "B01",
                    "t_start_sec": 0.0,
                    "t_end_sec": 2.8,
                    "component": "HOOK",
                    "pacing_mode": "HIGH_ENERGY",
                    "spoken_line": f"Fala {xss}",
                    "visual_action": f"Ação {xss}",
                }
            ]
        },
        "governance": {
            "G-02": [
                {
                    "review_id": "G02-XSS-1",
                    "round_number": 1,
                    "items": [
                        {
                            "shot_or_asset_id": "S01",
                            "timecode_or_frame": "00:01.200",
                            "severity": "CRITICA",
                            "note": f"Nota G-02 com {xss}",
                        }
                    ],
                }
            ]
        },
    }

    rendered = render_episode_hitl_html(summary)
    assert "<script>alert(1)</script>" not in rendered
    escaped = "&lt;script&gt;alert(1)&lt;/script&gt;"
    assert rendered.count(escaped) >= 6
    assert "&quot;" in rendered


@pytest.mark.integration
def test_m4_integrated_with_gemini_api_adapter_records_finops_exactly_once(
    tmp_path: Path,
) -> None:
    from src.domain import BeatComponent, PacingMode
    from src.engines.instagram_publisher import OfflineDryRunPublisher
    from src.notifications import InMemoryNotifier
    from src.orchestrator import (
        EpisodeInput,
        OrchestratorDependencies,
        PipelineEnvelope,
        ShotState,
    )
    from src.orchestrator.nodes.m4_video_generation import run_m4_video_generation
    from src.orchestrator.state import envelope_to_state, state_to_envelope

    db = OrchestratorDB(tmp_path / "m4_finops_once.db")
    db.register_or_activate_episode(
        episode_id="EP_ONCE_01",
        program_id="PROG_01",
        execution_profile="PROFILE_REEL_VIRAL",
        media_provider=MediaProviderMode.GEMINI_API,
    )
    finops = FinOpsEngine(db)
    fp = _make_fp(MediaProviderMode.GEMINI_API)

    fake_client = _FakeGenAIClient(
        mp4_payload=b"\x00\x00\x00\x18ftypmp42INTEGRATED_M4_VIDEO",
        poll_statuses_by_id={"inter_001": ["completed"]},
    )
    adapter = GeminiApiAdapter(
        jobs_base_dir=tmp_path / "jobs",
        finops=finops,
        config_fingerprint=fp,
        media_settings=GeminiMediaSettings(
            gemini_video_resolution="720p",
            gemini_video_cost_per_sec_720p_usd=0.07,
            poll_interval_sec=0.0,
        ),
        client=fake_client,
    )
    deps = OrchestratorDependencies(
        db=db,
        finops=finops,
        media_provider=adapter,
        publisher=OfflineDryRunPublisher(),
        notifier=InMemoryNotifier(),
    )

    env = PipelineEnvelope(
        episode_input=EpisodeInput(
            program_id="PROG_01",
            episode_id="EP_ONCE_01",
            source_text_path="inputs/cap01.txt",
            media_provider=MediaProviderMode.GEMINI_API,
        ),
        current_stage="M4",
        job_status=JobStatus.RUNNING,
        config_fingerprint=fp,
        shots=[
            ShotState(
                shot_id="S01",
                beat_id="B01",
                component=BeatComponent.HOOK,
                pacing_mode=PacingMode.HIGH_ENERGY,
                prompt="Chef 3D estilizado cortando ervas frescas.",
                reference_uris=[],
                idempotency_key=build_idempotency_key("EP_ONCE_01", "S01", "M4", 1),
                duration_sec=5.0,
                is_hero_shot=True,
                keyframe_approved=True,
            )
        ],
    )

    out_state = run_m4_video_generation(deps, envelope_to_state(env))
    out_env = state_to_envelope(out_state)

    # 5s * US$ 0.07/s = US$ 0.35 recorded strictly ONCE (zero double billing)
    txs = db.list_finops_transactions("EP_ONCE_01")
    assert len(txs) == 1
    assert txs[0].shot_id == "S01"
    assert txs[0].cost_usd == pytest.approx(0.35)
    assert out_env.total_spent_usd == pytest.approx(0.35)
    assert out_env.shots[0].status is JobStatus.COMPLETED
    db.close()


def test_panel_live_status_endpoints_and_exporter(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from src.api.app import APISettings, create_app
    from src.api.live_status import export_panel_live_status
    from src.domain.enums import ExecutionProfile
    from src.engines.instagram_publisher import OfflineDryRunPublisher
    from src.notifications.hitl import InMemoryNotifier
    from src.orchestrator.graph import OrchestratorDependencies
    from src.providers.flow_dropzone import FlowDropzoneAdapter

    db_path = tmp_path / "live_panel.db"
    db = OrchestratorDB(db_path, max_wip=2)
    finops = FinOpsEngine(db)
    db.register_or_activate_episode(
        episode_id="EP_LIVE_01",
        program_id="PROG_01",
        execution_profile=ExecutionProfile.PROFILE_REEL_VIRAL.value,
        media_provider=MediaProviderMode.FLOW_DROPZONE,
    )
    db.update_episode_status(
        "EP_LIVE_01",
        status=JobStatus.WAITING_HITL,
        current_stage="M4",
    )
    finops.record_spend(
        episode_id="EP_LIVE_01",
        mode=MediaProviderMode.FLOW_DROPZONE,
        cost_usd=0.42,
        coq_category=CoQCategory.FIRST_PASS,
        provider="flow_dropzone",
        model_id="gemini-3.5-flash-lite",
        earned_progress_ratio=0.5,
    )

    deps = OrchestratorDependencies(
        db=db,
        finops=finops,
        media_provider=FlowDropzoneAdapter(jobs_base_dir=tmp_path / "jobs"),
        publisher=OfflineDryRunPublisher(),
        notifier=InMemoryNotifier(),
    )
    settings = APISettings(
        api_host="127.0.0.1",
        sqlite_db_path=str(db_path),
        jobs_base_dir=str(tmp_path / "jobs"),
        inputs_base_dir=str(tmp_path / "inputs"),
    )
    app = create_app(settings=settings, deps=deps)
    client = TestClient(app)

    resp = client.get("/api/live-status")
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "no-store"
    payload = resp.json()
    assert payload["source"] == "fastapi_live"
    assert payload["creation"]["current_node"] == "F4-4"
    assert payload["week1_total_spent_usd"] == pytest.approx(0.666)
    by_code = {p["code"]: p for p in payload["week1_probes"]}
    assert by_code["T5"]["status"] == "DEFERRED_OPEN"
    assert by_code["T6"]["status"] == "CALIBRATED"
    assert payload["operation"]["status"] == "WAITING_HITL"
    assert payload["operation"]["active_episode_id"] == "EP_LIVE_01"
    assert payload["operation"]["active_stage"] == "M4"
    assert payload["operation"]["active_node_id"] == "O-M4"
    assert payload["operation"]["spent_usd"] == pytest.approx(0.42)

    panel_json_resp = client.get("/painel/live_status.json")
    assert panel_json_resp.status_code == 200
    assert panel_json_resp.json()["operation"]["active_node_id"] == "O-M4"

    panel_html_resp = client.get("/painel/")
    assert panel_html_resp.status_code == 200
    assert "live-dialog" in panel_html_resp.text

    out_json = tmp_path / "exported_live_status.json"
    exported = export_panel_live_status(output_path=out_json, db=db, finops=finops)
    assert out_json.is_file()
    assert exported.operation.active_node_id == "O-M4"
    db.close()

