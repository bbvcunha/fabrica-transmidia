"""Controle de concorrência pesada (`R-05`: `max_concurrent_heavy_jobs = 1`) e timeouts FFmpeg.

Impede contenção de RAM/CPU/disco quando `WIP = 2` serializando execuções pesadas locais
(`FFmpeg`, `WhisperX`, `DINOv2`/`CLIP`) entre threads concorrentes, mantendo reentrância segura
dentro da mesma thread para chamadas compostas (ex.: `assemble_final_master` -> `normalize`).
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager

DEFAULT_MAX_CONCURRENT_HEAVY_JOBS = 1
DEFAULT_FFMPEG_TIMEOUT_SEC = 300.0
DEFAULT_FFPROBE_TIMEOUT_SEC = 30.0


def _read_positive_int_env(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        parsed = int(raw)
        return parsed if parsed >= 1 else default
    except ValueError:
        return default


def _read_positive_float_env(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        parsed = float(raw)
        return parsed if parsed > 0.0 else default
    except ValueError:
        return default


def get_ffmpeg_timeout_sec(override: float | None = None) -> float:
    """Retorna timeout explícito em segundos para execuções `ffmpeg`."""
    if override is not None:
        if override <= 0.0:
            raise ValueError(f"Timeout FFmpeg deve ser > 0 (recebido {override}).")
        return float(override)
    return _read_positive_float_env("FFMPEG_TIMEOUT_SEC", DEFAULT_FFMPEG_TIMEOUT_SEC)


def get_ffprobe_timeout_sec(override: float | None = None) -> float:
    """Retorna timeout explícito em segundos para execuções `ffprobe`."""
    if override is not None:
        if override <= 0.0:
            raise ValueError(f"Timeout FFprobe deve ser > 0 (recebido {override}).")
        return float(override)
    return _read_positive_float_env("FFPROBE_TIMEOUT_SEC", DEFAULT_FFPROBE_TIMEOUT_SEC)


class HeavyJobLimiter:
    """Semáforo global reentrante por thread para limitar jobs pesados locais (`R-05`)."""

    def __init__(self, max_concurrent: int = DEFAULT_MAX_CONCURRENT_HEAVY_JOBS) -> None:
        if max_concurrent < 1:
            raise ValueError(f"max_concurrent deve ser >= 1 (recebido {max_concurrent}).")
        self._max_concurrent = max_concurrent
        self._semaphore = threading.BoundedSemaphore(value=max_concurrent)
        self._metrics_lock = threading.Lock()
        self._thread_local = threading.local()
        self._active_count = 0
        self._peak_concurrent = 0
        self._total_acquisitions = 0

    @property
    def max_concurrent(self) -> int:
        return self._max_concurrent

    @property
    def active_count(self) -> int:
        with self._metrics_lock:
            return self._active_count

    @property
    def peak_concurrent(self) -> int:
        with self._metrics_lock:
            return self._peak_concurrent

    @property
    def total_acquisitions(self) -> int:
        with self._metrics_lock:
            return self._total_acquisitions

    def reset_metrics(self) -> None:
        """Zera contadores de telemetria (útil em testes determinísticos)."""
        with self._metrics_lock:
            self._peak_concurrent = self._active_count
            self._total_acquisitions = 0

    @contextmanager
    def acquire(
        self,
        job_name: str,
        *,
        timeout_sec: float | None = None,
    ) -> Iterator[None]:
        """Adquire slot pesado (reentrante na mesma thread, bloqueante entre threads)."""
        depth = int(getattr(self._thread_local, "depth", 0))
        if depth > 0:
            self._thread_local.depth = depth + 1
            try:
                yield
            finally:
                self._thread_local.depth = depth
            return

        acquired = (
            self._semaphore.acquire(timeout=timeout_sec)
            if timeout_sec is not None
            else self._semaphore.acquire()
        )
        if not acquired:
            raise TimeoutError(
                f"Timeout ({timeout_sec}s) aguardando slot pesado para '{job_name}' "
                f"(max_concurrent_heavy_jobs={self._max_concurrent})."
            )

        self._thread_local.depth = 1
        with self._metrics_lock:
            self._active_count += 1
            self._total_acquisitions += 1
            if self._active_count > self._peak_concurrent:
                self._peak_concurrent = self._active_count
        try:
            yield
        finally:
            self._thread_local.depth = 0
            with self._metrics_lock:
                self._active_count -= 1
            self._semaphore.release()


_GLOBAL_HEAVY_JOB_LIMITER = HeavyJobLimiter(
    max_concurrent=_read_positive_int_env(
        "MAX_CONCURRENT_HEAVY_JOBS",
        DEFAULT_MAX_CONCURRENT_HEAVY_JOBS,
    )
)


def get_heavy_job_limiter() -> HeavyJobLimiter:
    """Retorna a instância global do semáforo `max_concurrent_heavy_jobs` (`R-05`)."""
    return _GLOBAL_HEAVY_JOB_LIMITER


@contextmanager
def acquire_heavy_job_slot(
    job_name: str,
    *,
    timeout_sec: float | None = None,
) -> Iterator[None]:
    """Adquire o semáforo global `max_concurrent_heavy_jobs = 1` para FFmpeg/WhisperX/DINOv2."""
    with _GLOBAL_HEAVY_JOB_LIMITER.acquire(job_name, timeout_sec=timeout_sec):
        yield
