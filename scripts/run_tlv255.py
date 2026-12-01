#!/usr/bin/env python3
"""Verify single-record Osmocom TLV8 decoding at the 255-byte payload boundary."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_cbmc as runner
from run_sequences import key, save

BOUND = 257
LENGTHS = (256, 257)
MODES = ("verify", "cover", "assumptions")
TIMEOUT = 600
MEMORY = 8 * 1024 ** 3
MODEL = {"arch": "arm64", "os": "linux"}
CONFIG = dict(target="osmo-one", profile="tlv8", capacity=1, case="tlv255", bound=BOUND,
              strategy="default")
GOALS = runner.cover_goal_names("osmo-one", "tlv8", 1, "tlv255")


def configurations(partitioned: bool) -> list[dict]:
    if partitioned:
        return [{**CONFIG, "exact_length": length} for length in LENGTHS]
    return [CONFIG.copy()]


def hashes(paths) -> dict:
    return {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


def source_provenance(source: Path) -> dict:
    return {"source": str(source.resolve()), "model": MODEL,
            "sha256": hashes(runner.source_inputs("osmo-one", source))}


def matches(config: dict, run: dict, mode: str, provenance: dict) -> bool:
    domain = {name: config.get(name) for name in ("exact_length", "query_slot", "null_kind")}
    return (key(run) == key(config) and run.get("mode") == mode
            and run.get("domain", domain) == domain
            and run.get("model") == provenance.get("model") == MODEL
            and bool(provenance.get("source")) and run.get("source") == provenance["source"]
            and bool(provenance.get("sha256")) and run.get("sha256") == provenance["sha256"])


def complete_cover(run: dict) -> bool:
    named, covered = run.get("named_goals"), run.get("covered_names")
    return (run.get("coverage_complete") is True and isinstance(named, dict)
            and all(isinstance(identifier, str) and identifier and isinstance(name, str)
                    for identifier, name in named.items())
            and len(named) == len(GOALS) and set(named.values()) == GOALS
            and isinstance(covered, list) and all(isinstance(name, str) and name in GOALS for name in covered)
            and len(set(covered)) == len(covered)
            and run.get("verdict") == ("passed" if set(covered) == GOALS else "failed"))


def resource_limited(run: dict) -> bool:
    manifest = run.get("property_manifest", {})
    return (run.get("timeout") is True or run.get("exitcode") == -signal.SIGKILL
            or manifest.get("timeout") is True or manifest.get("exitcode") == -signal.SIGKILL)


def aggregate(mode: str, runs: list[dict], *, partitioned: bool, provenance: dict) -> dict:
    """Only the combined run or the two distinct fixed-length runs exhaust this domain."""
    expected = {key(config): config for config in configurations(partitioned)}
    result = {"method": "partitioned" if partitioned else "combined", "verdict": "unresolved"}
    if (len(runs) != len(expected) or {key(run) for run in runs} != set(expected)
            or not all(matches(expected[key(run)], run, mode, provenance) for run in runs)):
        return {**result, "reason": "inconsistent configuration or provenance"}
    if mode != "cover" and any(run.get("verdict") == "failed" for run in runs):
        return {**result, "verdict": "failed", "reason": f"failed {mode} check"}
    unresolved = [run for run in runs if run.get("verdict") == "unresolved"]
    if unresolved:
        if all(resource_limited(run) for run in unresolved):
            return {**result, "reason": "timeout or SIGKILL", "resource_limited": True}
        return {**result, "reason": "incomplete measurement"}
    if any(run.get("timeout") is not False or run.get("exitcode") != 0 for run in runs):
        return {**result, "reason": "incomplete measurement"}
    if mode == "cover":
        if not all(complete_cover(run) for run in runs):
            return {**result, "reason": "incomplete coverage census"}
        covered = set().union(*(run["covered_names"] for run in runs))
        result.update(covered_names=sorted(covered), missing=sorted(GOALS - covered))
        if covered != GOALS:
            return {**result, "verdict": "failed", "reason": "unmet coverage obligation"}
    elif not all(run.get("verdict") == "passed" for run in runs):
        return {**result, "reason": "incomplete measurement"}
    return {**result, "verdict": "passed"}


def run_suite(destination: Path, *, cbmc: str = "cbmc", timeout: float = TIMEOUT,
              source: Path = runner.UPSTREAM, executor=None, provenance=None) -> dict:
    execute = executor or runner.run_configuration
    if provenance is None:
        provenance = source_provenance(source)
    destination.mkdir(parents=True, exist_ok=True)
    entries = {(mode, config.get("exact_length")): {"mode": mode, "config": config,
                                                    "status": "not_attempted"}
               for mode in MODES for partitioned in (False, True)
               for config in configurations(partitioned)}
    summary = {"schema": 1, "verdict": "unresolved", "manifest": list(entries.values()),
               "modes": {mode: {"verdict": "not_attempted", "method": None} for mode in MODES}}
    save(destination, summary)
    for partitioned in (False, True):
        for mode in MODES:
            if partitioned and not summary["modes"][mode].get("resource_limited"):
                continue
            runs = []
            for config in configurations(partitioned):
                entry = entries[mode, config.get("exact_length")]
                folder = destination / mode
                folder.mkdir(exist_ok=True)
                entry["status"] = "running"
                save(destination, summary)
                print(f"{mode} {config}", flush=True)
                run = execute(mode, config, cbmc=cbmc, timeout=timeout, destination=folder, source=source)
                entry.update(status="attempted", result=run)
                runs.append(run)
                print(f"  {run['verdict']}", flush=True)
                # A failed assertion or assumption in any leaf must survive a missing sibling.
                if mode != "cover" and run.get("verdict") == "failed":
                    summary["modes"][mode] = {"verdict": "failed", "reason": f"failed {mode} check",
                                              "method": "partitioned" if partitioned else "combined"}
                    summary.update(verdict="failed", failure=run)
                    save(destination, summary)
                    return summary
                save(destination, summary)
            outcome = aggregate(mode, runs, partitioned=partitioned, provenance=provenance)
            summary["modes"][mode] = outcome
            if outcome["verdict"] == "failed":
                summary.update(verdict="failed", failure={**outcome, "mode": mode})
                save(destination, summary)
                return summary
            save(destination, summary)
    if all(outcome["verdict"] == "passed" for outcome in summary["modes"].values()):
        summary["verdict"] = "passed"
    save(destination, summary)
    return summary


def preflight(system: str, arch: str, actual_memory: int | None, swap: int | None) -> str | None:
    if system != "Linux" or arch not in ("aarch64", "arm64"):
        return "The TLV255 study requires Linux arm64"
    if actual_memory != MEMORY or swap != 0:
        return "The TLV255 study requires an 8 GiB cgroup memory limit and zero swap"
    return None


def cgroup(name: str) -> str | None:
    path = Path("/sys/fs/cgroup") / name
    return path.read_text().strip() if path.is_file() else None


def limit(name: str) -> int | None:
    value = cgroup(name)
    return int(value) if value and value.isdigit() else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cbmc", default="cbmc")
    args = parser.parse_args()
    destination = runner.unique_destination("tlv255")
    system, arch = platform.system(), platform.machine()
    memory, swap = limit("memory.max"), limit("memory.swap.max")
    error = preflight(system, arch, memory, swap)
    metadata = {"schema": 1, "python": sys.version, "os": platform.platform(), "arch": arch,
                "timeout_seconds": TIMEOUT, "requested_memory_bytes": MEMORY,
                "container_memory_limit_bytes": memory, "container_swap_limit_bytes": swap,
                "physical_memory_bytes": (os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
                                          if system == "Linux" else None),
                "container_image_id": os.environ.get("TLV255_IMAGE_ID"),
                "memory_events_start": cgroup("memory.events"), "preflight_error": error}
    metadata_file = destination / "metadata.json"
    metadata_file.write_text(json.dumps(metadata, indent=2) + "\n")
    if error:
        print(error, file=sys.stderr)
        return 1
    compiler = os.environ.get("CC", "cc")
    provenance = source_provenance(runner.UPSTREAM)
    tools = [Path(__file__).resolve(), Path(runner.__file__), runner.ROOT / "scripts/run_sequences.py",
             runner.ROOT / "scripts/build_upstream.py", runner.ROOT / "Makefile", runner.ROOT / "Dockerfile",
             Path(shutil.which(args.cbmc) or args.cbmc), Path(shutil.which(compiler) or compiler)]
    metadata.update(cbmc=runner.output([args.cbmc, "--version"]), compiler=runner.output([compiler, "--version"]),
                    git_head=runner.output(["git", "rev-parse", "HEAD"]),
                    git_dirty=bool(runner.output(["git", "status", "--porcelain"])),
                    upstream_commit=runner.upstream_commit(), tool_sha256=hashes(tools),
                    source=provenance["source"], source_sha256=provenance["sha256"], model=MODEL)
    metadata_file.write_text(json.dumps(metadata, indent=2) + "\n")
    try:
        summary = run_suite(destination, cbmc=args.cbmc, provenance=provenance)
        if hashes(tools) != metadata["tool_sha256"] or source_provenance(runner.UPSTREAM) != provenance:
            summary["provenance_error"] = "source or tool changed during suite"
            if summary["verdict"] != "failed":
                summary["verdict"] = "unresolved"
            save(destination, summary)
    finally:
        metadata["memory_events_end"] = cgroup("memory.events")
        metadata_file.write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"TLV255 boundary: {summary['verdict']}, {destination / 'summary.json'}", flush=True)
    return int(summary["verdict"] != "passed")


if __name__ == "__main__":
    sys.exit(main())
