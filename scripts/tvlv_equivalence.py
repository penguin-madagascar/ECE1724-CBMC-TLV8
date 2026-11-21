#!/usr/bin/env python3
"""Run the bounded short/long NS TvLV equivalence experiment in the Linux container."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path

import run_cbmc as runner


HARNESS = runner.ROOT / "verification/tvlv_equivalence.c"
MAX_PAYLOAD = 8
MAX_WIRE = 3 + MAX_PAYLOAD + 2
TIMEOUT = 600
COVER_LABELS = {"cover_pair_empty", "cover_pair_maximum", "cover_pair_first_tag", "cover_pair_last_tag"}
# The static census precedes symbolic loop unrolling in pinned CBMC 6.11.0.
PAYLOAD_UNWINDS = {"check_form.unwind.0", "check_form.unwind.1"}
UNWINDS = {"one": PAYLOAD_UNWINDS, "sequence": PAYLOAD_UNWINDS | {"tlv_parse2.unwind.4"}}
SHARED_CONTRACTS = {
    "pair: decoded length matches the shared length",
    "pair: payload starts at this form's header boundary",
    "pair: decoded bytes match the common payload",
}
CONTRACTS = {
    "one": SHARED_CONTRACTS | {
        "pair: single record consumes its complete wire size",
        "pair: decoded tag matches the shared tag",
        "pair: long form consumes one additional byte",
    },
    "sequence": SHARED_CONTRACTS | {
        "pair: sequence retains two distinct records and counts both",
        "pair: following TV has its expected offset and length",
        "pair: following TV value is preserved",
        "pair: every other tag is absent",
        "pair: sequence counts agree",
    },
}


def command(entry: str, mode: str) -> list[str]:
    base_mode = "verify" if mode == "properties" else mode
    argv = runner.command(base_mode, MAX_WIRE, "cbmc", target=f"osmo-{entry}",
                          profile="ns-ipv4", capacity=1, strategy="slice")
    argv.remove(str(runner.ROOT / "verification/reference.c"))
    argv[argv.index(str(runner.ROOT / "verification/upstream_harness.c"))] = str(HARNESS)
    argv[argv.index("--function") + 1] = f"harness_tvlv_{entry}"
    index = argv.index("--unwindset") + 1
    loops = dict(setting.split(":") for setting in argv[index].split(","))
    del loops["reference_sequence.0"]
    loops["tlv_parse2.4"] = "3"  # Two complete records, plus the termination check.
    argv[index] = ",".join(f"{loop}:{bound}" for loop, bound in loops.items())
    argv.append(f"-DMAX_PAYLOAD={MAX_PAYLOAD}")
    if base_mode == "verify":
        argv += ["--verbosity", "9"]
    if mode == "properties":
        argv.append("--show-properties")
    return argv


def run_job(destination: Path, entry: str, mode: str) -> tuple[dict, list]:
    argv = command(entry, mode)
    log = destination / f"{entry}-{mode}.json"
    stderr = log.with_suffix(".stderr")
    run = {"entry": entry, "mode": mode, "argv": argv, "log": str(log.relative_to(runner.ROOT)),
           "stderr": str(stderr.relative_to(runner.ROOT)), **runner.measure(argv, log, stderr, TIMEOUT)}
    try:
        data = json.loads(log.read_text())
    except json.JSONDecodeError:
        data = []
    return run, data


def check_result(run: dict, data: list, inventory: set[str]) -> None:
    mode = run["mode"]
    if mode == "properties":
        names = runner.static_property_names(data) or set()
        run.update(property_count=len(names), verdict="unresolved")
        if run["exitcode"] == 0 and names and not run["timeout"]:
            inventory.update(names)
            run["verdict"] = "passed"
        return

    names = runner.cover_labels_at_source(data, HARNESS, "check_tvlv_pair") if mode == "cover" else {}
    verdict, counts = runner.evaluate(mode, data, run["exitcode"], expected_properties=inventory,
                                      expected_unwinds=UNWINDS[run["entry"]],
                                      expected_goals=set(names))
    run.update(verdict=verdict, status_counts=counts)
    if run["timeout"]:
        run["verdict"] = "unresolved"
    if run["verdict"] != "passed":
        return

    if mode == "verify":
        properties = [prop for record in data for prop in record.get("result", [])]
        labels = {prop.get("description") for prop in properties}
        required = CONTRACTS[run["entry"]]
        run["checked_contracts"] = sorted(required & labels)
        run["unwind_properties"] = sorted(prop["property"] for prop in properties if ".unwind." in prop["property"])
        if not required <= labels:
            run["verdict"] = "unresolved"
    elif mode == "cover":
        run["named_goals"] = names
        if not runner.complete_cover_goals(data, names, COVER_LABELS, run["exitcode"]):
            run["verdict"] = "unresolved"
    else:
        # evaluate() verified matching, reachable before/after pairs at every reported site.
        goals = [goal for record in data for goal in record.get("goals", [])]
        locations = Counter(goal["sourceLocation"]["function"] for goal in goals)
        if locations != {"symbolic_pair": 4, "check_form": 2}:
            run["verdict"] = "unresolved"


def main() -> int:
    destination = runner.unique_destination("tvlv-equivalence")
    print(destination, flush=True)
    inputs = set(runner.source_inputs("osmo-one"))
    inputs.difference_update(runner.ROOT / "verification" / name
                             for name in ("upstream_harness.c", "reference.c"))
    inputs.update((HARNESS, Path(__file__).resolve(), Path(runner.__file__).resolve()))
    summary = {
        "git_head": runner.output(["git", "rev-parse", "HEAD"]),
        "git_dirty": bool(runner.output(["git", "status", "--porcelain"])),
        "upstream_commit": runner.upstream_commit(), "cbmc": runner.output(["cbmc", "--version"]),
        "image_id": os.environ.get("TVLV_IMAGE_ID"),
        "memory_max": Path("/sys/fs/cgroup/memory.max").read_text().strip(),
        "swap_max": Path("/sys/fs/cgroup/memory.swap.max").read_text().strip(),
        "max_payload": MAX_PAYLOAD, "max_wire": MAX_WIRE, "capacity": 1, "timeout_seconds": TIMEOUT,
        "sha256": {str(path.relative_to(runner.ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                   for path in sorted(inputs)},
        "runs": [],
    }
    for entry in CONTRACTS:
        inventory = set()
        for mode in ("properties", "verify", "cover", "assumptions"):
            run, data = run_job(destination, entry, mode)
            check_result(run, data, inventory)
            summary["runs"].append(run)
            (destination / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
            print(f"{entry} {mode}: {run['verdict']} ({run['wall_seconds']:.3f}s)", flush=True)
    return int(any(run["verdict"] != "passed" for run in summary["runs"]))


if __name__ == "__main__":
    raise SystemExit(main())
