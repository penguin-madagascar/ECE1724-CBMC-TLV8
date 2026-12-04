#!/usr/bin/env python3
"""Check two duplicate-tag policies against the TLV8 sequence contract."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

from build_upstream import prepare_source
from replay_counterexample import failed_cases, replay_case
from run_cbmc import (ROOT, command, measure, output, recorded_unwind_properties,
                      static_property_names, unique_destination, upstream_commit)

CONFIG = dict(target="osmo-sequence", profile="tlv8", capacity=1, case="arbitrary",
              bound=4, exact_length=4, query_slot=0, strategy="slice")
PARSER = Path("src/gsm/tlv_parser.c")
# The normal TLV loop has separate steps for retaining a slot and counting a record.
EDITS = {
    "count-retained": ("ofs += rv;\n\t\tnum_parsed++;",
                       "ofs += rv;\n\t\tif (dec_i < dec_multiples)\n\t\t\tnum_parsed++;",
                       "harness_sequence.assertion.1", "status-count"),
    "keep-last": ("if (dec[dec_i].lv[tag].val != NULL)",
                  "if (dec[dec_i].lv[tag].val != NULL && dec_multiples != 1)",
                  "harness_sequence.assertion.2", "retained-offset"),
}


def check_variant(source: Path, directory: Path, expected: set[str]) -> tuple[dict, list]:
    args = command("verify", cbmc="cbmc", source=source, **CONFIG)
    measurements = {}
    for name, flags, expected_exit in (("proof", [], 10 if expected else 0),
                                       ("inventory", ["--show-properties"], 0)):
        argv = args + flags
        result = measure(argv, directory / (name + ".json"), directory / (name + ".stderr"), 120)
        if result["timeout"] or result["exitcode"] != expected_exit:
            raise RuntimeError(f"{source.name}: {name} did not finish as expected: {result}")
        measurements[name] = dict(result, argv=argv)
    data = json.loads((directory / "proof.json").read_text())
    inventory = static_property_names(json.loads((directory / "inventory.json").read_text()))
    entries = [item for record in data for item in record.get("result", [])]
    statuses = {item["property"]: item["status"] for item in entries}
    # These edits leave the loop bounds and control-flow back edges in place.
    dynamic = recorded_unwind_properties(CONFIG)
    if (not inventory or dynamic is None or statuses.keys() != inventory | dynamic
            or len(entries) != len(statuses)):
        raise ValueError(f"{source.name}: incomplete property inventory")
    if any(status != ("FAILURE" if prop in expected else "SUCCESS")
           for prop, status in statuses.items()) or not expected <= statuses.keys():
        raise ValueError(f"{source.name}: unexpected outcome for one or more properties")
    return dict(measurements, checked=len(statuses), failed=sorted(expected),
                parser_sha256=hashlib.sha256((source / PARSER).read_bytes()).hexdigest()), data


def build_replay(source: Path, binary: Path) -> None:
    shim = ROOT / "tests/native_shim"
    subprocess.run(["gcc", "-std=gnu11", "-g", "-O1", "-fsanitize=address,undefined",
                    "-fno-sanitize-recover=all", "-I", str(ROOT / "include"),
                    "-I", str(shim / "include"), "-I", str(source / "include"),
                    str(source / PARSER), str(shim / "native_config.c"),
                    str(ROOT / "verification/reference.c"), str(ROOT / "tests/replay_driver.c"),
                    "-o", str(binary)], check=True)


def study(destination: Path) -> None:
    original = prepare_source()
    summary = {"configuration": CONFIG, "cbmc": output(["cbmc", "--version"]),
               "gcc": output(["gcc", "--version"]).splitlines()[0], "host": platform.platform(),
               "upstream": upstream_commit(), "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               "variants": {}}
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as temp:
        work = Path(temp)
        clean = destination / "original"
        clean.mkdir()
        summary["variants"]["original"], _ = check_variant(original, clean, set())
        clean_binary = work / "original-replay"
        build_replay(original, clean_binary)
        for name, (old, new, prop, kind) in EDITS.items():
            source = work / name
            shutil.copytree(original, source)
            content = (source / PARSER).read_text()
            if content.count(old) != 1:
                raise ValueError(f"{name}: expected one edit site in the pinned source")
            (source / PARSER).write_text(content.replace(old, new))
            directory = destination / name
            directory.mkdir()
            record, data = check_variant(source, directory, {prop})
            case, = failed_cases(data, property_id=prop, target=CONFIG["target"],
                                 profile=CONFIG["profile"], upstream_sha=upstream_commit())
            wire = bytes.fromhex(case["input_hex"])
            if (len(wire) != 4 or wire[0] != wire[2] or wire[1] != 0 or wire[3] != 0
                    or case["capacity"] != 1 or case["null_kind"] != "nonnull"):
                raise ValueError(f"{name}: expected two complete empty records of the same tag")
            (directory / "case.json").write_text(json.dumps(case, indent=2) + "\n")
            binary = work / (name + "-replay")
            build_replay(source, binary)
            clean_run, seeded_run = replay_case(case, clean_binary), replay_case(case, binary)
            if (clean_run["verdict"] != "passed" or seeded_run["verdict"] != "mismatch"
                    or seeded_run["mismatch_kind"] != kind):
                raise ValueError(f"{name}: replay disagrees with proof: {clean_run}, {seeded_run}")
            summary["variants"][name] = dict(record, case=case, original_replay=clean_run,
                                             seeded_replay=seeded_run)
            print(f"{name}: {prop}, input {wire.hex(' ')}, native {kind}", flush=True)
    (destination / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", nargs="?", type=Path, help="a new output directory")
    dest = cli.parse_args().output
    if dest is None:
        dest = unique_destination("seeded-duplicates")
    else:
        dest.mkdir(parents=True)
    study(dest)
    print(f"Results: {dest}")
