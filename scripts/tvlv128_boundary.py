#!/usr/bin/env python3
"""Check the complete and truncated NS TvLV128 + TV sequence partitions."""
from collections import Counter
import json
import os
from pathlib import Path

import run_cbmc as runner
from run_tlv255 import cgroup, hashes, source_provenance
from run_sequences import save, valid_runs
from tvlv_equivalence import traced_unwind_properties


CONFIG = dict(target="osmo-sequence", profile="ns-ipv4", case="tvlv128-tv",
              capacity=1, bound=133, strategy="slice")
CONFIGS = [dict(CONFIG, exact_length=n) for n in (132, 133)]
MODES = ("verify", "cover", "assumptions")
TIMEOUT = 600
GOALS = runner.cover_goal_names("osmo-sequence", "ns-ipv4", 1, "tvlv128-tv")


def proof_complete(run: dict) -> bool:
    if run["verdict"] != "passed":
        return False
    data = json.loads((runner.ROOT / run["log"]).read_text())
    manifest = json.loads((runner.ROOT / run["property_manifest"]["log"]).read_text())
    static = runner.static_property_names(manifest)
    names = {item["property"] for record in data for item in record.get("result", [])}
    unwinds = traced_unwind_properties(data)
    return (bool(static) and unwinds is not None and run["required_unwind_properties"] is not None
            and unwinds == set(run["required_unwind_properties"])
            and names == static | unwinds)


def coverage_complete(runs: list[dict]) -> bool:
    if not valid_runs(CONFIGS, runs, "cover"):
        return False
    for run in runs:
        unreachable = "success" if run["exact_length"] == 132 else "truncated"
        if (run["exitcode"] != 0 or not run["coverage_complete"]
                or set(run["covered_names"]) != GOALS - {f"cover_sequence_{unreachable}"}):
            return False
    return True


def assumptions_complete(run: dict) -> bool:
    if run["verdict"] != "passed":
        return False
    data = json.loads((runner.ROOT / run["log"]).read_text())
    functions = Counter(goal["sourceLocation"]["function"] for record in data
                        for goal in record.get("goals", []))
    # The runner checks before/after pairs. Four assumptions define the input
    # and allocation, and one selects the valid output slot.
    return functions == {"make_input": 8, "harness_sequence": 2}


def main() -> int:
    directory = runner.unique_destination("tvlv128-boundary")
    source = source_provenance(runner.UPSTREAM)
    tools = [Path(__file__).resolve().with_name(name) for name in (
        "tvlv128_boundary.py", "run_cbmc.py", "run_tlv255.py", "run_sequences.py", "tvlv_equivalence.py")]
    metadata = dict(cbmc=runner.output(["cbmc", "--version"]),
                    compiler=runner.output([os.getenv("CC", "cc"), "--version"]),
                    git_head=runner.output(["git", "rev-parse", "HEAD"]),
                    git_dirty=bool(runner.output(["git", "status", "--porcelain"])),
                    upstream_commit=runner.upstream_commit(), tool_sha256=hashes(tools),
                    image=os.getenv("CBMC_IMAGE_ID"), memory_limit=cgroup("memory.max"),
                    swap_limit=cgroup("memory.swap.max"), memory_events_start=cgroup("memory.events"),
                    timeout_seconds=TIMEOUT)
    summary = dict(metadata=metadata, modes={}, runs=[], verdict="unresolved")
    save(directory, summary)
    for mode in MODES:
        folder = directory / mode
        folder.mkdir()
        runs = []
        for config in CONFIGS:
            run = runner.run_configuration(mode, config, cbmc="cbmc", timeout=TIMEOUT, destination=folder)
            runs.append(run)
            summary["runs"].append(run)
            save(directory, summary)
            print(f"{mode} length={run['exact_length']} {run['verdict']} "
                  f"{run['wall_seconds']:.3f}s", flush=True)
        ok = valid_runs(CONFIGS, runs, mode) and all(run["sha256"] == source["sha256"] for run in runs)
        if mode == "cover":
            ok = ok and coverage_complete(runs)
        elif mode == "verify":
            ok = ok and all(proof_complete(run) for run in runs)
        else:
            ok = ok and all(assumptions_complete(run) for run in runs)
        failed = mode != "cover" and any(run["verdict"] == "failed" for run in runs)
        summary["modes"][mode] = "passed" if ok else "failed" if failed else "unresolved"
        save(directory, summary)
    metadata["memory_events_end"] = cgroup("memory.events")
    outcomes = set(summary["modes"].values())
    if "failed" in outcomes:
        summary["verdict"] = "failed"
    elif (outcomes == {"passed"} and source_provenance(runner.UPSTREAM) == source
          and hashes(tools) == metadata["tool_sha256"]):
        summary["verdict"] = "passed"
    save(directory, summary)
    print(f"{summary['verdict']}: {directory / 'summary.json'}", flush=True)
    return int(summary["verdict"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
