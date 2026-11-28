#!/usr/bin/env python3
"""Record or independently check the NS IPv4 K=1 proof through 14 bytes."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import platform
import runpy
import shutil
import sys
import tempfile
import zipfile

import run_cbmc as runner
from build_upstream import prepare_source
from ns14_provenance import RECORD_TOOLS, verify_provenance
from run_week2 import cgroup
from run_week3 import partition_configs

SPEC = json.loads((runner.ROOT / "config/ns14-audit.json").read_text())
CONFIGS = partition_configs(SPEC["profile"], SPEC["capacity"], SPEC["maximum_length"], SPEC["strategy"])
MODES = ("verify", "assumptions", "cover")
GOALS = runner.cover_goal_names(SPEC["target"], SPEC["profile"], SPEC["capacity"], "arbitrary")
HARNESS = Path("verification/upstream_harness.c")
TOOLS = [runner.ROOT / "scripts" / name for name in RECORD_TOOLS]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def job_name(mode, config):
    return f"{mode}/{config['bound']}-{config['null_kind'] or 'bytes'}"


def normalize(argv, root=runner.ROOT):
    # The audit host may use a different project path and path separator.
    return [arg.replace(str(root), "${PROJECT}").replace(os.sep, "/") for arg in argv]


def normalized_command(mode, config):
    args = runner.command(mode, config["bound"], "cbmc", **{
        name: value for name, value in config.items() if name != "bound"})
    return normalize(args)


def save(folder, index):
    tmp = folder / "index.tmp"
    tmp.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    tmp.replace(folder / "index.json")


def copy_inputs(snapshot, source_hashes, runner_hash):
    # Copy only files validated against Git and the pinned external inventories.
    # Hash the bytes being copied so a concurrent checkout edit cannot enter a job.
    for name, digest in {**source_hashes, "scripts/run_cbmc.py": runner_hash}.items():
        content = (runner.ROOT / name).read_bytes()
        require(hashlib.sha256(content).hexdigest() == digest, f"Input changed before recording: {name}")
        path = snapshot / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def run_snapshot_job(snapshot, folder, mode, config, timeout):
    # The runner derives its source paths, include directories and cwd from __file__.
    # Loading its verified copy also keeps quoted includes inside the private tree.
    for variable in ("CPATH", "C_INCLUDE_PATH"):
        os.environ.pop(variable, None)
    run = runpy.run_path(str(snapshot / "scripts/run_cbmc.py"))["run_configuration"]
    return run(mode, config, cbmc="cbmc", timeout=timeout, destination=folder / mode, log_root=folder)


def acquire(folder, timeout, workers):
    version = runner.output(["cbmc", "--version"])
    require(version.split()[0] == SPEC["cbmc_version"], f"Unexpected CBMC version: {version}")
    require(runner.upstream_commit() == SPEC["upstream_commit"], "Unexpected upstream lock")
    prepare_source()
    inputs = runner.source_inputs(SPEC["target"])
    hashes = {str(p): sha256(p) for p in inputs}
    tools = {p.name: sha256(p) for p in TOOLS}
    index = {
        "schema": 1, "cbmc": version, "upstream": runner.upstream_commit(),
        "git_head": runner.output(["git", "rev-parse", "HEAD"]), "platform": platform.platform(),
        "git_dirty": bool(runner.output(["git", "status", "--porcelain", "--untracked-files=no"])),
        "compiler": runner.output([os.getenv("CC", "cc"), "--version"]),
        "image_id": os.getenv("CBMC_IMAGE_ID"), "memory_max": cgroup("memory.max"),
        "swap_max": cgroup("memory.swap.max"), "timeout_seconds": timeout, "workers": workers,
        "source_hashes": {p.relative_to(runner.ROOT).as_posix(): hashes[str(p)] for p in inputs},
        "tool_sha256": tools, "jobs": {},
    }
    verify_provenance(index, runner.ROOT)
    with tempfile.TemporaryDirectory(prefix="ns14-inputs-") as temporary:
        snapshot = Path(temporary).resolve()
        copy_inputs(snapshot, index["source_hashes"], tools["run_cbmc.py"])
        shutil.copyfile(snapshot / HARNESS, folder / HARNESS.name)
        collect_jobs(folder, index, snapshot, workers, timeout)
    require(all(sha256(p) == hashes[str(p)] for p in inputs), "Source changed during the study")
    require(all(sha256(p) == tools[p.name] for p in TOOLS), "Runner changed during the study")


def collect_jobs(folder, index, snapshot, workers, timeout):
    hashes = {str(snapshot / name): digest for name, digest in index["source_hashes"].items()}
    save(folder, index)
    for mode in MODES:
        (folder / mode).mkdir()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run_snapshot_job, snapshot, folder, mode, config, timeout): (mode, config)
                   for config in reversed(CONFIGS) for mode in MODES}
        for future in as_completed(futures):
            mode, config = futures[future]
            name = job_name(mode, config)
            run = future.result()
            status = run["verdict"]
            if mode == "cover" and run["coverage_complete"] and run["exitcode"] == 0:
                status = f"{len(run['covered_names'])}/{len(GOALS)} goals reached"
            print(f"{name}: {status} ({run['wall_seconds']:.2f}s)", flush=True)
            require(run["sha256"] == hashes, "Source changed during the study")
            argv = normalize(run["argv"], snapshot)
            require(argv == normalized_command(mode, config), f"{name}: unexpected command")
            log = folder / run["log"]
            job = {"argv": argv, "wall_seconds": run["wall_seconds"], "exitcode": run["exitcode"],
                   "timeout": run["timeout"], "raw": log.relative_to(folder).as_posix(),
                   "sha256": sha256(log)}
            if mode == "verify" and "property_manifest" in run:
                census = run["property_manifest"]
                job.update(census_exitcode=census["exitcode"], census_timeout=census["timeout"],
                           census_sha256=census.get("sha256"))
            index["jobs"][name] = job
            save(folder, index)


def read_report(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f"{path}: SHA-256 mismatch")
    return json.loads(data)


def check_partition_contracts(name, config, properties):
    length = config["exact_length"]
    required = {"harness_sequence.assertion.1": "sequence: exact status and count including dropped records"}
    if length:
        required["check_input.assertion.1"] = "input bytes are preserved"
    # An empty sequence succeeds with absent slots. A one-byte NS IPv4 input
    # cannot form a record. Every larger length here admits a short TvLV.
    if length != 1:
        required.update({
            "harness_sequence.assertion.2": "sequence: first K occurrence offsets and absent slots",
            "harness_sequence.assertion.3": "sequence: first K occurrence lengths and absent slots",
        })
    descriptions = {p["property"]: p.get("description") for p in properties}
    for identifier, text in required.items():
        require(descriptions.get(identifier) == text, f"{name}: missing contract {identifier}")


def check(folder, expected_index=None):
    index_path = folder / "index.json"
    index = (read_report(index_path, expected_index) if expected_index else
             json.loads(index_path.read_bytes()))
    require(index["schema"] == 1 and index["upstream"] == SPEC["upstream_commit"]
            and index["cbmc"].split()[0] == SPEC["cbmc_version"], "Unexpected evidence version")
    harness = folder / HARNESS.name
    require(sha256(harness) == verify_provenance(index, runner.ROOT), "Harness SHA-256 mismatch")
    expected_jobs = {job_name(mode, c) for c in CONFIGS for mode in MODES}
    require(set(index["jobs"]) == expected_jobs, "Missing or extra partition/mode")
    files = set()
    coverage = set()
    proofs = assumptions = 0
    for config in CONFIGS:
        for mode in MODES:
            name = job_name(mode, config)
            job = index["jobs"][name]
            require(job["argv"] == normalized_command(mode, config), f"{name}: wrong configuration")
            require(job["exitcode"] == 0 and job["timeout"] is False, f"{name}: incomplete execution")
            stem = (f"osmo-sequence-ns-ipv4-{config['bound']}-1-arbitrary-strategy-slice"
                    f"-exact_length-{config['bound']}-query_slot-0")
            if config["null_kind"]:
                stem += "-null_kind-" + config["null_kind"]
            path = folder / mode / (stem + ".json")
            require(job["raw"] == path.relative_to(folder).as_posix(), f"{name}: wrong raw report")
            data = read_report(path, job["sha256"])
            files.add(path)
            if mode == "verify":
                require(job["census_exitcode"] == 0 and job["census_timeout"] is False,
                        f"{name}: incomplete static census")
                census = path.with_suffix(".properties.json")
                static = runner.static_property_names(read_report(census, job["census_sha256"]))
                require(static, f"{name}: missing or malformed static property census")
                files.add(census)
                loops = runner.recorded_unwind_properties(config)
                verdict, counts = runner.evaluate(mode, data, 0, expected_properties=static,
                                                  expected_unwinds=loops)
                require(verdict == "passed" and runner.complete_upstream_properties(data, config),
                        f"{name}: incomplete or unsuccessful proof")
                properties = [p for rec in data for p in rec.get("result", [])]
                check_partition_contracts(name, config, properties)
                reported = {p["property"] for p in properties}
                require(loops is not None and reported == static | loops, f"{name}: wrong proof inventory")
                kind = "empty_null" if config["null_kind"] == "null" else "other_partitions"
                expected = SPEC["static_inventories"][kind]
                encoded = ("\n".join(sorted(static)) + "\n").encode("utf-8")
                require(len(static) == expected["count"] and hashlib.sha256(encoded).hexdigest() == expected["sha256"],
                        f"{name}: static IDs differ from the independent census")
                proofs += counts["SUCCESS"]
            elif mode == "cover":
                labels = runner.cover_labels_at_source(data, harness, "harness_sequence")
                require(runner.complete_cover_goals(data, labels, GOALS, 0), f"{name}: incomplete coverage census")
                reached = {labels[g["goal"]] for rec in data for g in rec.get("goals", [])
                           if g["status"] == "satisfied"}
                empty_goals = {"cover_sequence_empty_null", "cover_sequence_empty_nonnull"}
                expected_empty = {f"cover_sequence_empty_{config['null_kind']}"} if config["exact_length"] == 0 else set()
                require(reached & empty_goals == expected_empty, f"{name}: wrong empty-input coverage")
                if config["exact_length"] == 0:
                    require(reached == expected_empty | {"cover_sequence_call", "cover_sequence_return",
                                                         "cover_sequence_success"},
                            f"{name}: impossible coverage for an empty sequence")
                if config["exact_length"] == 14:
                    require(reached == GOALS - empty_goals, f"{name}: incomplete L=14 coverage")
                coverage.update(reached)
            else:
                sites = runner.expected_assumption_sites(config, harness)
                verdict, counts = runner.evaluate(mode, data, 0, expected_assumption_sites=sites)
                require(verdict == "passed", f"{name}: incomplete assumption census")
                assumptions += counts.get("satisfied", 0)
    require(len(files) == SPEC["raw_reports"] and len(CONFIGS) == SPEC["partitions"]
            and coverage == GOALS, "Incomplete evidence for the full prefix")
    return {"partitions": len(CONFIGS), "raw_reports": len(files), "properties": proofs,
            "covered_goals": len(coverage), "assumption_goals": assumptions,
            "index_sha256": sha256(index_path)}


def check_bundled(expected_index=None):
    evidence = SPEC["bundled_measurement"]
    archive = runner.ROOT / evidence["archive"]
    require(sha256(archive) == evidence["archive_sha256"], "Bundled archive SHA-256 mismatch")
    if expected_index is not None:
        require(expected_index == evidence["index_sha256"], "Bundled index SHA-256 mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        # Only unpack the repository archive whose complete digest matched above.
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(tmp)
        return check(Path(tmp), evidence["index_sha256"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    record = commands.add_parser("record", help="run all 48 jobs in a configured Linux ARM64 container")
    record.add_argument("--timeout", type=int, default=1800, help="seconds per job, including its census")
    record.add_argument("--jobs", type=int, default=1, help="number of concurrent CBMC jobs")
    audit = commands.add_parser("check", help="verify a previously recorded directory offline")
    audit.add_argument("folder", type=Path, nargs="?", help="unpacked run (defaults to the bundled measurement)")
    audit.add_argument("--sha256", help="trusted SHA-256 of the supplied index.json")
    args = parser.parse_args()
    if args.command == "record":
        if min(args.timeout, args.jobs) < 1:
            parser.error("--timeout and --jobs must be positive")
        folder = runner.unique_destination("ns14-audit")
        print(folder, flush=True)
        acquire(folder, args.timeout, args.jobs)
        result = check(folder)
    else:
        result = check(args.folder, args.sha256) if args.folder is not None else check_bundled(args.sha256)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as err:
        sys.exit(f"NS14 audit failed: {err}")
