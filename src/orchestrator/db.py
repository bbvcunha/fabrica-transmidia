"""Persistência SQLite em modo WAL com ledgers de WIP, Idempotência (`UNKNOWN`), FinOps e `G-XX`."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from src.domain.enums import CoQCategory, JobStatus, MediaProviderMode
from src.domain.governance import ConfigFingerprint

_ACTIVE_WIP_STATUSES: tuple[str, ...] = (
    JobStatus.RUNNING.value,
    JobStatus.WAITING_HITL.value,
    JobStatus.WAITING_DROPZONE.value,
    JobStatus.UNKNOWN.value,
)


def _utc_iso() -> str:
    return datetime.now(tz=UTC).isoformat()


class IdempotencyStatus(StrEnum):
    """Estados permitidos na `idempotency_ledger` (Doc 09 Seção 5.2)."""

    PENDING = "PENDING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


class WIPLimitExceededError(RuntimeError):
    """Disparada quando a abertura de um episódio excederia o limite físico `WIP <= 2`."""


class UnknownIdempotencyError(RuntimeError):
    """Disparada ao tentar reenviar uma chave em estado `UNKNOWN` sem reconciliação prévia."""


@dataclass(frozen=True, slots=True)
class IdempotencyRecord:
    """Linha imutável lida da tabela `idempotency_ledger`."""

    idempotency_key: str
    episode_id: str
    shot_id: str
    stage: str
    status: IdempotencyStatus
    remote_job_id: str | None
    result: dict[str, Any] | None
    updated_at: str


@dataclass(frozen=True, slots=True)
class FinOpsTransactionRow:
    """Linha lida da tabela `finops_ledger`."""

    tx_id: str
    episode_id: str
    shot_id: str | None
    cost_usd: float
    fx_usd_brl: float
    cost_brl: float
    coq_category: CoQCategory
    provider: str
    model_id: str
    created_at: str


def open_wal_connection(db_path: str | Path) -> sqlite3.Connection:
    """Abre conexão SQLite com `WAL`, `foreign_keys=ON` e `busy_timeout=5000`."""
    resolved = Path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved), timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


class OrchestratorDB:
    """Repositório transacional SQLite WAL para `episodes`, idempotência, FinOps e governança."""

    def __init__(self, db_path: str | Path, *, max_wip: int = 2) -> None:
        if max_wip < 1:
            raise ValueError("max_wip deve ser >= 1.")
        self.db_path = Path(db_path)
        self.max_wip = max_wip
        self._conn = open_wal_connection(self.db_path)
        self._tx_lock = threading.RLock()
        self._extra_connections: list[sqlite3.Connection] = []
        self._init_schema()

    @property
    def connection(self) -> sqlite3.Connection:
        """Retorna a conexão SQLite principal dos ledgers."""
        return self._conn

    def open_checkpointer_connection(self) -> sqlite3.Connection:
        """Abre segunda conexão SQLite WAL dedicada ao `SqliteSaver` do LangGraph."""
        cp_conn = open_wal_connection(self.db_path)
        self._extra_connections.append(cp_conn)
        return cp_conn

    def close(self) -> None:
        """Fecha todas as conexões SQLite gerenciadas com segurança."""
        for extra in self._extra_connections:
            extra.close()
        self._extra_connections.clear()
        self._conn.close()

    def journal_mode(self) -> str:
        """Retorna o modo de journal ativo na conexão (`wal`)."""
        row = self._conn.execute("PRAGMA journal_mode;").fetchone()
        return str(row[0]).lower() if row is not None else ""

    def _init_schema(self) -> None:
        with self._tx_lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS episodes (
                    episode_id TEXT PRIMARY KEY,
                    program_id TEXT NOT NULL,
                    execution_profile TEXT NOT NULL,
                    media_provider TEXT NOT NULL,
                    status TEXT NOT NULL,
                    current_stage TEXT NOT NULL,
                    hold_rate_3s REAL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS idempotency_ledger (
                    idempotency_key TEXT PRIMARY KEY,
                    episode_id TEXT NOT NULL REFERENCES episodes(episode_id),
                    shot_id TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (
                        status IN ('PENDING', 'SUCCEEDED', 'FAILED', 'UNKNOWN')
                    ),
                    remote_job_id TEXT,
                    result_json TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS finops_ledger (
                    tx_id TEXT PRIMARY KEY,
                    episode_id TEXT NOT NULL REFERENCES episodes(episode_id),
                    shot_id TEXT,
                    cost_usd REAL NOT NULL CHECK (cost_usd >= 0.0),
                    fx_usd_brl REAL NOT NULL CHECK (fx_usd_brl > 0.0),
                    cost_brl REAL NOT NULL CHECK (cost_brl >= 0.0),
                    coq_category TEXT NOT NULL CHECK (
                        coq_category IN ('FIRST_PASS', 'REWORK', 'APPRAISAL_QA')
                    ),
                    provider TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS governance_log (
                    log_id TEXT PRIMARY KEY,
                    episode_id TEXT NOT NULL REFERENCES episodes(episode_id),
                    artifact_class TEXT NOT NULL,
                    artifact_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    config_fingerprint_json TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS processed_webhook_callbacks (
                    callback_key TEXT PRIMARY KEY,
                    channel TEXT NOT NULL,
                    episode_id TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    @contextmanager
    def _immediate_transaction(self) -> Iterator[sqlite3.Connection]:
        """Abre transação `BEGIN IMMEDIATE` (lock de escrita antecipado) com COMMIT/ROLLBACK.

        - `threading.RLock` serializa threads que compartilham esta mesma conexão.
        - `BEGIN IMMEDIATE` serializa conexões distintas (outros processos/instâncias) no
          arquivo SQLite WAL; concorrentes aguardam até `busy_timeout=5000`.
        """
        with self._tx_lock:
            if self._conn.in_transaction:
                self._conn.commit()
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
            except BaseException:
                self._conn.rollback()
                raise
            else:
                self._conn.commit()

    # ------------------------------------------------------------------
    # Episodes & Limite Físico WIP <= 2
    # ------------------------------------------------------------------

    def count_active_wip(self, *, exclude_episode_id: str | None = None) -> int:
        """Conta quantos episódios estão atualmente ocupando slot de WIP ativo."""
        placeholders = ",".join("?" for _ in _ACTIVE_WIP_STATUSES)
        params: list[Any] = list(_ACTIVE_WIP_STATUSES)
        query = f"SELECT COUNT(*) FROM episodes WHERE status IN ({placeholders})"
        if exclude_episode_id is not None:
            query += " AND episode_id != ?"
            params.append(exclude_episode_id)
        row = self._conn.execute(query, params).fetchone()
        return int(row[0]) if row is not None else 0

    def register_or_activate_episode(
        self,
        *,
        episode_id: str,
        program_id: str,
        execution_profile: str,
        media_provider: MediaProviderMode,
        status: JobStatus = JobStatus.RUNNING,
        current_stage: str = "M1",
    ) -> None:
        """Registra/ativa episódio impondo trava transacional `WIP <= max_wip` (default 2).

        A leitura `COUNT(*)` e a escrita `INSERT/UPDATE` ocorrem dentro de uma única transação
        `BEGIN IMMEDIATE`, que adquire o lock de escrita do SQLite *antes* da leitura. Assim,
        requisições concorrentes (FastAPI multi-worker / múltiplas conexões ao mesmo arquivo WAL)
        são serializadas e nunca leem simultaneamente `active < max_wip` (sem race condition).
        """
        now = _utc_iso()
        with self._immediate_transaction():
            if status.value in _ACTIVE_WIP_STATUSES:
                active = self.count_active_wip(exclude_episode_id=episode_id)
                if active >= self.max_wip:
                    raise WIPLimitExceededError(
                        f"Limite físico WIP={self.max_wip} atingido ({active} jobs ativos). "
                        f"Episódio {episode_id!r} bloqueado até liberação de slot."
                    )

            existing = self._conn.execute(
                "SELECT episode_id FROM episodes WHERE episode_id = ?",
                (episode_id,),
            ).fetchone()
            if existing is None:
                self._conn.execute(
                    """
                    INSERT INTO episodes (
                        episode_id, program_id, execution_profile, media_provider,
                        status, current_stage, hold_rate_3s, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?)
                    """,
                    (
                        episode_id,
                        program_id,
                        execution_profile,
                        media_provider.value,
                        status.value,
                        current_stage,
                        now,
                        now,
                    ),
                )
            else:
                self._conn.execute(
                    """
                    UPDATE episodes
                    SET status = ?, current_stage = ?, media_provider = ?, updated_at = ?
                    WHERE episode_id = ?
                    """,
                    (status.value, current_stage, media_provider.value, now, episode_id),
                )

    def update_episode_status(
        self,
        episode_id: str,
        *,
        status: JobStatus,
        current_stage: str | None = None,
        hold_rate_3s: float | None = None,
    ) -> None:
        """Atualiza status, estágio e métrica `3s_Hold_Rate` (`T-32B`) do episódio."""
        now = _utc_iso()
        with self._tx_lock, self._conn:
            row = self._conn.execute(
                "SELECT current_stage, hold_rate_3s FROM episodes WHERE episode_id = ?",
                (episode_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"Episódio não registrado no banco: {episode_id!r}")
            stage_val = current_stage if current_stage is not None else str(row["current_stage"])
            hold_val = hold_rate_3s if hold_rate_3s is not None else row["hold_rate_3s"]
            self._conn.execute(
                """
                UPDATE episodes
                SET status = ?, current_stage = ?, hold_rate_3s = ?, updated_at = ?
                WHERE episode_id = ?
                """,
                (status.value, stage_val, hold_val, now, episode_id),
            )

    def get_episode(self, episode_id: str) -> dict[str, Any] | None:
        """Retorna metadados persistidos do episódio ou `None`."""
        row = self._conn.execute(
            "SELECT * FROM episodes WHERE episode_id = ?",
            (episode_id,),
        ).fetchone()
        return dict(row) if row is not None else None

    def list_episodes(self, *, limit: int = 100) -> list[dict[str, Any]]:
        """Lista episódios registrados em ordem decrescente de atualização."""
        rows = self._conn.execute(
            "SELECT * FROM episodes ORDER BY updated_at DESC, rowid DESC LIMIT ?",
            (max(1, limit),),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_recent_hold_rates(self, program_id: str, *, limit: int = 5) -> list[float]:
        """Retorna histórico recente de `3s_Hold_Rate` em ordem cronológica para o Programa."""
        rows = self._conn.execute(
            """
            SELECT hold_rate_3s FROM episodes
            WHERE program_id = ? AND hold_rate_3s IS NOT NULL
            ORDER BY updated_at DESC, rowid DESC
            LIMIT ?
            """,
            (program_id, limit),
        ).fetchall()
        values = [float(r["hold_rate_3s"]) for r in rows]
        values.reverse()
        return values

    # ------------------------------------------------------------------
    # Idempotency Ledger (Proibição absoluta de retry cego em UNKNOWN)
    # ------------------------------------------------------------------

    def get_idempotency_record(self, idempotency_key: str) -> IdempotencyRecord | None:
        """Busca registro de idempotência pela chave única."""
        row = self._conn.execute(
            "SELECT * FROM idempotency_ledger WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if row is None:
            return None
        result_raw = row["result_json"]
        parsed: dict[str, Any] | None = json.loads(result_raw) if result_raw else None
        return IdempotencyRecord(
            idempotency_key=str(row["idempotency_key"]),
            episode_id=str(row["episode_id"]),
            shot_id=str(row["shot_id"]),
            stage=str(row["stage"]),
            status=IdempotencyStatus(str(row["status"])),
            remote_job_id=str(row["remote_job_id"]) if row["remote_job_id"] is not None else None,
            result=parsed,
            updated_at=str(row["updated_at"]),
        )

    def begin_idempotent_call(
        self,
        *,
        idempotency_key: str,
        episode_id: str,
        shot_id: str,
        stage: str,
        remote_job_id: str | None = None,
    ) -> IdempotencyRecord | None:
        """Inicia chamada externa paga/publicação garantindo idempotência estrita.

        - Se já `SUCCEEDED`, retorna o `IdempotencyRecord` existente (short-circuit sem reenviar).
        - Se `UNKNOWN`, levanta `UnknownIdempotencyError` exigindo reconciliação explícita.
        - Se não existir ou estiver `FAILED`, grava `PENDING` e retorna `None` autorizando envio.
        """
        existing = self.get_idempotency_record(idempotency_key)
        if existing is not None:
            if existing.status is IdempotencyStatus.UNKNOWN:
                raise UnknownIdempotencyError(
                    f"Chave {idempotency_key!r} está em estado UNKNOWN após timeout. "
                    "Proibido retry cego — execute reconcile_job antes de reenviar."
                )
            if existing.status is IdempotencyStatus.SUCCEEDED:
                return existing

        now = _utc_iso()
        with self._tx_lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO idempotency_ledger (
                    idempotency_key, episode_id, shot_id, stage, status,
                    remote_job_id, result_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, NULL, ?)
                ON CONFLICT(idempotency_key) DO UPDATE SET
                    status = excluded.status,
                    remote_job_id = COALESCE(
                        excluded.remote_job_id, idempotency_ledger.remote_job_id
                    ),
                    updated_at = excluded.updated_at
                """,
                (
                    idempotency_key,
                    episode_id,
                    shot_id,
                    stage,
                    IdempotencyStatus.PENDING.value,
                    remote_job_id,
                    now,
                ),
            )
        return None

    def mark_idempotency_unknown(
        self,
        idempotency_key: str,
        *,
        remote_job_id: str | None = None,
    ) -> None:
        """Marca chamada que sofreu timeout como `UNKNOWN` (jamais `FAILED`)."""
        self._update_idempotency(
            idempotency_key,
            status=IdempotencyStatus.UNKNOWN,
            remote_job_id=remote_job_id,
            result=None,
        )

    def mark_idempotency_succeeded(
        self,
        idempotency_key: str,
        *,
        remote_job_id: str | None = None,
        result: dict[str, Any] | None = None,
    ) -> None:
        """Registra conclusão confirmada (`SUCCEEDED`) com payload reconciliável."""
        self._update_idempotency(
            idempotency_key,
            status=IdempotencyStatus.SUCCEEDED,
            remote_job_id=remote_job_id,
            result=result,
        )

    def mark_idempotency_failed(
        self,
        idempotency_key: str,
        *,
        remote_job_id: str | None = None,
        result: dict[str, Any] | None = None,
    ) -> None:
        """Registra falha confirmada (`FAILED`) somente quando o provedor confirmou não-execução."""
        self._update_idempotency(
            idempotency_key,
            status=IdempotencyStatus.FAILED,
            remote_job_id=remote_job_id,
            result=result,
        )

    def reconcile_unknown_call(
        self,
        idempotency_key: str,
        *,
        resolved_status: IdempotencyStatus,
        remote_job_id: str | None = None,
        result: dict[str, Any] | None = None,
    ) -> IdempotencyRecord:
        """Reconcilia explicitamente uma chave em `UNKNOWN` para `SUCCEEDED` ou `FAILED`."""
        if resolved_status not in {IdempotencyStatus.SUCCEEDED, IdempotencyStatus.FAILED}:
            raise ValueError(
                "Reconciliação deve resolver UNKNOWN para SUCCEEDED ou FAILED "
                f"(recebido {resolved_status})."
            )
        record = self.get_idempotency_record(idempotency_key)
        if record is None:
            raise KeyError(f"Chave de idempotência inexistente: {idempotency_key!r}")
        if record.status is not IdempotencyStatus.UNKNOWN:
            raise ValueError(
                f"Chave {idempotency_key!r} não está em UNKNOWN (estado atual: {record.status})."
            )
        self._update_idempotency(
            idempotency_key,
            status=resolved_status,
            remote_job_id=remote_job_id or record.remote_job_id,
            result=result,
        )
        updated = self.get_idempotency_record(idempotency_key)
        assert updated is not None
        return updated

    def list_unknown_records(self, episode_id: str) -> list[IdempotencyRecord]:
        """Lista todas as chaves pendentes de reconciliação (`UNKNOWN`) de um episódio."""
        rows = self._conn.execute(
            """
            SELECT idempotency_key FROM idempotency_ledger
            WHERE episode_id = ? AND status = 'UNKNOWN'
            ORDER BY updated_at ASC
            """,
            (episode_id,),
        ).fetchall()
        out: list[IdempotencyRecord] = []
        for row in rows:
            rec = self.get_idempotency_record(str(row["idempotency_key"]))
            if rec is not None:
                out.append(rec)
        return out

    def _update_idempotency(
        self,
        idempotency_key: str,
        *,
        status: IdempotencyStatus,
        remote_job_id: str | None,
        result: dict[str, Any] | None,
    ) -> None:
        now = _utc_iso()
        serialized = json.dumps(result, ensure_ascii=False) if result is not None else None
        with self._tx_lock, self._conn:
            cur = self._conn.execute(
                """
                UPDATE idempotency_ledger
                SET status = ?,
                    remote_job_id = COALESCE(?, remote_job_id),
                    result_json = COALESCE(?, result_json),
                    updated_at = ?
                WHERE idempotency_key = ?
                """,
                (status.value, remote_job_id, serialized, now, idempotency_key),
            )
            if cur.rowcount == 0:
                raise KeyError(f"Chave de idempotência não encontrada: {idempotency_key!r}")

    # ------------------------------------------------------------------
    # FinOps Ledger
    # ------------------------------------------------------------------

    def insert_finops_tx(
        self,
        *,
        episode_id: str,
        shot_id: str | None,
        cost_usd: float,
        fx_usd_brl: float,
        coq_category: CoQCategory,
        provider: str,
        model_id: str,
        tx_id: str | None = None,
    ) -> FinOpsTransactionRow:
        """Insere transação auditável em USD e BRL com categoria CoQ."""
        resolved_tx_id = tx_id or f"tx_{uuid.uuid4().hex[:12]}"
        cost_brl = round(cost_usd * fx_usd_brl, 4)
        now = _utc_iso()
        with self._tx_lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO finops_ledger (
                    tx_id, episode_id, shot_id, cost_usd, fx_usd_brl, cost_brl,
                    coq_category, provider, model_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    resolved_tx_id,
                    episode_id,
                    shot_id,
                    round(cost_usd, 6),
                    round(fx_usd_brl, 6),
                    cost_brl,
                    coq_category.value,
                    provider,
                    model_id,
                    now,
                ),
            )
        return FinOpsTransactionRow(
            tx_id=resolved_tx_id,
            episode_id=episode_id,
            shot_id=shot_id,
            cost_usd=round(cost_usd, 6),
            fx_usd_brl=round(fx_usd_brl, 6),
            cost_brl=cost_brl,
            coq_category=coq_category,
            provider=provider,
            model_id=model_id,
            created_at=now,
        )

    def get_episode_spend_totals(self, episode_id: str) -> tuple[float, float]:
        """Retorna `(total_usd, total_brl)` acumulado pelo episódio."""
        row = self._conn.execute(
            """
            SELECT COALESCE(SUM(cost_usd), 0.0) AS usd,
                   COALESCE(SUM(cost_brl), 0.0) AS brl
            FROM finops_ledger
            WHERE episode_id = ?
            """,
            (episode_id,),
        ).fetchone()
        if row is None:
            return 0.0, 0.0
        return round(float(row["usd"]), 6), round(float(row["brl"]), 4)

    def list_finops_transactions(self, episode_id: str) -> list[FinOpsTransactionRow]:
        """Lista todas as transações FinOps de um episódio em ordem de criação."""
        rows = self._conn.execute(
            "SELECT * FROM finops_ledger WHERE episode_id = ? ORDER BY created_at ASC, rowid ASC",
            (episode_id,),
        ).fetchall()
        return [
            FinOpsTransactionRow(
                tx_id=str(r["tx_id"]),
                episode_id=str(r["episode_id"]),
                shot_id=str(r["shot_id"]) if r["shot_id"] is not None else None,
                cost_usd=float(r["cost_usd"]),
                fx_usd_brl=float(r["fx_usd_brl"]),
                cost_brl=float(r["cost_brl"]),
                coq_category=CoQCategory(str(r["coq_category"])),
                provider=str(r["provider"]),
                model_id=str(r["model_id"]),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Governance Audit Log (`G-01`..`G-06`, `D-01B`, `D-48B`)
    # ------------------------------------------------------------------

    def append_governance_record(
        self,
        *,
        episode_id: str,
        artifact_class: str,
        artifact_id: str,
        payload: BaseModel | dict[str, Any],
        config_fingerprint: ConfigFingerprint | None = None,
    ) -> str:
        """Persiste artefato de governança com `config_fingerprint` na trilha auditável."""
        log_id = f"gov_{uuid.uuid4().hex[:12]}"
        payload_json = (
            payload.model_dump_json()
            if isinstance(payload, BaseModel)
            else json.dumps(payload, ensure_ascii=False)
        )
        fp_json = (
            config_fingerprint.model_dump_json() if config_fingerprint is not None else None
        )
        now = _utc_iso()
        with self._tx_lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO governance_log (
                    log_id, episode_id, artifact_class, artifact_id,
                    payload_json, config_fingerprint_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (log_id, episode_id, artifact_class, artifact_id, payload_json, fp_json, now),
            )
        return log_id

    def list_governance_records(
        self,
        episode_id: str,
        *,
        artifact_class: str | None = None,
    ) -> list[dict[str, Any]]:
        """Lista registros auditáveis `G-XX` persistidos para o episódio."""
        if artifact_class is None:
            rows = self._conn.execute(
                "SELECT * FROM governance_log WHERE episode_id = ? ORDER BY rowid ASC",
                (episode_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT * FROM governance_log
                WHERE episode_id = ? AND artifact_class = ?
                ORDER BY rowid ASC
                """,
                (episode_id, artifact_class),
            ).fetchall()
        return [dict(r) for r in rows]

    def register_webhook_callback_once(
        self,
        callback_key: str,
        *,
        channel: str,
        episode_id: str,
    ) -> bool:
        """Registra `callback_key` atomicamente; retorna `False` se já processado (duplicata)."""
        now = _utc_iso()
        with self._tx_lock, self._conn:
            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO processed_webhook_callbacks (
                    callback_key, channel, episode_id, created_at
                ) VALUES (?, ?, ?, ?)
                """,
                (callback_key, channel, episode_id, now),
            )
            return cur.rowcount == 1
