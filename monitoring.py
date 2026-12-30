"""
monitoring.py - Buffer de histórico em memória para monitoramento em tempo real.
Não simula sensores inexistentes: métricas indisponíveis permanecem como None.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class MonitorSample:
    timestamp: float
    time_label: str
    cpu_percent: float
    ram_percent: float
    gpu_percent: float | None = None
    cpu_temp_c: float | None = None
    gpu_temp_c: float | None = None
    disk_mb_s: float | None = None


class SessionMonitorStore:
    """Armazena até 1800 amostras da sessão atual (ex: 1h a cada 2s)."""

    def __init__(self, max_samples: int = 1800) -> None:
        self._samples: deque[MonitorSample] = deque(maxlen=max_samples)
        self._last_disk_bytes: int | None = None
        self._last_disk_ts: float | None = None

    def record_from_metrics(self, metrics: dict[str, Any]) -> MonitorSample:
        now = time.time()
        label = datetime.fromtimestamp(now).strftime("%H:%M:%S")

        disk_mb_s: float | None = None
        disk_total_bytes = metrics.get("disk_io_bytes")
        if isinstance(disk_total_bytes, (int, float)):
            if self._last_disk_bytes is not None and self._last_disk_ts is not None:
                dt = max(0.2, now - self._last_disk_ts)
                delta = max(0.0, float(disk_total_bytes) - float(self._last_disk_bytes))
                disk_mb_s = round(delta / (1024.0 * 1024.0) / dt, 2)
            self._last_disk_bytes = int(disk_total_bytes)
            self._last_disk_ts = now

        sample = MonitorSample(
            timestamp=now,
            time_label=label,
            cpu_percent=float(metrics.get("cpu_percent") or 0.0),
            ram_percent=float(metrics.get("ram_percent") or 0.0),
            gpu_percent=metrics.get("gpu_percent"),
            cpu_temp_c=metrics.get("cpu_temp_c"),
            gpu_temp_c=metrics.get("gpu_temp_c"),
            disk_mb_s=disk_mb_s,
        )
        self._samples.append(sample)
        return sample

    def get_samples(self, window_seconds: int = 300) -> list[MonitorSample]:
        if not self._samples:
            return []
        cutoff = time.time() - max(30, window_seconds)
        filtered = [s for s in self._samples if s.timestamp >= cutoff]
        return filtered if filtered else list(self._samples)[-30:]

    def clear(self) -> None:
        self._samples.clear()
        self._last_disk_bytes = None
        self._last_disk_ts = None

    @property
    def count(self) -> int:
        return len(self._samples)
