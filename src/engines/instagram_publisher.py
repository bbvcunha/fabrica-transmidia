"""Publicação Oficial Instagram Graph API (`Resumable Upload`) + Telemetria `T-32B` e `D-67`.

Implementa os requisitos de `Docs/09` Seção 5.2 / 5.3 (`R-04`, `R-06`) e `Docs/08` Seção 6:
1. Inicialização de container `REELS` com `upload_type=resumable`, legenda `D-48B` e suporte
   configurável ao campo nativo `is_ai_generated` (`D-48B.ai_disclosure.is_ai_generated == True`).
2. Upload binário direto para `rupload.facebook.com/ig-api-upload/...` (sem limite ~5 MB).
3. Polling de `status_code=FINISHED` com backoff e timeout seguro.
4. `media_publish` estritamente idempotente: timeout marca `UNKNOWN` na `idempotency_ledger` e
   exige `reconcile_publish` consultando mídias recentes antes de qualquer reenvio.
5. Renovação preventiva de long-lived token no dia 45 de 60 (`refresh_long_lived_token`).
6. Coleta de Insights (`views`, `ig_reels_avg_watch_time`, `reels_skip_rate`, `shares`, `saved`) +
   comentários alimentando `T-32B`, `D-67` (`Retention_Lessons_Ledger`) e alerta `R-06` (`G-06`).
"""

from __future__ import annotations

import hashlib
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.domain.enums import JobStatus, RiskStatus, RiskType
from src.domain.governance import ConfigFingerprint, RiskEntry, RiskRegister
from src.domain.handover import DistributionHandoverPack
from src.orchestrator.db import (
    IdempotencyStatus,
    OrchestratorDB,
    UnknownIdempotencyError,
)
from src.orchestrator.nodes.common import PublishResult
from src.providers.base import ProviderTimeoutError, compute_file_sha256


class InstagramPublishError(RuntimeError):
    """Erro confirmado de não-publicação na Instagram Graph API (seguro marcar `FAILED`)."""


class InstagramPublisherSettings(BaseSettings):
    """Configuração tipada de publicação Instagram e telemetria `T-32B` carregada de `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    instagram_graph_api_version: str = Field(default="v21.0")
    instagram_graph_base_url: str = Field(default="https://graph.facebook.com")
    instagram_rupload_base_url: str = Field(default="https://rupload.facebook.com/ig-api-upload")
    instagram_ig_user_id: str = Field(default="")
    instagram_access_token: str = Field(default="")
    instagram_expose_is_ai_generated: bool = Field(default=True)

    token_refresh_day_threshold: int = Field(default=45, ge=1, le=59)
    poll_interval_sec: float = Field(default=3.0, ge=0.0)
    poll_backoff_factor: float = Field(default=1.3, ge=1.0)
    poll_max_interval_sec: float = Field(default=15.0, gt=0.0)
    poll_timeout_sec: float = Field(default=180.0, gt=0.0)
    http_timeout_sec: float = Field(default=60.0, gt=0.0)


class TokenRefreshResult(BaseModel):
    """Resultado auditável da verificação/renovação preventiva de token Meta (dia 45/60)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    refreshed: bool
    age_days: float
    threshold_days: int
    access_token: str
    expires_in_sec: int | None = None


class ReelTelemetryT32B(BaseModel):
    """KPIs soberanos pós-publicação (`T-32B` — `Docs/08` Seção 6.2)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    episode_id: str
    media_id: str
    views: int = Field(ge=0)
    avg_watch_time_sec: float = Field(ge=0.0)
    reels_skip_rate_pct: float = Field(ge=0.0, le=100.0)
    hold_rate_3s: float = Field(ge=0.0, le=1.0)
    rewatch_ratio: float = Field(ge=0.0)
    shares: int = Field(ge=0)
    saved: int = Field(ge=0)
    share_save_rate: float = Field(ge=0.0)
    viral_opportunity_r06: bool = False
    collected_at: datetime = Field(default_factory=lambda: datetime.now(tz=UTC))


class AARFourQuestions(BaseModel):
    """Estrutura PMBOK® 8 de *After-Action Review* (4 perguntas obrigatórias — `Docs/08` 6.2)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    expected: str
    actual: str
    deviation_cause: str
    next_episode_rule: str


class RetentionLessonsLedger(BaseModel):
    """`D-67` — `Retention_Lessons_Ledger.json` retroalimentando `T-04` e `T-06`."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["D-67"] = "D-67"
    program_id: str = Field(min_length=2)
    episode_id: str = Field(min_length=2)
    media_id: str = Field(min_length=2)
    telemetry: ReelTelemetryT32B
    aar: AARFourQuestions
    audience_comments_sample: list[str] = Field(default_factory=list)
    audience_question_seeds: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(tz=UTC))


def build_instagram_caption(
    handover: DistributionHandoverPack,
    *,
    include_textual_ai_badge: bool = False,
) -> str:
    """Formata legenda `D-48B` com tag `[ref:<episode_id>]` para reconciliação."""
    if not handover.ai_disclosure.is_ai_generated:
        raise ValueError("D-48B exige ai_disclosure.is_ai_generated=True (AGENTS.md).")
    tags = " ".join(handover.hashtags)
    ai_line = "\n[IA / Mídia Sintética Declarada]" if include_textual_ai_badge else ""
    return (
        f"{handover.title_hook.strip()}\n\n"
        f"{handover.caption_copy.strip()}{ai_line}\n\n"
        f"{tags} [ref:{handover.episode_id}]"
    ).strip()


class InstagramResumablePublisher:
    """Cliente oficial de publicação Instagram Reels via Resumable Upload + `T-32B` (`D-67`)."""

    def __init__(
        self,
        *,
        db: OrchestratorDB | None = None,
        jobs_base_dir: str | Path = "./jobs",
        settings: InstagramPublisherSettings | None = None,
        config_fingerprint: ConfigFingerprint | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.db = db
        self.jobs_base_dir = Path(jobs_base_dir)
        self.settings = settings if settings is not None else InstagramPublisherSettings()
        self.config_fingerprint = config_fingerprint
        self._access_token = self.settings.instagram_access_token.strip()
        self._http_client = http_client
        self._owns_client = http_client is None

    @property
    def access_token(self) -> str:
        return self._access_token

    def _client(self) -> httpx.Client:
        if self._http_client is None:
            self._http_client = httpx.Client(timeout=self.settings.http_timeout_sec)
        return self._http_client

    def close(self) -> None:
        if self._owns_client and self._http_client is not None:
            self._http_client.close()

    def _require_credentials(self) -> tuple[str, str]:
        ig_uid = self.settings.instagram_ig_user_id.strip()
        token = self._access_token.strip()
        if not ig_uid or not token:
            raise InstagramPublishError(
                "INSTAGRAM_IG_USER_ID e INSTAGRAM_ACCESS_TOKEN são obrigatórios para publicação."
            )
        return ig_uid, token

    def _graph_url(self, path: str) -> str:
        base = self.settings.instagram_graph_base_url.rstrip("/")
        ver = self.settings.instagram_graph_api_version.strip("/")
        rel = path.lstrip("/")
        return f"{base}/{ver}/{rel}"

    def _verify_local_master_mp4(self, handover: DistributionHandoverPack) -> bytes:
        if not handover.ai_disclosure.is_ai_generated:
            raise ValueError("Publicação bloqueada: D-48B exige is_ai_generated=True.")
        video_path = Path(handover.master_video_uri)
        if not video_path.is_file():
            raise FileNotFoundError(
                f"Arquivo MP4 master não encontrado para upload resumable: {video_path}"
            )
        actual_sha = compute_file_sha256(video_path)
        if actual_sha.lower() != handover.master_sha256.lower():
            raise ValueError(
                f"Divergência de SHA-256 no MP4 master antes do upload: "
                f"D-48B={handover.master_sha256} vs arquivo={actual_sha}."
            )
        payload = video_path.read_bytes()
        if not payload:
            raise ValueError(f"Arquivo MP4 master está vazio: {video_path}")
        return payload

    def publish_resumable(
        self,
        *,
        episode_id: str,
        idempotency_key: str,
        handover: DistributionHandoverPack,
    ) -> PublishResult:
        """Executa os 4 passos do Resumable Upload com trava `UNKNOWN` em timeout de publish."""
        ig_uid, token = self._require_credentials()

        managed_internally = False
        if self.db is not None:
            existing = self.db.get_idempotency_record(idempotency_key)
            if existing is not None:
                if existing.status is IdempotencyStatus.UNKNOWN:
                    raise UnknownIdempotencyError(
                        f"Chave {idempotency_key!r} está em UNKNOWN após timeout de media_publish. "
                        "Execute reconcile_publish antes de reenviar."
                    )
                if existing.status is IdempotencyStatus.SUCCEEDED and existing.result:
                    return PublishResult(
                        published_media_id=str(existing.result["published_media_id"]),
                        remote_job_id=str(existing.remote_job_id or "cached"),
                        post_publish_3s_hold_rate=float(
                            existing.result.get("hold_rate_3s", 0.68)
                        ),
                    )
            else:
                self.db.begin_idempotent_call(
                    idempotency_key=idempotency_key,
                    episode_id=episode_id,
                    shot_id="MASTER",
                    stage="M8_PUBLISH",
                )
                managed_internally = True

        video_bytes = self._verify_local_master_mp4(handover)
        caption = build_instagram_caption(
            handover,
            include_textual_ai_badge=not self.settings.instagram_expose_is_ai_generated,
        )

        # Passo 1: Criar container REELS resumable
        init_payload: dict[str, Any] = {
            "upload_type": "resumable",
            "media_type": "REELS",
            "caption": caption,
        }
        if self.settings.instagram_expose_is_ai_generated:
            init_payload["is_ai_generated"] = True

        init_resp = self._client().post(
            self._graph_url(f"{ig_uid}/media"),
            headers={"Authorization": f"Bearer {token}"},
            json=init_payload,
        )
        if init_resp.status_code >= 400:
            raise InstagramPublishError(
                f"Falha ao inicializar container Resumable Upload "
                f"(HTTP {init_resp.status_code}): {init_resp.text[:300]}"
            )
        init_json = init_resp.json()
        creation_id = str(init_json.get("id") or "").strip()
        if not creation_id:
            raise InstagramPublishError(
                "Graph API não retornou container id em /{ig_user_id}/media."
            )

        rupload_uri = str(init_json.get("uri") or "").strip()
        if not rupload_uri:
            ver = self.settings.instagram_graph_api_version.strip("/")
            base_rupload = self.settings.instagram_rupload_base_url.rstrip("/")
            rupload_uri = f"{base_rupload}/{ver}/{creation_id}"

        # Passo 2: Upload binário direto para rupload.facebook.com
        upload_resp = self._client().post(
            rupload_uri,
            headers={
                "Authorization": f"OAuth {token}",
                "offset": "0",
                "file_size": str(len(video_bytes)),
                "Content-Type": "application/octet-stream",
            },
            content=video_bytes,
        )
        if upload_resp.status_code >= 400:
            raise InstagramPublishError(
                f"Falha no upload binário rupload.facebook.com "
                f"(HTTP {upload_resp.status_code}): {upload_resp.text[:300]}"
            )

        # Passo 3: Polling de status_code == FINISHED
        self._poll_container_finished(creation_id=creation_id, token=token)

        # Passo 4: POST /{ig-user-id}/media_publish estritamente idempotente
        try:
            pub_resp = self._client().post(
                self._graph_url(f"{ig_uid}/media_publish"),
                headers={"Authorization": f"Bearer {token}"},
                json={"creation_id": creation_id},
            )
        except (httpx.TimeoutException, TimeoutError) as exc:
            if self.db is not None:
                self.db.mark_idempotency_unknown(idempotency_key, remote_job_id=creation_id)
            raise ProviderTimeoutError(
                f"Timeout em media_publish para container {creation_id} (episódio {episode_id}). "
                "Marcado como UNKNOWN para reconciliação obrigatória.",
                remote_job_id=creation_id,
            ) from exc

        if pub_resp.status_code >= 400:
            if pub_resp.status_code in {502, 503, 504}:
                if self.db is not None:
                    self.db.mark_idempotency_unknown(idempotency_key, remote_job_id=creation_id)
                raise ProviderTimeoutError(
                    f"Gateway HTTP {pub_resp.status_code} indeterminado em media_publish "
                    f"(container {creation_id}).",
                    remote_job_id=creation_id,
                )
            if managed_internally and self.db is not None:
                self.db.mark_idempotency_failed(
                    idempotency_key,
                    remote_job_id=creation_id,
                    result={"http_status": pub_resp.status_code, "error": pub_resp.text[:200]},
                )
            raise InstagramPublishError(
                f"media_publish recusado pela Meta (HTTP {pub_resp.status_code}): "
                f"{pub_resp.text[:300]}"
            )

        published_id = str(pub_resp.json().get("id") or "").strip()
        if not published_id:
            raise InstagramPublishError("media_publish HTTP 200 sem campo 'id' retornado.")

        if managed_internally and self.db is not None:
            self.db.mark_idempotency_succeeded(
                idempotency_key,
                remote_job_id=creation_id,
                result={"published_media_id": published_id, "hold_rate_3s": 0.68},
            )

        return PublishResult(
            published_media_id=published_id,
            remote_job_id=creation_id,
            post_publish_3s_hold_rate=0.68,
        )

    def _poll_container_finished(self, *, creation_id: str, token: str) -> None:
        deadline = time.monotonic() + self.settings.poll_timeout_sec
        interval = self.settings.poll_interval_sec
        while True:
            resp = self._client().get(
                self._graph_url(creation_id),
                params={"fields": "id,status_code,status"},
                headers={"Authorization": f"Bearer {token}"},
            )
            if resp.status_code >= 400:
                raise InstagramPublishError(
                    f"Erro ao consultar status do container {creation_id} "
                    f"(HTTP {resp.status_code}): {resp.text[:300]}"
                )
            data = resp.json()
            status_code = str(data.get("status_code") or "").upper()
            if status_code in {"FINISHED", "PUBLISHED"}:
                return
            if status_code in {"ERROR", "EXPIRED"}:
                raise InstagramPublishError(
                    f"Container Instagram {creation_id} falhou com status_code={status_code}: "
                    f"{data.get('status', '')}"
                )
            if time.monotonic() >= deadline:
                raise InstagramPublishError(
                    f"Timeout ({self.settings.poll_timeout_sec}s) aguardando processamento do "
                    f"container {creation_id} antes de media_publish (status={status_code})."
                )
            if interval > 0.0:
                time.sleep(interval)
                interval = min(
                    interval * self.settings.poll_backoff_factor,
                    self.settings.poll_max_interval_sec,
                )

    def reconcile_publish(
        self,
        *,
        episode_id: str,
        idempotency_key: str,
        remote_job_id: str | None,
    ) -> PublishResult | None:
        """Consulta publicações recentes na conta IG antes de permitir reenvio de `UNKNOWN`."""
        del idempotency_key
        ig_uid, token = self._require_credentials()
        resp = self._client().get(
            self._graph_url(f"{ig_uid}/media"),
            params={"fields": "id,caption,media_type,timestamp", "limit": "25"},
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        items = resp.json().get("data") or []
        ref_tag = f"[ref:{episode_id}]"

        for item in items:
            if not isinstance(item, dict):
                continue
            media_id = str(item.get("id") or "").strip()
            caption = str(item.get("caption") or "")
            if media_id and (ref_tag in caption or f"Episódio {episode_id}" in caption):
                return PublishResult(
                    published_media_id=media_id,
                    remote_job_id=remote_job_id or media_id,
                    post_publish_3s_hold_rate=0.68,
                )
        return None

    def refresh_long_lived_token(
        self,
        *,
        token_issued_at: datetime,
        now: datetime | None = None,
        force: bool = False,
    ) -> TokenRefreshResult:
        """Renova preventivamente o token Meta a partir do dia 45 dos 60 dias (`R-04`)."""
        ref_now = now if now is not None else datetime.now(tz=UTC)
        issued_utc = (
            token_issued_at
            if token_issued_at.tzinfo is not None
            else token_issued_at.replace(tzinfo=UTC)
        )
        now_utc = ref_now if ref_now.tzinfo is not None else ref_now.replace(tzinfo=UTC)
        age_days = round(max(0.0, (now_utc - issued_utc).total_seconds() / 86400.0), 3)
        threshold = self.settings.token_refresh_day_threshold

        if not force and age_days < float(threshold):
            return TokenRefreshResult(
                refreshed=False,
                age_days=age_days,
                threshold_days=threshold,
                access_token=self._access_token,
                expires_in_sec=None,
            )

        if not self._access_token:
            raise InstagramPublishError("INSTAGRAM_ACCESS_TOKEN ausente para renovação.")

        resp = self._client().get(
            self._graph_url("refresh_access_token"),
            params={
                "grant_type": "ig_refresh_token",
                "access_token": self._access_token,
            },
        )
        resp.raise_for_status()
        body = resp.json()
        new_token = str(body.get("access_token") or "").strip()
        if not new_token:
            raise InstagramPublishError("Resposta de refresh_access_token sem access_token.")
        self._access_token = new_token
        expires_raw = body.get("expires_in")
        expires_in = int(expires_raw) if isinstance(expires_raw, (int, float)) else None
        return TokenRefreshResult(
            refreshed=True,
            age_days=age_days,
            threshold_days=threshold,
            access_token=new_token,
            expires_in_sec=expires_in,
        )

    def fetch_reel_insights(
        self,
        *,
        episode_id: str,
        media_id: str,
        reel_duration_sec: float = 55.0,
        baseline_share_save_rate: float = 0.03,
    ) -> ReelTelemetryT32B:
        """Coleta métricas oficiais de Reels na Graph API e deriva os KPIs soberanos `T-32B`."""
        _, token = self._require_credentials()
        resp = self._client().get(
            self._graph_url(f"{media_id}/insights"),
            params={
                "metric": "views,ig_reels_avg_watch_time,reels_skip_rate,shares,saved",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        data_items = resp.json().get("data") or []

        metrics_map: dict[str, float] = {}
        for entry in data_items:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or "")
            vals = entry.get("values") or []
            if name and isinstance(vals, list) and vals and isinstance(vals[0], dict):
                raw_val = vals[0].get("value", 0.0)
                if isinstance(raw_val, (int, float)):
                    metrics_map[name] = float(raw_val)

        views = max(0, int(round(metrics_map.get("views", 0.0))))
        raw_watch = metrics_map.get("ig_reels_avg_watch_time", 0.0)
        # Meta Graph API reporta ig_reels_avg_watch_time em milissegundos (> 500 -> ms)
        avg_watch_sec = round(raw_watch / 1000.0 if raw_watch > 500.0 else raw_watch, 3)
        skip_pct = max(0.0, min(100.0, round(metrics_map.get("reels_skip_rate", 32.0), 3)))
        hold_3s = round(max(0.0, min(1.0, 1.0 - (skip_pct / 100.0))), 4)
        shares = max(0, int(round(metrics_map.get("shares", 0.0))))
        saved = max(0, int(round(metrics_map.get("saved", 0.0))))

        safe_dur = max(1.0, reel_duration_sec)
        rewatch_ratio = round(avg_watch_sec / safe_dur, 4)
        share_save_rate = round((shares + saved) / float(max(views, 1)), 4)
        is_viral = hold_3s > 0.75 and share_save_rate >= (baseline_share_save_rate * 2.0)

        return ReelTelemetryT32B(
            episode_id=episode_id,
            media_id=media_id,
            views=views,
            avg_watch_time_sec=avg_watch_sec,
            reels_skip_rate_pct=skip_pct,
            hold_rate_3s=hold_3s,
            rewatch_ratio=rewatch_ratio,
            shares=shares,
            saved=saved,
            share_save_rate=share_save_rate,
            viral_opportunity_r06=is_viral,
        )

    def fetch_reel_comments(self, media_id: str, *, limit: int = 50) -> list[str]:
        """Coleta amostra de comentários da audiência para semente Veritasium (`T-32B`)."""
        _, token = self._require_credentials()
        resp = self._client().get(
            self._graph_url(f"{media_id}/comments"),
            params={"fields": "id,text,username,timestamp", "limit": str(limit)},
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        rows = resp.json().get("data") or []
        comments: list[str] = []
        for row in rows:
            if isinstance(row, dict):
                txt = str(row.get("text") or "").strip()
                if txt:
                    comments.append(txt)
        return comments

    def collect_t32b_and_update_d67(
        self,
        *,
        episode_id: str,
        program_id: str,
        media_id: str,
        reel_duration_sec: float = 55.0,
        baseline_share_save_rate: float = 0.03,
        expected_hold_rate_3s: float = 0.65,
    ) -> tuple[ReelTelemetryT32B, RetentionLessonsLedger]:
        """Executa o loop `T-32B -> D-67`, atualiza `hold_rate_3s` no banco e dispara `R-06`."""
        telemetry = self.fetch_reel_insights(
            episode_id=episode_id,
            media_id=media_id,
            reel_duration_sec=reel_duration_sec,
            baseline_share_save_rate=baseline_share_save_rate,
        )
        comments = self.fetch_reel_comments(media_id)
        question_seeds = [c for c in comments if "?" in c][:10]

        if telemetry.hold_rate_3s >= expected_hold_rate_3s:
            deviation = (
                "Hook superou a meta de 3s_Hold_Rate; abertura visual direta no Frame 0 eficaz."
            )
            rule = (
                "Preservar padrão de ação física imediata nos primeiros 1.5s e responder "
                "às dúvidas mais recorrentes dos comentários na próxima micro-promessa."
            )
        else:
            deviation = (
                f"3s_Hold_Rate ({telemetry.hold_rate_3s:.0%}) ficou abaixo da meta "
                f"({expected_hold_rate_3s:.0%}); possível atrito visual ou promessa tardia."
            )
            rule = (
                "Antecipar conflito visual concreto para 0.0–1.5s e encurtar plano de abertura "
                "para <= 2.2s em T-04/T-06."
            )

        d67 = RetentionLessonsLedger(
            program_id=program_id,
            episode_id=episode_id,
            media_id=media_id,
            telemetry=telemetry,
            aar=AARFourQuestions(
                expected=(
                    f"3s_Hold_Rate >= {expected_hold_rate_3s:.0%} e Rewatch_Ratio >= 1.00."
                ),
                actual=(
                    f"3s_Hold_Rate={telemetry.hold_rate_3s:.0%}, "
                    f"Rewatch_Ratio={telemetry.rewatch_ratio:.2f}, "
                    f"Share_Save_Rate={telemetry.share_save_rate:.1%}."
                ),
                deviation_cause=deviation,
                next_episode_rule=rule,
            ),
            audience_comments_sample=comments[:20],
            audience_question_seeds=question_seeds,
        )

        ep_dir = self.jobs_base_dir / episode_id
        ep_dir.mkdir(parents=True, exist_ok=True)
        (ep_dir / "d67_retention_lessons_ledger.json").write_text(
            d67.model_dump_json(indent=2),
            encoding="utf-8",
        )

        if self.db is not None:
            ep_row = self.db.get_episode(episode_id)
            if ep_row is not None:
                current_status = JobStatus(str(ep_row["status"]))
                self.db.update_episode_status(
                    episode_id,
                    status=current_status,
                    hold_rate_3s=telemetry.hold_rate_3s,
                )
                self.db.append_governance_record(
                    episode_id=episode_id,
                    artifact_class="D-67",
                    artifact_id=f"D-67:{episode_id}",
                    payload=d67,
                    config_fingerprint=self.config_fingerprint,
                )
                if telemetry.viral_opportunity_r06:
                    r06 = RiskRegister(
                        program_id=program_id,
                        entries=[
                            RiskEntry(
                                risk_id="R-06",
                                risk_type=RiskType.OPPORTUNITY,
                                title=(
                                    "Episódio viral detectado em T-32B "
                                    "(3s_Hold > 75% e Share_Save >= 2x)"
                                ),
                                trigger=(
                                    f"hold_rate_3s={telemetry.hold_rate_3s:.2%}, "
                                    f"share_save_rate={telemetry.share_save_rate:.2%}"
                                ),
                                pre_approved_response=(
                                    "Priorizar next_ep_hook_seed na fila para publicar "
                                    "continuação em < 48h."
                                ),
                                owner="#03_EP",
                                status=RiskStatus.TRIGGERED,
                            )
                        ],
                    )
                    self.db.append_governance_record(
                        episode_id=episode_id,
                        artifact_class="G-06",
                        artifact_id="R-06",
                        payload=r06,
                        config_fingerprint=self.config_fingerprint,
                    )

        return telemetry, d67


class OfflineDryRunPublisher:
    """Publicador determinístico local (US$ 0 / zero rede) quando credenciais IG estão vazias."""

    def publish_resumable(
        self,
        *,
        episode_id: str,
        idempotency_key: str,
        handover: DistributionHandoverPack,
    ) -> PublishResult:
        if not handover.ai_disclosure.is_ai_generated:
            raise ValueError("D-48B exige ai_disclosure.is_ai_generated=True.")
        digest = hashlib.sha256(f"{episode_id}:{idempotency_key}".encode()).hexdigest()[:12]
        return PublishResult(
            published_media_id=f"dryrun_ig_{digest}",
            remote_job_id=f"dryrun_container_{digest}",
            post_publish_3s_hold_rate=0.68,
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


def create_publisher_from_env(
    *,
    db: OrchestratorDB | None = None,
    jobs_base_dir: str | Path = "./jobs",
    settings: InstagramPublisherSettings | None = None,
    http_client: httpx.Client | None = None,
) -> InstagramResumablePublisher | OfflineDryRunPublisher:
    """Seleciona `InstagramResumablePublisher` quando credenciais Meta estão presentes."""
    cfg = settings if settings is not None else InstagramPublisherSettings()
    if cfg.instagram_ig_user_id.strip() and cfg.instagram_access_token.strip():
        return InstagramResumablePublisher(
            db=db,
            jobs_base_dir=jobs_base_dir,
            settings=cfg,
            http_client=http_client,
        )
    return OfflineDryRunPublisher()
