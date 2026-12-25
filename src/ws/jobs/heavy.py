"""Start long, heavy jobs (training, matches) so that together they never fill this PC.

  heavy-job run NAME --cores N --memory MB [--minutes M] [--wait] -- COMMAND...
  heavy-job status

Each job states what it needs. It starts only if it fits next to the other heavy jobs and
what the PC is doing right now; otherwise the command says why (exit 3) or, with --wait,
tries again until it fits. It then runs as a systemd user service in heavy.slice:
capped at the cores and memory it stated (over its memory it is stopped, nothing else is),
at low priority, with all heavy jobs together capped too. A log-only service, so it
outlives the session: `journalctl --user -u NAME`, stop with `systemctl --user stop NAME`.
"""

from __future__ import annotations

import argparse
import fcntl
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

SLICE = "heavy.slice"
RESERVE_CORES = 6  # left for agents, their tests and the person using the PC
RESERVE_MB = 1200  # must still be available once the job uses all it asked for
MEMORY_SHARE = 0.45  # of all memory, for every heavy job together


@dataclass
class Job:
    name: str
    cores: float
    memory: int  # cap, MB
    used: int = 0  # now, MB


def budget(cpus: int, total_mb: int) -> tuple[int, int]:
    return max(1, cpus - RESERVE_CORES), int(total_mb * MEMORY_SHARE)


def reasons(
    cores: float,
    memory: int,
    jobs: list[Job],
    *,
    cpus: int,
    total_mb: int,
    available_mb: int,
    load: float,
) -> list[str]:
    """Why a job doesn't fit now; empty when it does."""
    max_cores, max_memory = budget(cpus, total_mb)
    found = []
    taken = sum(j.cores for j in jobs)
    if taken + cores > max_cores:
        found.append(f"needs {cores:g} cores, {max_cores - taken:g} of {max_cores} left")
    taken_mb = sum(j.memory for j in jobs)
    if taken_mb + memory > max_memory:
        found.append(f"needs {memory} MB, {max_memory - taken_mb} of {max_memory} MB left")
    # Heavy jobs that haven't grown to their cap yet will still take that memory.
    growth = sum(max(0, j.memory - j.used) for j in jobs)
    left = available_mb - growth - memory
    if left < RESERVE_MB:
        found.append(f"would leave {left} MB available, at least {RESERVE_MB} must stay")
    # Load also counts work started outside this tool.
    if load + cores > cpus + 1:
        found.append(f"the PC is busy: load {load:.0f} of {cpus} threads")
    return found


def parse_jobs(text: str) -> list[Job]:
    """Jobs from `systemctl show` blocks."""
    jobs = []
    for block in text.strip().split("\n\n"):
        p = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        if p.get("Slice") != SLICE or p.get("ActiveState") not in ("active", "activating"):
            continue
        used = p.get("MemoryCurrent", "")
        jobs.append(
            Job(
                p["Id"].removesuffix(".service"),
                _seconds(p.get("CPUQuotaPerSecUSec", "")),
                int(p["MemoryMax"]) >> 20 if p.get("MemoryMax", "").isdigit() else 0,
                int(used) >> 20 if used.isdigit() else 0,
            )
        )
    return jobs


def _seconds(text: str) -> float:
    """systemd's time format: "4s", "1.500000s", "500ms", "1min 2s"."""
    unit = {"min": 60, "s": 1, "ms": 0.001}
    return sum(float(n) * unit[u] for n, u in re.findall(r"([\d.]+)(min|ms|s)", text))


def running_jobs() -> list[Job]:
    out = subprocess.run(
        ["systemctl", "--user", "show", "*.service", "--property"]
        + ["Id,Slice,ActiveState,MemoryCurrent,MemoryMax,CPUQuotaPerSecUSec"],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout
    return parse_jobs(out)


def pc_now() -> dict:
    info = dict(re.findall(r"^(\w+):\s+(\d+)", Path("/proc/meminfo").read_text(), re.M))
    return {
        "cpus": os.cpu_count() or 1,
        "total_mb": int(info["MemTotal"]) >> 10,
        "available_mb": int(info["MemAvailable"]) >> 10,
        "load": os.getloadavg()[0],
    }


def start_command(args: argparse.Namespace) -> list[str]:
    limits = {
        "CPUQuota": f"{int(args.cores * 100)}%",
        "MemoryMax": f"{args.memory}M",
        "MemorySwapMax": "256M",
        "Nice": "10",
        "CPUWeight": "20",
    }
    if args.minutes:
        limits["RuntimeMaxSec"] = f"{args.minutes}min"
    command = ["systemd-run", "--user", "--collect", f"--slice={SLICE}", f"--unit={args.name}"]
    command += ["--same-dir", f"--setenv=PATH={os.environ.get('PATH', '')}"]
    # Number libraries otherwise start one thread per CPU and fight over the quota.
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        command.append(f"--setenv={name}={os.environ.get(name, '1')}")
    command += [f"--property={k}={v}" for k, v in limits.items()]
    return [*command, "--", *args.command]


def run(args: argparse.Namespace) -> int:
    lock = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "heavy-job.lock"
    said = None
    while True:
        # One at a time, so two starters can't both take the same room.
        with lock.open("w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            pc = pc_now()
            why = reasons(args.cores, args.memory, running_jobs(), **pc)
            if not why:
                cap = budget(pc["cpus"], pc["total_mb"])[1]
                subprocess.run(
                    ["systemctl", "--user", "set-property", "--runtime", SLICE]
                    + [f"MemoryMax={cap}M", "CPUWeight=20"],
                    check=True,
                )
                return subprocess.run(start_command(args)).returncode
        limits = budget(pc["cpus"], pc["total_mb"])
        if not args.wait or args.cores > limits[0] or args.memory > limits[1]:
            print(f"not started: {'; '.join(why)}", file=sys.stderr)
            return 3
        if why != said:
            print(f"waiting: {'; '.join(why)}", flush=True)
            said = why
        time.sleep(30)


def status() -> int:
    pc, jobs = pc_now(), running_jobs()
    cores, memory = budget(pc["cpus"], pc["total_mb"])
    for j in jobs:
        print(f"{j.name}: {j.cores:g} cores, {j.used} of {j.memory} MB")
    print(
        f"left for heavy jobs: {cores - sum(j.cores for j in jobs):g} of {cores} cores, "
        f"{memory - sum(j.memory for j in jobs)} of {memory} MB"
    )
    print(f"PC: load {pc['load']:.0f} of {pc['cpus']}, {pc['available_mb']} MB available")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="heavy-job", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="action", required=True)
    start = sub.add_parser("run", help="start a job if it fits")
    start.add_argument("name")
    start.add_argument("--cores", type=float, required=True)
    start.add_argument("--memory", type=int, required=True, help="most it may use, MB")
    start.add_argument("--minutes", type=int, help="stop it after this long")
    start.add_argument("--wait", action="store_true", help="wait until it fits")
    start.add_argument("command", nargs="+")
    sub.add_parser("status", help="heavy jobs and the room left")
    args = parser.parse_args(argv)
    if args.action == "status":
        return status()
    if args.cores <= 0 or args.memory <= 0:
        parser.error("--cores and --memory must be above 0")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
