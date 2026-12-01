#!/usr/bin/env python3
"""Verify arbitrary record sequences over the unmodified complete Osmocom source."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_cbmc as runner

STRATEGIES = ("default", "slice", "fields256", "arrays")
PROFILES = ("tlv8", "ns-ipv4")
CONFIG_KEYS = ("target", "profile", "capacity", "case", "bound", "strategy",
               "exact_length", "query_slot", "null_kind")


def configuration(profile: str, capacity: int, bound: int, strategy: str) -> dict:
    return dict(target="osmo-sequence", profile=profile, capacity=capacity,
                case="arbitrary", bound=bound, strategy=strategy)


def partition_configs(profile: str, capacity: int, bound: int, strategy: str) -> list[dict]:
    return [{**configuration(profile, capacity, length, strategy), "exact_length": length,
             "query_slot": slot, "null_kind": kind}
            for length in range(bound + 1) for slot in range(capacity)
            for kind in (("null", "nonnull") if length == 0 else (None,))]


def key(config: dict) -> tuple:
    return tuple(config.get(name) for name in CONFIG_KEYS)


def identity(run: dict) -> str:
    return json.dumps({name: run.get(name) for name in ("sha256", "source", "model", "strategy")}, sort_keys=True)


def valid_runs(configs: list[dict], runs: list[dict], mode: str) -> bool:
    expected = Counter(key(config) for config in configs)
    return (bool(configs) and all(count == 1 for count in expected.values())
            and Counter(key(run) for run in runs) == expected
            and len({identity(run) for run in runs}) == 1
            and all(run.get("mode") == mode and run.get("sha256") and run.get("source")
                    and run.get("model") == {"arch": "arm64", "os": "linux"}
                    and not run.get("timeout", True) for run in runs))


def valid_domain(configs: list[dict], runs: list[dict], mode: str, profile: str,
                 capacity: int, bound: int, strategy: str, partitioned: bool) -> bool:
    expected = (partition_configs(profile, capacity, bound, strategy) if partitioned else
                [configuration(profile, capacity, bound, strategy)])
    return (Counter(key(config) for config in configs) == Counter(key(config) for config in expected)
            and valid_runs(expected, runs, mode))


def expected_goals(profile: str, capacity: int, bound: int) -> set[str]:
    minimum = {"call": 0, "return": 0, "success": 0, "empty_null": 0, "empty_nonnull": 0,
               "header": 1, "value": 2 if profile == "tlv8" else 1, "unknown": 1,
               "one": 2, "first_error": 1, "prefix_error": 3, "multiple": 4,
               "mixed": 4, "duplicate": 4, "dropped": 2 * (capacity + 1), "second_slot": 4}
    universe = runner.cover_goal_names("osmo-sequence", profile, capacity, "arbitrary")
    return {name for name in universe if minimum[name.removeprefix("cover_sequence_")] <= bound}


def coverage(configs: list[dict], runs: list[dict], profile: str, capacity: int, bound: int) -> dict:
    universe = runner.cover_goal_names("osmo-sequence", profile, capacity, "arbitrary")
    expected = expected_goals(profile, capacity, bound)
    covered = set().union(*(set(run.get("covered_names", [])) for run in runs))
    complete = (bool(configs) and valid_domain(configs, runs, "cover", profile, capacity, bound,
                                             configs[0]["strategy"], "exact_length" in configs[0]) and
                all(run.get("coverage_complete") and run.get("exitcode") in (0, 10) for run in runs))
    return {"verdict": "passed" if complete and expected <= covered else "unresolved",
            "covered": sorted(covered), "missing": sorted(expected - covered),
            "outside_bound": sorted(universe - expected), "census_complete": complete}


def save(destination: Path, summary: dict) -> None:
    temporary = destination / "summary.tmp"
    temporary.write_text(json.dumps(summary, indent=2) + "\n")
    temporary.replace(destination / "summary.json")


def run_suite(destination: Path, *, cbmc: str = "cbmc", timeout: float = 600,
              source: Path = runner.UPSTREAM, max_bound: int = 16, executor=None) -> dict:
    """Persist the whole possible manifest first; reuse only this invocation's entries."""
    execute = executor or runner.run_configuration
    destination.mkdir(parents=True, exist_ok=True)
    bounds = [bound for bound in (8, 16) if bound <= max_bound] or [max_bound]
    summary = {"schema": 1, "requested_bounds": bounds, "max_bound": max_bound,
               "selected_strategy": None, "pilots": [], "domains": [],
               "manifest": [], "verdict": "unresolved"}
    entries = {}
    for strategy in STRATEGIES:
        for profile in PROFILES:
            for capacity in (1, 2):
                configs = [configuration(profile, capacity, bound, strategy) for bound in sorted(set(bounds + [8]))]
                configs += partition_configs(profile, capacity, max_bound, strategy)
                for config in configs:
                    for mode in ("verify", "cover", "assumptions"):
                        entry = {"mode": mode, "config": config, "status": "not_attempted"}
                        entries[(mode, key(config))] = entry
                        summary["manifest"].append(entry)
    save(destination, summary)
    provenance = None
    input_paths = ([] if executor else runner.source_inputs("osmo-sequence", source))
    input_paths += [Path(__file__), Path(runner.__file__)]
    input_hashes = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in input_paths}

    def run(mode, config):
        nonlocal provenance
        entry = entries[(mode, key(config))]
        changed = any(hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest
                      for path, digest in input_hashes.items())
        if changed:
            raise RuntimeError("source or runner changed during suite; cached results cannot be reused")
        if entry["status"] != "not_attempted":
            return entry["result"]
        folder = destination / mode
        folder.mkdir(exist_ok=True)
        entry["status"] = "running"
        save(destination, summary)
        print(f"{mode} {config}", flush=True)
        result = execute(mode, config, cbmc=cbmc, timeout=timeout, destination=folder, source=source)
        # Strategies differ deliberately; all other provenance must remain identical.
        current = {name: result.get(name) for name in ("sha256", "source", "model")}
        if provenance is None:
            provenance = current
        if current != provenance or not valid_runs([config], [result], mode):
            result = {**result, "verdict": "failed" if result["verdict"] == "failed" else "unresolved", "coverage_complete": False,
                      "aggregation_error": "inconsistent or incomplete run provenance"}
        entry.update(status="attempted", result=result)
        save(destination, summary)
        print(f"  {result['verdict']}", flush=True)
        return result

    def failed(result):
        if result["verdict"] == "failed":
            summary["verdict"] = "failed"
            summary["failure"] = result
            save(destination, summary)
            return True
        return False

    for strategy in STRATEGIES:
        pilot = {"strategy": strategy, "runs": []}
        summary["pilots"].append(pilot)
        for profile in PROFILES:
            result = run("verify", configuration(profile, 2, 8, strategy))
            pilot["runs"].append(result)
            if failed(result):
                return summary
            if result["verdict"] != "passed":
                break
        if len(pilot["runs"]) == 2 and all(r["verdict"] == "passed" for r in pilot["runs"]):
            summary["selected_strategy"] = strategy
            break
    strategy = summary["selected_strategy"] or "slice"
    summary["selected_strategy"] = strategy
    for profile in PROFILES:
        for capacity in (1, 2):
            domain = {"profile": profile, "capacity": capacity, "full_bounds": [],
                      "partition_bound": None, "proven_bound": None, "checks": [],
                      "completed_checkpoints": []}
            summary["domains"].append(domain)
            achieved = []
            for bound in bounds:
                config = configuration(profile, capacity, bound, strategy)
                result = run("verify", config)
                if failed(result):
                    return summary
                if result["verdict"] == "passed":
                    domain["full_bounds"].append(bound)
                    domain["proven_bound"] = bound
                    achieved.append((bound, [config]))
                    continue
                # Complete all lengths of a prefix before reporting it as proved.
                leaves = partition_configs(profile, capacity, max_bound, strategy)
                completed = []
                stopped = False
                for length in range(max_bound + 1):
                    same_length = [leaf for leaf in leaves if leaf["exact_length"] == length]
                    for leaf in same_length:
                        result = run("verify", leaf)
                        if failed(result):
                            return summary
                        if result["verdict"] != "passed":
                            stopped = True
                            break
                    if stopped:
                        break
                    completed.extend(same_length)
                    domain["partition_bound"] = length
                    if length in (0, 1, 2, 3, 4, 6, 8, 16):
                        domain["completed_checkpoints"].append(length)
                if completed:
                    prefix = domain["partition_bound"]
                    domain["proven_bound"] = max(domain["proven_bound"] or 0, prefix)
                    achieved.append((prefix, completed))
                break
            for bound, configs in achieved:
                covers = [run("cover", config) for config in configs]
                proof = [run("verify", config) for config in configs]
                check = {"bound": bound, "partitioned": "exact_length" in configs[0],
                         "proof": "passed" if valid_domain(configs, proof, "verify", profile, capacity,
                                                               bound, strategy, "exact_length" in configs[0]) and
                         all(r["verdict"] == "passed" for r in proof) else "unresolved",
                         "cover": coverage(configs, covers, profile, capacity, bound),
                         "assumptions": "not_attempted"}
                domain["checks"].append(check)
                assumptions = []
                for config in configs:
                    result = run("assumptions", config)
                    assumptions.append(result)
                    if result["verdict"] == "failed":
                        check["assumptions"] = "failed"
                        domain["verdict"] = "failed"
                        failed(result)
                        return summary
                check["assumptions"] = "passed" if (
                    valid_domain(configs, assumptions, "assumptions", profile, capacity,
                                 bound, strategy, "exact_length" in configs[0]) and
                    all(result["verdict"] == "passed" for result in assumptions)) else "unresolved"
            complete = (any(check["bound"] >= max_bound for check in domain["checks"]) and
                        all(check["proof"] == "passed" and check["cover"]["verdict"] == "passed" and
                            check["assumptions"] == "passed" for check in domain["checks"]))
            domain["verdict"] = "passed" if complete else "unresolved"
            save(destination, summary)
    if all(domain["verdict"] == "passed" for domain in summary["domains"]):
        summary["verdict"] = "passed"
    save(destination, summary)
    return summary


def memory_bytes(value: str) -> int:
    """Convert a Docker memory limit to the bytes reported by cgroup v2."""
    suffix = re.search(r"([kmgtp](?:i?b)?|b)$", value.lower())
    number = value[:suffix.start()] if suffix else value
    power = "bkmgtp".index(suffix[1][0]) if suffix else 0
    try:
        return int(float(number) * 1024 ** power)
    except (ValueError, OverflowError) as exc:
        raise argparse.ArgumentTypeError("expected a byte count or Docker memory size such as 7g") from exc


def preflight(system: str, arch: str, actual_memory: int | None,
              requested_memory: int, swap: int | None, *, page_size: int = 1) -> str | None:
    if system != "Linux" or arch not in ("aarch64", "arm64"):
        return "The sequence study requires the Linux arm64 container"
    if not 0 < requested_memory <= 8 * 1024 ** 3:
        return "requested memory budget must be positive and at most 8 GiB"
    # Linux stores the cap in whole pages, rounding down a non-aligned request.
    if not actual_memory or actual_memory != requested_memory - requested_memory % page_size:
        return "actual finite cgroup memory limit must equal the requested budget in whole pages"
    if swap != 0:
        return "cgroup swap limit must be zero"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cbmc", default="cbmc")
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--max-bound", type=int, choices=(4, 6, 8, 16), default=16)
    parser.add_argument("--source", type=Path, default=runner.UPSTREAM)
    parser.add_argument("--memory-bytes", type=memory_bytes, default=8 * 1024 ** 3)
    args = parser.parse_args()
    if not 0 < args.timeout < float("inf"):
        parser.error("timeout must be positive finite seconds")
    destination = runner.unique_destination("sequences")
    memory_file = Path("/sys/fs/cgroup/memory.max")
    memory = memory_file.read_text().strip() if memory_file.exists() else "max"
    memory_events_file = Path("/sys/fs/cgroup/memory.events")
    swap_file = Path("/sys/fs/cgroup/memory.swap.max")
    swap = swap_file.read_text().strip() if swap_file.exists() else "max"
    page_size = os.sysconf("SC_PAGE_SIZE") if platform.system() == "Linux" else 1
    metadata = {"schema": 1, "python": sys.version, "os": platform.platform(),
                "memory_events_start": memory_events_file.read_text() if memory_events_file.exists() else None,
                "arch": platform.machine(), "timeout_seconds": args.timeout,
                "requested_memory_bytes": args.memory_bytes,
                "container_memory_limit_bytes": int(memory) if memory.isdigit() else None,
                "container_swap_limit_bytes": int(swap) if swap.isdigit() else None,
                "physical_memory_bytes": (page_size * os.sysconf("SC_PHYS_PAGES")
                                          if platform.system() == "Linux" else None),
                "git_head": runner.output(["git", "rev-parse", "HEAD"]),
                "git_dirty": bool(runner.output(["git", "status", "--porcelain"])),
                "upstream_commit": runner.upstream_commit(),
                "source": str(args.source.resolve()),
                "source_sha256": {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                                  for path in runner.source_inputs("osmo-sequence", args.source)},
                "tool_sha256": {str(path.relative_to(runner.ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                for path in (Path(__file__), runner.ROOT / "scripts/run_cbmc.py",
                                             runner.ROOT / "scripts/replay_counterexample.py")}}
    error = preflight(platform.system(), platform.machine(),
                      metadata["container_memory_limit_bytes"], args.memory_bytes,
                      metadata["container_swap_limit_bytes"], page_size=page_size)
    metadata["preflight_error"] = error
    (destination / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    if error:
        print(error, file=sys.stderr)
        return 1
    metadata.update(cbmc=runner.output([args.cbmc, "--version"]),
                    compiler=runner.output([os.environ.get("CC", "cc"), "--version"]))
    (destination / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    summary = run_suite(destination, cbmc=args.cbmc, timeout=args.timeout,
                        source=args.source, max_bound=args.max_bound)
    metadata["memory_events_end"] = memory_events_file.read_text() if memory_events_file.exists() else None
    (destination / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"Sequence verification: {summary['verdict']}; {destination / 'summary.json'}", flush=True)
    return int(summary["verdict"] != "passed")


if __name__ == "__main__":
    sys.exit(main())
