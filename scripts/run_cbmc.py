#!/usr/bin/env python3
"""Measured baseline and complete upstream libosmocore CBMC runs."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import signal
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ("include/tlv.h", "src/tlv.c", "verification/harness.c")
GOALS = (
    "cover_parser_call", "cover_normal_return", "cover_empty_null",
    "cover_empty_nonnull", "cover_truncated_header", "cover_truncated_value",
    "cover_success_zero_length", "cover_success_nonzero_length",
    "cover_success_trailing_data",
)


def evaluate(mode: str, data: list, exitcode: int, *, expected_goals: set | None = None,
             expected_properties: set | None = None, expected_unwinds: set | None = None,
             expected_assumption_sites: set | None = None) -> tuple[str, dict]:
    """Accept only explicit, complete successful properties or coverage goals."""
    if mode == "verify":
        raw_properties = [item for record in data if isinstance(record, dict)
                          and isinstance(record.get("result"), list) for item in record["result"]
                          if isinstance(item, dict)] if isinstance(data, list) else []
        if exitcode == 10 or any(isinstance(item.get("property"), str) and item["property"]
                                 and item.get("status") == "FAILURE" for item in raw_properties):
            return "failed", dict(Counter(item["status"] for item in raw_properties
                                          if isinstance(item.get("status"), str)))
    key = "result" if mode == "verify" else "goals"
    if not isinstance(data, list) or any(not isinstance(record, dict) or
                                        not isinstance(record.get(key, []), list) for record in data):
        return "unresolved", {}
    entries = [item for record in data for item in record.get(key, [])]
    identifier_key = "property" if mode == "verify" else "goal"
    if any(not isinstance(item, dict)
           or not isinstance(item.get("status", "missing"), (str, type(None)))
           or not isinstance(item.get(identifier_key, ""), str) for item in entries):
        return "unresolved", {}
    identifiers = [item.get(identifier_key) for item in entries]
    if (any(not identifier for identifier in identifiers) or len(set(identifiers)) != len(identifiers)
            or any(record.get("messageType") == "ERROR" for record in data)):
        return "unresolved", {}
    counts = dict(Counter(item.get("status", "missing") for item in entries))
    if mode == "verify":
        complete = bool(expected_properties) and expected_properties <= set(identifiers)
        if expected_unwinds is not None:
            complete = complete and expected_unwinds <= set(identifiers)
        statuses = [record["cProverStatus"] for record in data if "cProverStatus" in record]
        success = (complete and bool(statuses) and all(s == "success" for s in statuses)
                   and all(item.get("status") == "SUCCESS" for item in entries))
    else:
        success = all(item.get("status") == "satisfied" for item in entries)
        if mode == "assumptions":
            success = success and complete_assumption_goals(data, expected_assumption_sites)
        if mode == "cover":
            if expected_goals is None:
                names = observed_cover_names(data, "baseline")
                if not complete_cover_goals(data, names, set(GOALS), exitcode):
                    return "unresolved", counts
                expected_goals = set(names)
            success = success and set(identifiers) == expected_goals
    if exitcode == 0 and success and (entries or mode == "assumptions"):
        verdict = "passed"
    elif any(item.get("status") in ("FAILURE", "failed") for item in entries) or exitcode == 10:
        verdict = "failed"
    else:
        verdict = "unresolved"
    return verdict, counts


def complete_assumption_goals(data: list, expected_sites: set | None) -> bool:
    """Require one matching before/after pair at each independently expected site."""
    if expected_sites is None:
        return False
    identifiers = set()
    pairs = {}
    census_records = 0
    for record in data:
        if "goals" not in record:
            continue
        census_records += 1
        goals = record["goals"]
        if (type(record.get("totalGoals")) is not int or record["totalGoals"] != len(goals)
                or type(record.get("goalsCovered")) is not int
                or record["goalsCovered"] != sum(goal.get("status") == "satisfied" for goal in goals)):
            return False
        for goal in goals:
            identifier = goal.get("goal")
            text = goal.get("description", "")
            description = re.fullmatch(r"assert\(false\) (before|after) (assume\(.*\))", text) if isinstance(text, str) else None
            location = goal.get("sourceLocation", {})
            if (not isinstance(identifier, str) or not identifier or identifier in identifiers
                    or description is None or not isinstance(location, dict)
                    or any(not isinstance(location.get(key), str) for key in ("file", "function", "line"))):
                return False
            identifiers.add(identifier)
            file = "/".join(location["file"].replace("\\", "/").split("/")[-2:])
            key = (file, location["function"], location["line"], description[2])
            pairs.setdefault(key, Counter())[description[1]] += 1
    return ((bool(expected_sites) or census_records == 1) and len(pairs) == len(expected_sites)
            and {key[:3] for key in pairs} == expected_sites
            and all(counts == {"before": 1, "after": 1} for counts in pairs.values()))


def assumption_site_locations(harness: Path, calls: dict[str, str]) -> set:
    """Map the selected source statements to CBMC locations for this harness revision."""
    locations = set()
    seen = set()
    for line, text in enumerate(harness.read_text().splitlines(), 1):
        statement = text.strip()
        if statement in calls:
            if statement in seen:
                raise ValueError(f"ambiguous assumption site in {harness}: {statement}")
            seen.add(statement)
            locations.add((f"verification/{harness.name}", calls[statement], str(line)))
    if seen != calls.keys():
        raise ValueError(f"missing assumption sites in {harness}: {sorted(calls.keys() - seen)}")
    return locations


def expected_assumption_sites(config: dict, harness: Path | None = None) -> set:
    """Expected source sites after selecting the active configuration's C branches."""
    baseline = config["target"] == "baseline"
    filename = "harness.c" if baseline else "upstream_harness.c"
    function = "harness" if baseline else "make_input"
    expressions = []
    if config.get("exact_length") is None:
        expressions.append("len <= MAX_INPUT")
    if config.get("null_kind") != "null":
        expressions.append("input != NULL")
    directed = {
        "arbitrary": (),
        "tlv255": ("len == 256 || len == 257", "input[1] == 255"),
        "tvlv127": ("len == 128 || len == 129", "input[0] <= 6 && input[1] == 255"),
        "tvlv128": ("len == 130 || len == 131", "input[0] <= 6 && input[1] == 0 && input[2] == 128"),
        "tvlv128-tv": ("len == 132 || len == 133", "input[0] <= 6 && input[1] == 0 && input[2] == 128",
                      "input[131] == 10"),
        "duplicate-smoke": ("len >= 4 && len <= 8", "input[0] == 42", "input[1] <= 2",
                            "second + 2 <= len", "input[second] == input[0]", "input[second + 1] <= 2",
                            "second + 2 + (size_t)input[second + 1] == len"),
    }
    expressions.extend(directed[config["case"]])
    calls = {f"__CPROVER_assume({expr});": function for expr in expressions}
    if config["target"] == "osmo-sequence" and config.get("query_slot") is None:
        calls["__CPROVER_assume(query_slot < CAPACITY);"] = "harness_sequence"
    return assumption_site_locations(harness or ROOT / "verification" / filename, calls)


STRATEGIES = {
    "default": [],
    "slice": ["--slice-formula"],
    "fields256": ["--slice-formula", "--max-field-sensitivity-array-size", "256"],
    "arrays": ["--slice-formula", "--no-array-field-sensitivity"],
}

CASES = {"arbitrary": 0, "tlv255": 1, "tvlv127": 2, "tvlv128": 3,
         "tvlv128-tv": 4, "duplicate-smoke": 5}
UPSTREAM = ROOT / "build/upstream/source"


def matrix_configurations() -> list[dict]:
    configurations = []
    for profile in ("tlv8", "ns-ipv4"):
        for bound in (8, 16):
            for target, capacities in (("osmo-one", (1,)), ("osmo-sequence", (1, 2))):
                configurations.extend(dict(target=target, profile=profile, bound=bound,
                                           capacity=k, case="arbitrary") for k in capacities)
    for target in ("osmo-one", "osmo-sequence"):
        for profile, case, bound in (("tlv8", "tlv255", 257), ("ns-ipv4", "tvlv127", 129),
                                     ("ns-ipv4", "tvlv128", 131)):
            configurations.append(dict(target=target, profile=profile, case=case, bound=bound, capacity=1))
    configurations.append(dict(target="osmo-sequence", profile="ns-ipv4", case="tvlv128-tv", bound=133, capacity=1))
    configurations.extend(dict(target="osmo-sequence", profile="tlv8", case="duplicate-smoke", bound=8, capacity=k)
                          for k in (1, 2))
    return configurations


def validate_configuration(config: dict) -> None:
    target, profile, case = config["target"], config["profile"], config["case"]
    strategy = config.get("strategy", "default")
    length, slot, null_kind = (config.get(key) for key in ("exact_length", "query_slot", "null_kind"))
    if strategy not in STRATEGIES:
        raise ValueError("unknown strategy")
    if target == "baseline" and strategy != "default":
        raise ValueError("strategies require an upstream target")
    if any(value is not None for value in (length, slot, null_kind)):
        if type(length) is not int or not 0 <= length <= config["bound"]:
            raise ValueError("exact_length must be an integer in 0..bound")
        if target == "osmo-one" and case == "tlv255":
            if (config["bound"] != 257 or config["capacity"] != 1 or length not in (256, 257)
                    or slot is not None or null_kind is not None):
                raise ValueError("single-record TLV255 partitions require bound 257, capacity 1, "
                                 "and exact_length 256 or 257 only")
        elif target == "osmo-sequence" and case == "tvlv128-tv":
            if (config["bound"] != 133 or config["capacity"] != 1 or length not in (132, 133)
                    or slot is not None or null_kind is not None):
                raise ValueError("TvLV128 + TV partitions require bound 133, capacity 1, "
                                 "and exact_length 132 or 133 only")
        elif target != "osmo-sequence" or case != "arbitrary":
            raise ValueError("this target and case do not support partitions")
        if slot is not None and (type(slot) is not int or not 0 <= slot < config["capacity"]):
            raise ValueError("query_slot must be an integer in 0..capacity-1")
        if null_kind is not None and (length != 0 or null_kind not in ("null", "nonnull")):
            raise ValueError("null_kind requires exact_length=0 and null/non-null choice")
    if target == "baseline" and (profile != "tlv8" or case != "arbitrary" or config["capacity"] != 1):
        raise ValueError("baseline requires tlv8/arbitrary/capacity1")
    if case.startswith("tvlv") and profile != "ns-ipv4":
        raise ValueError("TvLV cases require ns-ipv4")
    if case in ("tlv255", "duplicate-smoke") and profile != "tlv8":
        raise ValueError("TLV255 and duplicate-smoke require tlv8")
    if case in ("tvlv128-tv", "duplicate-smoke") and target != "osmo-sequence":
        raise ValueError("this directed case requires osmo-sequence")
    minimum = {"arbitrary": 0, "tlv255": 257, "tvlv127": 129, "tvlv128": 131,
               "tvlv128-tv": 133, "duplicate-smoke": 8}[case]
    if config["bound"] < minimum:
        raise ValueError(f"{case} requires bound >= {minimum} to include its intended domain")


def source_inputs(target: str, source: Path = UPSTREAM) -> list[Path]:
    if target == "baseline":
        return [ROOT / name for name in INPUTS]
    source = source.resolve()
    inputs = [source / "src/gsm/tlv_parser.c", source / "src/gb/gprs_ns2.c",
              ROOT / "src/upstream_config.c", ROOT / "verification/reference.c",
              ROOT / "verification/upstream_harness.c", ROOT / "include/study.h",
              ROOT / "include/reference.h", ROOT / "config/upstream.lock.json",
              ROOT / "build/upstream/normal/config.h"]
    for directory in (source / "include", source / "src", ROOT / "build/upstream/normal/include"):
        inputs.extend(sorted(directory.rglob("*.h")))
    return list(dict.fromkeys(inputs))


def command(mode: str, bound: int, cbmc: str, *, target: str = "baseline",
            profile: str = "tlv8", capacity: int = 1, case: str = "arbitrary",
            source: Path = UPSTREAM, strategy: str = "default", exact_length: int | None = None,
            query_slot: int | None = None, null_kind: str | None = None) -> list[str]:
    validate_configuration(dict(target=target, profile=profile, capacity=capacity, case=case,
                                bound=bound, strategy=strategy, exact_length=exact_length,
                                query_slot=query_slot, null_kind=null_kind))
    if target == "baseline":
        argv = [cbmc, str(ROOT / "src/tlv.c"), str(ROOT / "verification/harness.c"),
                "-I", str(ROOT / "include"), "--function", "harness", "--c11",
                "--arch", "arm64", "--os", "macos", "--unwind", str(max(17, bound + 1))]
    else:
        source = source.resolve()
        argv = [cbmc, str(source / "src/gsm/tlv_parser.c"), str(ROOT / "src/upstream_config.c"),
                str(ROOT / "verification/reference.c"), str(ROOT / "verification/upstream_harness.c")]
        for include in (ROOT / "include", source / "include", ROOT / "build/upstream/normal",
                        ROOT / "build/upstream/normal/include", Path("/usr/include")):
            argv += ["-I", str(include)]
        # The directed TvLV128 + TV wire has two records, including its truncated variant.
        record_unwind = 3 if case == "tvlv128-tv" else bound // 2 + 1
        argv += ["--function", "harness_one" if target == "osmo-one" else "harness_sequence",
                 "--gcc", "--c11", "--arch", "arm64", "--os", "linux", "--drop-unused-functions",
                 f"-DSTUDY_PROFILE={int(profile == 'ns-ipv4')}", f"-DCAPACITY={capacity}",
                 f"-DBOUNDARY_CASE={CASES[case]}",
                 f'-DSTUDY_NS_SOURCE="{source / "src/gb/gprs_ns2.c"}"',
                 "--unwind", str(bound + 1), "--unwindset", "on_dso_load_tlv.0:257,on_dso_load_tlv.1:257,on_dso_load_study_tlv8.0:257,"
                 f"tlv_parse2.0:{capacity + 1},tlv_parse2.1:{capacity + 1},"
                 f"tlv_parse2.2:{capacity + 1},tlv_parse2.3:{capacity + 1},"
                 f"tlv_parse2.4:{record_unwind},reference_sequence.0:{record_unwind}"]
    argv += STRATEGIES[strategy]
    if exact_length is not None:
        argv.append(f"-DEXACT_LENGTH={exact_length}")
    if query_slot is not None:
        argv.append(f"-DQUERY_SLOT={query_slot}")
    if null_kind is not None:
        argv.append(f"-DEMPTY_NULL={int(null_kind == 'null')}")
    argv += [f"-DMAX_INPUT={bound}", "--json-ui"]
    if mode == "verify":
        argv += ["--bounds-check", "--pointer-check", "--pointer-overflow-check",
                 "--signed-overflow-check", "--unsigned-overflow-check",
                 "--div-by-zero-check", "--undefined-shift-check",
                 "--unwinding-assertions", "--trace"]
        if case == "tvlv128-tv" and exact_length is not None:
            argv += ["--verbosity", "9"]
    else:
        if mode == "cover":
            argv.append("-DENABLE_COVERAGE")
        else:
            argv.append("--no-built-in-assertions")
        argv += ["--cover", "cover" if mode == "cover" else "assume", "--no-unwinding-assertions"]
    return argv


def rss_bytes(peak: int, system: str | None = None) -> int:
    return peak * 1024 if (system or platform.system()) == "Linux" else peak


def measure(argv: list[str], stdout: Path, stderr: Path, timeout: float) -> dict:
    """Reap exactly this child; normalize Darwin bytes and Linux KiB RSS."""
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
            "peak_rss_bytes": rss_bytes(usage.ru_maxrss)}


def output(argv: list[str]) -> str:
    return subprocess.check_output(argv, cwd=ROOT, text=True).strip()


def unique_destination(category: str) -> Path:
    destination = ROOT / "results" / category / (time.strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:10])
    destination.mkdir(parents=True)
    return destination


def upstream_commit() -> str:
    return json.loads((ROOT / "config/upstream.lock.json").read_text())["libosmocore"]["commit"]


def recorded_unwind_properties(config: dict, source: Path = UPSTREAM) -> set[str] | None:
    """Dynamic property IDs observed in the pinned CBMC 6.11.0 experiments.

    --show-properties lists properties before loop unrolling. Its output cannot
    supply these IDs. An empty set denotes observed static loop completion;
    None denotes a configuration without a recorded dynamic inventory.
    """
    target, case, bound = config["target"], config["case"], config["bound"]
    if target != "baseline" and source.resolve() != UPSTREAM.resolve():
        return None
    capacity, profile = config["capacity"], config["profile"]
    strategy = config.get("strategy", "default")
    length = config.get("exact_length")
    input_loops = {"make_input.unwind.0", "make_input.unwind.1", "check_input.unwind.0"}
    sequence_loops = {"tlv_parse2.unwind.4", "reference_sequence.unwind.0"}

    if length is None and capacity == 1:
        if target == "baseline" and bound in (8, 16):
            return {"harness.unwind.0", "harness.unwind.1"}
        if target == "osmo-one" and strategy == "default" and (case, bound) in {
                ("arbitrary", 8), ("arbitrary", 16), ("tvlv127", 129), ("tvlv128", 131)}:
            return input_loops
        if target == "osmo-sequence" and bound == 8 and (case, strategy) in {
                ("arbitrary", "slice"), ("duplicate-smoke", "default")}:
            return input_loops | sequence_loops
    if target == "osmo-one" and case == "tlv255" and strategy == "default" and length in (256, 257):
        return set()
    if (target == "osmo-sequence" and profile == "ns-ipv4" and case == "tvlv128-tv"
            and capacity == 1 and bound == 133 and strategy == "slice" and length in (132, 133)):
        return sequence_loops

    # Exact-length sequence jobs set the bound to the length and fix the query
    # slot. A larger unwind bound can eliminate a dynamic assertion entirely.
    measured_prefix = {("tlv8", 1): 11, ("tlv8", 2): 9, ("ns-ipv4", 1): 14, ("ns-ipv4", 2): 7}
    if (target == "osmo-sequence" and case == "arbitrary" and strategy == "slice"
            and length == bound and config.get("query_slot") is not None
            and bound <= measured_prefix[profile, capacity]):
        if length == 0:
            return set() if config.get("null_kind") is not None else None
        if length == 1 and profile == "tlv8":
            return {"tlv_parse2.unwind.4"}
        return sequence_loops
    return None


def run_configuration(mode: str, config: dict, *, cbmc: str, timeout: float,
                      destination: Path, source: Path = UPSTREAM, log_root: Path | None = None) -> dict:
    log_root = log_root or ROOT
    validate_configuration(config)
    target = config["target"]
    options = {key: config[key] for key in ("strategy", "exact_length", "query_slot", "null_kind") if key in config}
    argv = command(mode, config["bound"], cbmc, target=target, profile=config["profile"],
                   capacity=config["capacity"], case=config["case"], source=source, **options)
    name = "-".join(str(config[key]) for key in ("target", "profile", "bound", "capacity", "case"))
    for key, value in options.items():
        if value is not None and not (key == "strategy" and value == "default"):
            name += f"-{key}-{value}"
    log = destination / f"{name}.json"
    if log.exists() or log.with_suffix(".stderr").exists():
        raise FileExistsError(f"run output already exists: {log}")
    run = {**config, "strategy": config.get("strategy", "default"), "mode": mode, "argv": argv,
           "domain": {"exact_length": config.get("exact_length"), "query_slot": config.get("query_slot"),
                      "null_kind": config.get("null_kind")},
           "unwind": int(argv[argv.index("--unwind") + 1]),
           "unwindset": None if target == "baseline" else argv[argv.index("--unwindset") + 1],
           "model": {"arch": "arm64", "os": "macos" if target == "baseline" else "linux"},
           "source": str(source.resolve()) if target != "baseline" else "baseline",
           "sha256": {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                      for path in source_inputs(target, source)},
           **measure(argv, log, log.with_suffix(".stderr"), timeout)}
    proof_failed = False
    expected_unwinds = None
    if mode == "verify":
        expected_unwinds = recorded_unwind_properties(config, source)
        run["required_unwind_properties"] = sorted(expected_unwinds) if expected_unwinds is not None else None
        if not run["timeout"]:
            try:
                proof_data = json.loads(log.read_text())
            except json.JSONDecodeError:
                proof_data = None
            proof_failed = evaluate("verify", proof_data, run["exitcode"])[0] == "failed"
    expected_properties = None
    if mode == "verify" and not proof_failed and not run["timeout"] and run["exitcode"] == 0:
        remaining = timeout - run["wall_seconds"]
        manifest_log = log.with_suffix(".properties.json")
        manifest_argv = argv + ["--show-properties"]
        manifest = {"argv": manifest_argv, "log": str(manifest_log.relative_to(log_root)),
                    "stderr": str(manifest_log.with_suffix(".stderr").relative_to(log_root)),
                    "timeout_seconds": max(remaining, 0)}
        if remaining > 0:
            manifest.update(measure(manifest_argv, manifest_log, manifest_log.with_suffix(".stderr"), remaining))
            manifest["sha256"] = hashlib.sha256(manifest_log.read_bytes()).hexdigest()
            if not manifest["timeout"] and manifest["exitcode"] == 0:
                try:
                    expected_properties = static_property_names(json.loads(manifest_log.read_text()))
                except json.JSONDecodeError:
                    pass
            for key in ("wall_seconds", "user_seconds", "system_seconds"):
                run[key] += manifest[key]
            run["peak_rss_bytes"] = max(run["peak_rss_bytes"], manifest["peak_rss_bytes"])
            run["timeout"] = manifest["timeout"]
        else:
            manifest.update(timeout=True, exitcode=None)
            run["timeout"] = True
        manifest["property_count"] = len(expected_properties) if expected_properties is not None else None
        run["property_manifest"] = manifest
    counts = {}
    names = {}
    covered_names = []
    coverage_complete = False
    if run["timeout"]:
        verdict = "unresolved"
    else:
        try:
            data = json.loads(log.read_text())
        except json.JSONDecodeError:
            verdict = "unresolved"
        else:
            goals = None
            if mode == "cover":
                names = observed_cover_names(data, target)
                expected = cover_goal_names(target, config["profile"], config["capacity"], config["case"])
                goals = set(names)
                coverage_complete = complete_cover_goals(data, names, expected, run["exitcode"])
                if coverage_complete:
                    covered_names = sorted(names[goal["goal"]] for record in data
                                           for goal in record.get("goals", []) if goal["status"] == "satisfied")
            sites = expected_assumption_sites(config) if mode == "assumptions" else None
            if sites is not None:
                run["required_assumption_sites"] = sorted(sites)
            verdict, counts = evaluate(mode, data, run["exitcode"], expected_goals=goals,
                                       expected_properties=expected_properties,
                                       expected_unwinds=expected_unwinds,
                                       expected_assumption_sites=sites)
            if mode == "verify" and verdict == "passed":
                if target == "baseline":
                    complete = complete_baseline_properties(data, config["bound"], expected_properties)
                else:
                    complete = complete_upstream_properties(data, config)
                if not complete:
                    verdict = "unresolved"
            if mode == "cover" and not coverage_complete:
                verdict = "unresolved"
    if proof_failed:
        verdict = "failed"
    if mode == "cover":
        run.update(named_goals=names, covered_names=covered_names, coverage_complete=coverage_complete)
    run.update(verdict=verdict, status_counts=counts, log=str(log.relative_to(log_root)))
    return run


def observed_cover_names(data: list, target: str) -> dict[str, str]:
    if target == "baseline":
        return cover_labels_at_source(data, ROOT / "verification/harness.c", "harness")
    function = "harness_one" if target == "osmo-one" else "harness_sequence"
    return cover_labels_at_source(data, ROOT / "verification/upstream_harness.c", function)


def cover_labels_at_source(data: list, harness: Path, function: str) -> dict[str, str]:
    """Resolve COV goals using their actual source location after preprocessing."""
    lines = harness.read_text().splitlines()
    names = {}
    if not isinstance(data, list):
        return names
    for record in data:
        if not isinstance(record, dict) or not isinstance(record.get("goals", []), list):
            return {}
        for goal in record.get("goals", []):
            if not isinstance(goal, dict) or not isinstance(goal.get("goal"), str):
                return {}
            location = goal.get("sourceLocation", {})
            if not isinstance(location, dict) or not isinstance(location.get("file", ""), str):
                return {}
            if location.get("function") != function or Path(location.get("file", "")).name != harness.name:
                continue
            try:
                index = int(location.get("line", "")) - 2
            except (TypeError, ValueError):
                return {}
            if 0 <= index < len(lines):
                label = lines[index].strip()
                if label.startswith("cover_") and label.endswith(":"):
                    names[goal["goal"]] = label[:-1]
    return names


def complete_baseline_properties(data: list, bound: int, inventory: set) -> bool:
    """Match semantic contracts in addition to the independently emitted static IDs."""
    required = {
        "header truncation iff fewer than two input bytes",
        "value truncation iff declared record exceeds available bytes",
        "success iff the complete declared record is available",
        "failure clears the type", "failure clears the payload length",
        "failure clears the value offset", "failure consumes no bytes",
    }
    if bound > 0:
        required.add("parser leaves every input byte unchanged")
    if bound >= 2:
        required.update({
            "success preserves the encoded type", "success preserves the encoded payload length",
            "success value begins immediately after the header", "success consumes exactly one encoded record",
            "half-open value interval starts within the input", "half-open value interval ends within the input",
            "success payload fits after the header",
        })
    properties = [item for record in data for item in record.get("result", [])]
    static = {item["property"] for item in properties if ".unwind." not in item["property"]}
    descriptions = {item["description"] for item in properties if item["property"].startswith("harness.assertion.")
                    and isinstance(item.get("description"), str)}
    return static == inventory and required <= descriptions


def missing_upstream_contracts(data: list, config: dict) -> set[str]:
    """Identify source assertions missing from domains where their guards can run."""
    length = config.get("exact_length")
    if config["target"] == "osmo-one":
        required = {"harness_one.assertion.1": "one: exact status and consumption"}
        # Both profiles have a two-byte minimum record. The 256-byte TLV255
        # partition contains only the truncated form of that directed record.
        if config["bound"] >= 2 and not (config["case"] == "tlv255" and length == 256):
            required.update({
                "harness_one.assertion.2": "one: encoded tag",
                "harness_one.assertion.3": "one: payload length",
                "harness_one.assertion.4": "one: payload starts at exact wire offset",
            })
    else:
        required = {"harness_sequence.assertion.1": "sequence: exact status and count including dropped records"}
        # An arbitrary sequence may be empty. Exact length one cannot hold a
        # complete record. The 132-byte TvLV128 + TV partition is truncated.
        if not ((config["case"] == "arbitrary" and length == 1)
                or (config["case"] == "tvlv128-tv" and length == 132)):
            required.update({
                "harness_sequence.assertion.2": "sequence: first K occurrence offsets and absent slots",
                "harness_sequence.assertion.3": "sequence: first K occurrence lengths and absent slots",
            })
    if config["bound"] > 0 and length != 0:
        required["check_input.assertion.1"] = "input bytes are preserved"
    observed = {item.get("property"): item.get("description")
                for record in data for item in record.get("result", [])}
    return {identifier for identifier, text in required.items() if observed.get(identifier) != text}


def complete_upstream_properties(data: list, config: dict) -> bool:
    return not missing_upstream_contracts(data, config)


def static_property_names(data: list) -> set | None:
    """Read the pre-unroll property census emitted by --show-properties."""
    if not isinstance(data, list):
        return None
    names = []
    for record in data:
        if (not isinstance(record, dict) or record.get("messageType") == "ERROR"
                or not isinstance(record.get("properties", []), list)):
            return None
        for item in record.get("properties", []):
            if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"]:
                return None
            names.append(item["name"])
    return set(names) if names and len(names) == len(set(names)) else None



def complete_cover_goals(data: list, names: dict, expected: set, exitcode: int) -> bool:
    """A complete census may include unreachable goals in a partition."""
    if exitcode != 0 or not isinstance(data, list):
        return False
    identifiers = []
    for record in data:
        if (not isinstance(record, dict) or record.get("messageType") == "ERROR"
                or not isinstance(record.get("goals", []), list)):
            return False
        if "goals" not in record:
            continue
        goals = record["goals"]
        if any(not isinstance(goal, dict) or not isinstance(goal.get("goal"), str)
               or goal.get("status") not in ("satisfied", "failed") for goal in goals):
            return False
        if (type(record.get("totalGoals")) is not int or record["totalGoals"] != len(goals)
                or type(record.get("goalsCovered")) is not int
                or record["goalsCovered"] != sum(goal["status"] == "satisfied" for goal in goals)):
            return False
        identifiers.extend(goal["goal"] for goal in goals)
    return (bool(identifiers) and len(identifiers) == len(set(identifiers))
            and set(identifiers) == set(names) and set(names.values()) == expected
            and len(names) == len(expected))


def cover_goal_names(target: str, profile: str, capacity: int, case: str) -> set[str]:
    if target == "baseline":
        return set(GOALS)
    function = "harness_one" if target == "osmo-one" else "harness_sequence"
    if target == "osmo-one":
        labels = ["call", "return", "success"]
        if case == "arbitrary":
            labels.append("header")
        labels.append("value")
        if profile == "ns-ipv4" and case == "arbitrary":
            labels.append("unknown")
        if case == "arbitrary":
            labels += ["empty_null", "empty_nonnull", "zero", "nonzero", "suffix"]
            if profile == "ns-ipv4":
                labels += ["long_header", "short_tvlv", "long_tvlv", "fixed", "tv", "ipv4"]
    else:
        labels = ["call", "return", "success"]
        if case == "arbitrary":
            labels += ["header", "value"]
            if profile == "ns-ipv4":
                labels.append("unknown")
            labels += ["empty_null", "empty_nonnull", "one", "first_error", "prefix_error", "multiple"]
            if profile == "ns-ipv4":
                labels.append("mixed")
        if case in ("arbitrary", "duplicate-smoke"):
            labels.append("duplicate")
            if case == "arbitrary" or capacity == 1:
                labels.append("dropped")
            if capacity == 2:
                labels.append("second_slot")
        if case in ("tlv255", "tvlv127", "tvlv128", "tvlv128-tv"):
            labels.append("truncated")
    return {f"cover_{function.removeprefix('harness_')}_{label}" for label in labels}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("verify", "cover", "assumptions"))
    parser.add_argument("--cbmc", default="cbmc")
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--target", choices=("baseline", "osmo-one", "osmo-sequence"), default="baseline")
    parser.add_argument("--profile", choices=("tlv8", "ns-ipv4"), default="tlv8")
    parser.add_argument("--bounds", type=int, nargs="+", default=[8, 16])
    parser.add_argument("--capacity", type=int, choices=(1, 2), default=1)
    parser.add_argument("--case", choices=tuple(CASES), default="arbitrary")
    parser.add_argument("--strategy", choices=tuple(STRATEGIES), default="default")
    parser.add_argument("--exact-length", type=int)
    parser.add_argument("--query-slot", type=int)
    parser.add_argument("--null-kind", choices=("null", "nonnull"))
    parser.add_argument("--matrix", action="store_true")
    parser.add_argument("--source", type=Path, default=UPSTREAM)
    args = parser.parse_args()
    if not 0 < args.timeout < float("inf") or any(not 0 <= bound <= 65535 for bound in args.bounds):
        parser.error("timeout must be positive finite seconds; bounds must be 0..65535")
    if args.matrix and any(value is not None for value in (args.exact_length, args.query_slot, args.null_kind)):
        parser.error("partitions cannot be combined with --matrix")
    configurations = matrix_configurations() if args.matrix else [
        dict(target=args.target, profile=args.profile, capacity=args.capacity, case=args.case, bound=bound)
        for bound in args.bounds]
    for config in configurations:
        config.update(strategy=args.strategy, exact_length=args.exact_length,
                      query_slot=args.query_slot, null_kind=args.null_kind)
        try:
            validate_configuration(config)
        except ValueError as error:
            parser.error(str(error))
    memory_limit_file = Path("/sys/fs/cgroup/memory.max")
    memory_limit = memory_limit_file.read_text().strip() if memory_limit_file.is_file() else "max"
    metadata = {
        "tool_sha256": {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in (Path(__file__), ROOT / "scripts/replay_counterexample.py")},
        "cbmc": output([args.cbmc, "--version"]),
        "compiler": output([os.environ.get("CC", "cc"), "--version"]),
        "python": sys.version, "os": platform.platform(), "arch": platform.machine(),
        "git_head": output(["git", "rev-parse", "HEAD"]),
        "git_dirty": bool(output(["git", "status", "--porcelain"])),
        "upstream_commit": upstream_commit() if any(c["target"] != "baseline" for c in configurations) else None,
        "timeout_seconds": args.timeout,
        "container_memory_limit_bytes": int(memory_limit) if memory_limit.isdigit() else None,
    }
    destination = unique_destination("cbmc-" + args.mode)
    (destination / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    runs = []
    for config in configurations:
        run = run_configuration(args.mode, config, cbmc=args.cbmc, timeout=args.timeout,
                                destination=destination, source=args.source)
        runs.append(run)
        (destination / "summary.json").write_text(json.dumps({"metadata": metadata, "runs": runs}, indent=2) + "\n")
        print(f"{args.mode} {run['target']} {run['profile']} N={run['bound']} K={run['capacity']} "
              f"{run['case']}: {run['verdict']} {run['status_counts']}; "
              f"{run['wall_seconds']:.3f}s RSS={run['peak_rss_bytes']} bytes; {run['log']}", flush=True)
    return int(any(run["verdict"] != "passed" for run in runs))


if __name__ == "__main__":
    sys.exit(main())
