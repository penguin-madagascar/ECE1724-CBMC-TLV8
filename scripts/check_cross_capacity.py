#!/usr/bin/env python3
"""Check the TLV8 three-record capacity relation for all five tag partitions."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import platform

import run_cbmc as runner
from run_sequences import save
from run_tlv255 import cgroup
from tvlv_equivalence import traced_unwind_properties


HARNESS = runner.ROOT / "verification/cross_capacity.c"
ENTRY = "harness_cross_capacity"
PATTERNS = ("ABC", "AAB", "ABA", "ABB", "AAA")
MODES = ("properties", "verify", "cover", "assumptions")
COVER = {"cover_complete", "cover_query_first", "cover_query_absent"}
ASSUMPTIONS = ("__CPROVER_assume(tag0 != tag1 && tag0 != tag2 && tag1 != tag2);",
               "__CPROVER_assume(tag0 != tag2);", "__CPROVER_assume(tag0 != tag1);",
               "__CPROVER_assume(tag0 != tag1);")
CONTRACTS = {"capacity: K1 preserves input", "capacity: K2 preserves input",
             "capacity: both calls count three records", "capacity: K1 gives the first occurrence or absence",
             "capacity: first slots agree in pointer and length", "capacity: K2 gives the second occurrence or absence"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(pattern, mode):
    base_mode = "verify" if mode == "properties" else mode
    argv = runner.command(base_mode, 10, "cbmc", target="osmo-sequence", capacity=2,
                          profile="tlv8", strategy="slice")
    argv.remove(str(runner.ROOT / "verification/reference.c"))
    argv[argv.index(str(runner.ROOT / "verification/upstream_harness.c"))] = str(HARNESS)
    argv[argv.index("--function") + 1] = ENTRY
    loops = argv.index("--unwindset") + 1
    argv[loops] = ",".join([setting for setting in argv[loops].split(",")
                            if not setting.startswith(("tlv_parse2.4:", "reference_sequence.0:"))]
                           + ["tlv_parse2.4:4"])  # Three records and the terminating test.
    # Encode indexed reads and writes to the 256-tag tables with array constraints.
    argv += ["--arrays-uf-always", f"-DTAG_PATTERN={pattern}"]
    if mode == "verify":
        argv += ["--verbosity", "9"]
    elif mode == "properties":
        argv.append("--show-properties")
    return argv


def expected_sites(pattern):
    if pattern == 4:
        return set()
    statement = ASSUMPTIONS[pattern]
    return runner.assumption_site_locations(HARNESS, {statement: ENTRY})


def check_partition(directory, pattern, records):
    """Read and validate the raw CBMC output independently of stored totals."""
    inventory = None
    outcomes = {}
    for mode in MODES:
        label = f"{PATTERNS[pattern]}-{mode}"
        run = records[label]
        log = directory / (label + ".json")
        if digest(log) != run["sha256"] or digest(log.with_suffix(".stderr")) != run["stderr_sha256"]:
            raise ValueError(f"{label}: raw output digest mismatch")
        if run["timeout"] or run["exitcode"] != 0:
            raise ValueError(f"{label}: CBMC exit {run['exitcode']}, timeout={run['timeout']}")
        data = json.loads(log.read_bytes())
        if mode == "properties":
            inventory = runner.static_property_names(data)
            if not inventory:
                raise ValueError(f"{label}: no valid static property inventory")
            outcomes[mode] = len(inventory)
        elif mode == "verify":
            unwinds = traced_unwind_properties(data)
            verdict, counts = runner.evaluate(mode, data, 0, expected_properties=inventory,
                                              expected_unwinds=unwinds)
            properties = [item for row in data for item in row.get("result", [])]
            ids = {item["property"] for item in properties}
            descriptions = {item["description"] for item in properties}
            if (verdict != "passed" or unwinds is None or ids != inventory | unwinds
                    or not CONTRACTS <= descriptions):
                raise ValueError(f"{label}: incomplete proof, contract or unwinding inventory")
            outcomes[mode] = {"passed": counts["SUCCESS"], "unwind_properties": sorted(unwinds)}
        elif mode == "cover":
            names = runner.cover_labels_at_source(data, HARNESS, ENTRY)
            goals = COVER | ({"cover_query_second_retained"} if pattern else set())
            verdict, _ = runner.evaluate(mode, data, 0, expected_goals=set(names))
            if verdict != "passed" or not runner.complete_cover_goals(data, names, goals, 0):
                raise ValueError(f"{label}: missing named goal or witness")
            outcomes[mode] = sorted(names.values())
        else:
            sites = expected_sites(pattern)
            verdict, _ = runner.evaluate(mode, data, 0, expected_assumption_sites=sites)
            if verdict != "passed":
                raise ValueError(f"{label}: incomplete assumption reachability")
            outcomes[mode] = 2 * len(sites)
    return outcomes


def run_job(directory, pattern, mode, timeout):
    label = f"{PATTERNS[pattern]}-{mode}"
    log = directory / (label + ".json")
    stderr = log.with_suffix(".stderr")
    argv = command(pattern, mode)
    run = runner.measure(argv, log, stderr, timeout)
    run.update(argv=argv, sha256=digest(log), stderr_sha256=digest(stderr))
    return label, run


def audit(directory):
    summary = json.loads((directory / "summary.json").read_bytes())
    if summary["sha256"][str(HARNESS.relative_to(runner.ROOT))] != digest(HARNESS):
        raise ValueError("harness differs from the one used for this measurement")
    records = summary["runs"]
    if set(records) != {f"{pattern}-{mode}" for pattern in PATTERNS for mode in MODES}:
        raise ValueError("expected all 20 distinct CBMC reports")
    for p, name in enumerate(PATTERNS):
        for mode in MODES:
            run = records[f"{name}-{mode}"]
            # Recorded command lines use the absolute path inside the experiment container.
            expected = [arg.replace(str(runner.ROOT), summary["project_root"]) for arg in command(p, mode)]
            if run["argv"] != expected:
                raise ValueError(f"{name}-{mode}: archived command differs from the selected configuration")
    return {name: check_partition(directory, p, records) for p, name in enumerate(PATTERNS)}


def record(directory, jobs, timeout):
    sources = set(runner.source_inputs("osmo-sequence"))
    sources.difference_update(runner.ROOT / "verification" / name for name in ("reference.c", "upstream_harness.c"))
    sources.update([HARNESS, Path(__file__).resolve(), Path(runner.__file__).resolve(),
                    runner.ROOT / "scripts/tvlv_equivalence.py", runner.ROOT / "scripts/run_tlv255.py",
                    runner.ROOT / "scripts/run_sequences.py", runner.ROOT / "scripts/build_upstream.py"])
    summary = dict(project_root=str(runner.ROOT), git_head=runner.output(["git", "rev-parse", "HEAD"]),
                   upstream_commit=runner.upstream_commit(), cbmc=runner.output(["cbmc", "--version"]),
                   compiler=runner.output([os.environ.get("CC", "cc"), "--version"]).splitlines()[0],
                   platform=platform.platform(), memory_max=cgroup("memory.max"), swap_max=cgroup("memory.swap.max"),
                   workers=jobs, timeout_seconds=timeout, verdict="unresolved", runs={},
                   sha256={str(path.relative_to(runner.ROOT)): digest(path) for path in sorted(sources)})
    save(directory, summary)
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        futures = [pool.submit(run_job, directory, p, mode, timeout)
                   for mode in MODES for p in range(len(PATTERNS))]
        for future in as_completed(futures):
            name, run = future.result()
            summary["runs"][name] = run
            save(directory, summary)
            print(f"{name}: exit={run['exitcode']} {run['wall_seconds']:.3f}s", flush=True)
    summary["partitions"] = audit(directory)
    summary["verdict"] = "passed"
    save(directory, summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", type=Path, help="recheck an unpacked run without CBMC")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=600, help="seconds per CBMC invocation")
    args = parser.parse_args()
    if args.check:
        print(json.dumps(audit(args.check), indent=2))
        return
    if not 1 <= args.jobs <= len(PATTERNS) or args.timeout < 1:
        parser.error("--jobs must be 1–5 and --timeout must be positive")
    directory = runner.unique_destination("cross-capacity")
    print(directory, flush=True)
    record(directory, args.jobs, args.timeout)
    print(f"Passed all five tag partitions: {directory}", flush=True)


if __name__ == "__main__":
    main()
