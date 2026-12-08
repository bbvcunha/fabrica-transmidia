"""`FlowDropzoneAdapter`: outbox `shot_manifest.json` e ingestão SHA-256 de `inbox_flow/`."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.domain.enums import JobStatus, MediaProviderMode
from src.providers.base import (
    ConversationalEditRequest,
    KeyframeRequest,
    MediaArtifactResult,
    MediaProviderAdapter,
    VideoShotRequest,
    compute_file_sha256,
)


class FlowDropzoneAdapter(MediaProviderAdapter):
    """Provedor `flow_dropzone` (US$ 0 incremental de vídeo usando créditos Google AI Pro).

    - Escreve `jobs/<episode_id>/outbox_flow/shot_manifest.json` e estrutura por plano
      `jobs/<episode_id>/outbox_flow/shots/<shot_id>/` (com `prompt.txt` e cópias/links das
      referências existentes em disco).
    - Cria a pasta `jobs/<episode_id>/inbox_flow/` aguardando os arquivos depositados por `#03`.
    - Quando o arquivo correspondente (`<shot_id>_keyframe.png` ou `<shot_id>.mp4`) já está
      presente em `inbox_flow/`, valida integridade não-vazia + `SHA-256` (inclusive contra
      `<arquivo>.sha256` opcional) e retorna `JobStatus.COMPLETED`.
    - Caso contrário, retorna `JobStatus.WAITING_DROPZONE` para pausar o grafo no LangGraph.
    """

    def __init__(self, jobs_base_dir: str | Path = "./jobs") -> None:
        self.jobs_base_dir = Path(jobs_base_dir)

    @property
    def mode(self) -> MediaProviderMode:
        return MediaProviderMode.FLOW_DROPZONE

    def episode_outbox_dir(self, episode_id: str) -> Path:
        """Retorna `jobs/<episode_id>/outbox_flow`."""
        return self.jobs_base_dir / episode_id / "outbox_flow"

    def episode_inbox_dir(self, episode_id: str) -> Path:
        """Retorna `jobs/<episode_id>/inbox_flow`."""
        return self.jobs_base_dir / episode_id / "inbox_flow"

    def manifest_path(self, episode_id: str) -> Path:
        """Retorna caminho de `jobs/<episode_id>/outbox_flow/shot_manifest.json`."""
        return self.episode_outbox_dir(episode_id) / "shot_manifest.json"

    def prepare_batch_manifest(
        self,
        episode_id: str,
        requests: list[VideoShotRequest],
    ) -> Path:
        """Gera `shot_manifest.json` e pastas de referências para todos os planos de `M4`."""
        outbox = self.episode_outbox_dir(episode_id)
        inbox = self.episode_inbox_dir(episode_id)
        outbox.mkdir(parents=True, exist_ok=True)
        inbox.mkdir(parents=True, exist_ok=True)

        entries: list[dict[str, Any]] = []
        for req in requests:
            staged_refs = self._stage_shot_folder(
                episode_id=episode_id,
                shot_id=req.shot_id,
                prompt=req.prompt,
                reference_uris=self._merge_refs(req.keyframe_uri, req.reference_uris),
            )
            entries.append(
                {
                    "shot_id": req.shot_id,
                    "idempotency_key": req.idempotency_key,
                    "duration_sec": req.duration_sec,
                    "prompt": req.prompt,
                    "keyframe_uri": req.keyframe_uri,
                    "reference_uris": req.reference_uris,
                    "staged_references": staged_refs,
                    "expected_inbox_filename": f"{req.shot_id}.mp4",
                }
            )

        manifest = {
            "episode_id": episode_id,
            "provider": self.mode.value,
            "generated_at": datetime.now(tz=UTC).isoformat(),
            "inbox_dir": str(inbox),
            "shots": entries,
        }
        target = self.manifest_path(episode_id)
        target.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        return target

    def generate_keyframe(self, request: KeyframeRequest) -> MediaArtifactResult:
        """Verifica `inbox_flow/<shot_id>_keyframe.*` ou prepara outbox/placeholder."""
        outbox = self.episode_outbox_dir(request.episode_id)
        inbox = self.episode_inbox_dir(request.episode_id)
        outbox.mkdir(parents=True, exist_ok=True)
        inbox.mkdir(parents=True, exist_ok=True)

        self._stage_shot_folder(
            episode_id=request.episode_id,
            shot_id=request.shot_id,
            prompt=request.prompt,
            reference_uris=request.reference_uris,
            filename_prefix="keyframe_",
        )

        inbox_file = self._find_inbox_asset(
            inbox,
            candidates=(
                f"{request.shot_id}_keyframe.png",
                f"{request.shot_id}_keyframe.jpg",
                f"{request.shot_id}_keyframe.webp",
            ),
        )
        if inbox_file is not None:
            sha = self._verify_inbox_file(inbox_file)
            return MediaArtifactResult(
                status=JobStatus.COMPLETED,
                asset_path=str(inbox_file),
                asset_sha256=sha,
                remote_job_id=f"dropzone:kf:{request.episode_id}:{request.shot_id}",
                cost_usd=0.0,
                model_id="google-flow-still-0cr",
            )

        self._upsert_manifest_entry(
            episode_id=request.episode_id,
            entry={
                "shot_id": request.shot_id,
                "kind": "keyframe",
                "idempotency_key": request.idempotency_key,
                "prompt": request.prompt,
                "reference_uris": request.reference_uris,
                "expected_inbox_filename": f"{request.shot_id}_keyframe.png",
            },
        )
        return MediaArtifactResult(
            status=JobStatus.WAITING_DROPZONE,
            asset_path=None,
            asset_sha256=None,
            remote_job_id=f"dropzone:kf:{request.episode_id}:{request.shot_id}",
            cost_usd=0.0,
            model_id="google-flow-still-0cr",
        )

    def generate_video(self, request: VideoShotRequest) -> MediaArtifactResult:
        """Ingere `inbox_flow/<shot_id>.mp4` validando SHA-256 ou prepara `outbox_flow/` e pausa."""
        outbox = self.episode_outbox_dir(request.episode_id)
        inbox = self.episode_inbox_dir(request.episode_id)
        outbox.mkdir(parents=True, exist_ok=True)
        inbox.mkdir(parents=True, exist_ok=True)

        all_refs = self._merge_refs(request.keyframe_uri, request.reference_uris)
        staged = self._stage_shot_folder(
            episode_id=request.episode_id,
            shot_id=request.shot_id,
            prompt=request.prompt,
            reference_uris=all_refs,
        )
        self._upsert_manifest_entry(
            episode_id=request.episode_id,
            entry={
                "shot_id": request.shot_id,
                "kind": "video",
                "idempotency_key": request.idempotency_key,
                "duration_sec": request.duration_sec,
                "prompt": request.prompt,
                "keyframe_uri": request.keyframe_uri,
                "reference_uris": request.reference_uris,
                "staged_references": staged,
                "expected_inbox_filename": f"{request.shot_id}.mp4",
            },
        )

        inbox_file = self._find_inbox_asset(
            inbox,
            candidates=(f"{request.shot_id}.mp4", f"{request.shot_id}.mov"),
        )
        if inbox_file is not None:
            sha = self._verify_inbox_file(inbox_file)
            return MediaArtifactResult(
                status=JobStatus.COMPLETED,
                asset_path=str(inbox_file),
                asset_sha256=sha,
                remote_job_id=f"dropzone:vid:{request.episode_id}:{request.shot_id}",
                cost_usd=0.0,
                model_id="google-flow-video-pro",
            )

        return MediaArtifactResult(
            status=JobStatus.WAITING_DROPZONE,
            asset_path=None,
            asset_sha256=None,
            remote_job_id=f"dropzone:vid:{request.episode_id}:{request.shot_id}",
            cost_usd=0.0,
            model_id="google-flow-video-pro",
        )

    def reconcile_job(
        self,
        *,
        episode_id: str,
        shot_id: str,
        idempotency_key: str,
        remote_job_id: str | None,
    ) -> MediaArtifactResult:
        """Reconcilia estado verificando se o arquivo já foi depositado em `inbox_flow/`."""
        del idempotency_key
        inbox = self.episode_inbox_dir(episode_id)
        is_keyframe = remote_job_id is not None and ":kf:" in remote_job_id
        candidates = (
            (f"{shot_id}_keyframe.png", f"{shot_id}_keyframe.jpg", f"{shot_id}_keyframe.webp")
            if is_keyframe
            else (f"{shot_id}.mp4", f"{shot_id}.mov")
        )
        found = self._find_inbox_asset(inbox, candidates=candidates)
        if found is None:
            return MediaArtifactResult(
                status=JobStatus.FAILED,
                asset_path=None,
                asset_sha256=None,
                remote_job_id=remote_job_id,
            )
        sha = self._verify_inbox_file(found)
        return MediaArtifactResult(
            status=JobStatus.COMPLETED,
            asset_path=str(found),
            asset_sha256=sha,
            remote_job_id=remote_job_id,
        )

    def conversational_edit(self, request: ConversationalEditRequest) -> MediaArtifactResult:
        """`CONVERSATIONAL_EDIT` é exclusivo do `gemini_api` (Doc 09 Seção 4)."""
        raise NotImplementedError(
            f"CONVERSATIONAL_EDIT não é suportado em {self.mode.value} "
            f"(shot={request.shot_id})."
        )

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    @staticmethod
    def _merge_refs(keyframe_uri: str | None, reference_uris: list[str]) -> list[str]:
        merged: list[str] = []
        if keyframe_uri and keyframe_uri not in merged:
            merged.append(keyframe_uri)
        for uri in reference_uris:
            if uri and uri not in merged:
                merged.append(uri)
        return merged

    def _stage_shot_folder(
        self,
        *,
        episode_id: str,
        shot_id: str,
        prompt: str,
        reference_uris: list[str],
        filename_prefix: str = "",
    ) -> list[str]:
        shot_dir = self.episode_outbox_dir(episode_id) / "shots" / shot_id
        refs_dir = shot_dir / "references"
        refs_dir.mkdir(parents=True, exist_ok=True)

        prompt_file = shot_dir / f"{filename_prefix}prompt.txt"
        prompt_file.write_text(prompt, encoding="utf-8")

        staged_paths: list[str] = []
        for idx, ref_uri in enumerate(reference_uris):
            src_path = Path(ref_uri)
            if src_path.is_file():
                dest = refs_dir / f"{idx:02d}_{src_path.name}"
                if src_path.resolve() != dest.resolve():
                    shutil.copy2(src_path, dest)
                staged_paths.append(str(dest))
            else:
                staged_paths.append(ref_uri)

        refs_manifest = shot_dir / f"{filename_prefix}references.json"
        refs_manifest.write_text(
            json.dumps(
                {"reference_uris": reference_uris, "staged_references": staged_paths},
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return staged_paths

    def _upsert_manifest_entry(self, *, episode_id: str, entry: dict[str, Any]) -> None:
        mpath = self.manifest_path(episode_id)
        if mpath.is_file():
            data: dict[str, Any] = json.loads(mpath.read_text(encoding="utf-8"))
        else:
            data = {
                "episode_id": episode_id,
                "provider": self.mode.value,
                "generated_at": datetime.now(tz=UTC).isoformat(),
                "inbox_dir": str(self.episode_inbox_dir(episode_id)),
                "shots": [],
            }
        shots_list: list[dict[str, Any]] = list(data.get("shots", []))
        key = (entry.get("shot_id"), entry.get("kind", "video"))
        replaced = False
        for idx, existing in enumerate(shots_list):
            if (existing.get("shot_id"), existing.get("kind", "video")) == key:
                shots_list[idx] = entry
                replaced = True
                break
        if not replaced:
            shots_list.append(entry)
        data["shots"] = shots_list
        data["updated_at"] = datetime.now(tz=UTC).isoformat()
        mpath.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    @staticmethod
    def _find_inbox_asset(inbox: Path, *, candidates: tuple[str, ...]) -> Path | None:
        for name in candidates:
            candidate = inbox / name
            if candidate.is_file():
                return candidate
        return None

    @staticmethod
    def _verify_inbox_file(asset_path: Path) -> str:
        size = asset_path.stat().st_size
        if size == 0:
            raise ValueError(f"Arquivo depositado em inbox_flow está vazio (0 bytes): {asset_path}")
        actual_sha = compute_file_sha256(asset_path)
        sidecar = asset_path.with_suffix(asset_path.suffix + ".sha256")
        if sidecar.is_file():
            expected_sha = sidecar.read_text(encoding="utf-8").strip().split()[0].lower()
            if actual_sha.lower() != expected_sha:
                raise ValueError(
                    f"Checksum SHA-256 divergente em {asset_path}: "
                    f"esperado {expected_sha}, calculado {actual_sha}."
                )
        return actual_sha
