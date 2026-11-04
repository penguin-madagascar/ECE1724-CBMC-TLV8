#!/usr/bin/env python3
"""Measured Week 1 CBMC runs for the macOS Apple Silicon baseline."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ("include/tlv.h", "src/tlv.c", "verification/harness.c")
GOALS = (
    "cover_parser_call", "cover_normal_return", "cover_empty_null",
    "cover_empty_nonnull", "cover_truncated_header", "cover_truncated_value",
    "cover_success_zero_length", "cover_success_nonzero_length",
    "cover_success_trailing_data",
)


def evaluate(mode: str, data: list, exitcode: int) -> tuple[str, dict]:
    """Accept only explicit, complete successful properties or coverage goals."""
    key = "result" if mode == "verify" else "goals"
    entries = [item for record in data for item in record.get(key, [])]
    counts = dict(Counter(item.get("status", "missing") for item in entries))
    if mode == "verify":
        complete = any(".unwind." in item.get("property", "")
                       or item.get("propertyClass") == "unwind" for item in entries)
        statuses = [record["cProverStatus"] for record in data if "cProverStatus" in record]
        success = (complete and bool(statuses) and all(s == "success" for s in statuses)
                   and all(item.get("status") == "SUCCESS" for item in entries))
    else:
        success = all(item.get("status") == "satisfied" for item in entries)
        if mode == "cover":
            identifiers = {item.get("goal") for item in entries}
            success = success and identifiers == {
                f"harness.coverage.{index}" for index in range(1, len(GOALS) + 1)}
    return ("passed" if exitcode == 0 and entries and success else "failed", counts)


def command(mode: str, bound: int, cbmc: str) -> list[str]:
    argv = [cbmc, "src/tlv.c", "verification/harness.c", "-I", "include",
            "--function", "harness", f"-DMAX_INPUT={bound}", "--c11",
            "--arch", "arm64", "--os", "macos", "--unwind", "17", "--json-ui"]
    if mode == "verify":
        argv += ["--bounds-check", "--pointer-check", "--pointer-overflow-check",
                 "--signed-overflow-check", "--unsigned-overflow-check",
                 "--div-by-zero-check", "--undefined-shift-check",
                 "--unwinding-assertions", "--trace"]
    else:
        if mode == "cover":
            argv.append("-DENABLE_COVERAGE")
        else:
            argv.append("--no-built-in-assertions")
        argv += ["--cover", "cover" if mode == "cover" else "assume",
                 "--no-unwinding-assertions"]
    return argv


def measure(argv: list[str], stdout: Path, stderr: Path, timeout: float) -> dict:
    """Reap exactly this child and retain per-child resource use (Darwin RSS bytes)."""
    def alarm_handler(signum, frame):
        raise TimeoutError("CBMC timeout")

    old_handler = signal.signal(signal.SIGALRM, alarm_handler)
    started = time.monotonic()
    timed_out = False
    try:
        with stdout.open("wb") as out, stderr.open("wb") as err:
            process = subprocess.Popen(argv, cwd=ROOT, stdout=out, stderr=err,
                                       start_new_session=True)
            signal.setitimer(signal.ITIMER_REAL, timeout)
            try:
                _, status, usage = os.wait4(process.pid, 0)
            except TimeoutError:
                timed_out = True
                os.killpg(process.pid, signal.SIGKILL)
                _, status, usage = os.wait4(process.pid, 0)
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
            process.returncode = os.waitstatus_to_exitcode(status)
    finally:
        signal.signal(signal.SIGALRM, old_handler)
    return {"exitcode": process.returncode, "timeout": timed_out,
            "wall_seconds": time.monotonic() - started,
            "user_seconds": usage.ru_utime, "system_seconds": usage.ru_stime,
            "peak_rss_bytes": usage.ru_maxrss}


def output(argv: list[str]) -> str:
    return subprocess.check_output(argv, cwd=ROOT, text=True).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("verify", "cover", "assumptions"))
    parser.add_argument("--cbmc", default="cbmc")
    parser.add_argument("--timeout", type=float, default=60)
    args = parser.parse_args()
    if not 0 < args.timeout < float("inf"):
        parser.error("--timeout must be positive finite seconds")
    metadata = {
        "cbmc": output([args.cbmc, "--version"]),
        "clang": output([os.environ.get("CC", "clang"), "--version"]),
        "python": sys.version, "os": platform.platform(), "arch": platform.machine(),
        "git_head": output(["git", "rev-parse", "HEAD"]),
        "git_dirty": bool(output(["git", "status", "--porcelain"])),
        "sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                   for name in INPUTS},
    }
    destination = ROOT / "results/week1"
    destination.mkdir(parents=True, exist_ok=True)
    runs = []
    for bound in (8, 16):
        log = destination / f"{args.mode}-{bound}.json"
        argv = command(args.mode, bound, args.cbmc)
        run = {"bound": bound, "unwind": 17, "argv": argv,
               **measure(argv, log, log.with_suffix(".stderr"), args.timeout)}
        if run["timeout"]:
            verdict, counts = "unresolved", {}
        else:
            verdict, counts = evaluate(args.mode, json.loads(log.read_text()), run["exitcode"])
        if args.mode == "cover":
            run["named_goals"] = {f"harness.coverage.{index}": name
                                  for index, name in enumerate(GOALS, 1)}
        run.update(verdict=verdict, status_counts=counts, log=str(log.relative_to(ROOT)))
        runs.append(run)
        print(f"{args.mode} N={bound}: {verdict} {counts}; "
              f"{run['wall_seconds']:.3f}s RSS={run['peak_rss_bytes']} bytes; {run['log']}")
    (destination / f"{args.mode}-summary.json").write_text(
        json.dumps({"metadata": metadata, "runs": runs}, indent=2) + "\n")
    return int(any(run["verdict"] != "passed" for run in runs))


if __name__ == "__main__":
    sys.exit(main())
