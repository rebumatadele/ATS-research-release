"""
Latency & efficiency for O5: p50/p95 per stage, throughput, and (when a
GPU + pynvml are available) energy per query.

Usage
-----
    lat = LatencyProbe()
    for pair in pairs:
        with lat.stage("ner"):
            ...
        with lat.stage("rank"):
            ...
        lat.query_done()
    report = lat.report()   # {"stages": {...}, "end_to_end": {...}, ...}
"""

from __future__ import annotations

import time
from contextlib import contextmanager


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile; p in [0, 100]."""
    if not values:
        raise ValueError("percentile: empty sample")
    s = sorted(values)
    idx = max(0, min(len(s) - 1, round(p / 100.0 * (len(s) - 1))))
    return s[idx]


def summarize(samples_s: list[float]) -> dict:
    return {"n": len(samples_s),
            "p50_ms": percentile(samples_s, 50) * 1000,
            "p95_ms": percentile(samples_s, 95) * 1000,
            "mean_ms": sum(samples_s) / len(samples_s) * 1000,
            "max_ms": max(samples_s) * 1000}


class LatencyProbe:
    def __init__(self) -> None:
        self._stage_samples: dict[str, list[float]] = {}
        self._query_samples: list[float] = []
        self._query_start: float | None = None
        self._nvml = None
        self._energy_start_mj: int | None = None
        try:  # optional — energy only reported when pynvml + GPU exist
            import pynvml
            pynvml.nvmlInit()
            self._nvml = pynvml.nvmlDeviceGetHandleByIndex(0)
            self._energy_start_mj = pynvml.nvmlDeviceGetTotalEnergyConsumption(self._nvml)
        except Exception:
            self._nvml = None

    @contextmanager
    def stage(self, name: str):
        if self._query_start is None:
            self._query_start = time.perf_counter()
        t0 = time.perf_counter()
        try:
            yield
        finally:
            self._stage_samples.setdefault(name, []).append(time.perf_counter() - t0)

    def query_done(self) -> None:
        if self._query_start is not None:
            self._query_samples.append(time.perf_counter() - self._query_start)
            self._query_start = None

    def report(self) -> dict:
        out: dict = {"stages": {k: summarize(v) for k, v in self._stage_samples.items()}}
        if self._query_samples:
            out["end_to_end"] = summarize(self._query_samples)
        if self._nvml is not None and self._query_samples:
            import pynvml
            used_mj = pynvml.nvmlDeviceGetTotalEnergyConsumption(self._nvml) - self._energy_start_mj
            out["gpu_wh"] = used_mj / 3.6e6
            out["gpu_wh_per_1k_queries"] = out["gpu_wh"] / len(self._query_samples) * 1000
        return out
