"""Check that a GPU on the shared server is free before training on it.

The Stetson server is shared, and ``olmo-serve`` holds GPU 0. A run starts only if the
chosen GPU has no compute process and little memory in use.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass

FREE_MIB = 1000


@dataclass(frozen=True)
class GpuState:
    index: int
    uuid: str
    used_mib: int
    total_mib: int
    compute_pids: tuple[int, ...]


def parse(gpus_csv: str, apps_csv: str) -> dict[int, GpuState]:
    """Parse ``nvidia-smi`` CSV (noheader, nounits) for GPUs and compute apps."""
    pids: dict[str, list[int]] = {}
    for line in apps_csv.strip().splitlines():
        if line.strip():
            uuid, pid = (x.strip() for x in line.split(",")[:2])
            pids.setdefault(uuid, []).append(int(pid))
    states = {}
    for line in gpus_csv.strip().splitlines():
        index, uuid, used, total = (x.strip() for x in line.split(","))
        states[int(index)] = GpuState(int(index), uuid, int(used), int(total),
                                      tuple(pids.get(uuid, [])))
    return states


def query() -> dict[int, GpuState]:
    def run(args: list[str]) -> str:
        return subprocess.run(["nvidia-smi", *args, "--format=csv,noheader,nounits"],
                              check=True, capture_output=True, text=True).stdout

    return parse(run(["--query-gpu=index,uuid,memory.used,memory.total"]),
                 run(["--query-compute-apps=gpu_uuid,pid"]))


def why_busy(state: GpuState | None, free_mib: int = FREE_MIB) -> str:
    """Empty if the GPU is free; otherwise the reason not to use it."""
    if state is None:
        return "no such GPU"
    if state.compute_pids:
        return f"GPU {state.index} has compute processes {list(state.compute_pids)}"
    if state.used_mib > free_mib:
        return f"GPU {state.index} has {state.used_mib} MiB in use (limit {free_mib})"
    return ""
