#!/usr/bin/env python3
"""Check the native parser and its test oracle against the pinned source."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

from build_upstream import LOCK_PATH, ROOT, prepare_source
from replay_counterexample import has_sanitizer_error, sanitizer_environment

SHIM = ROOT / "tests/native_shim"
CONTROL_CASES = (
    "truncated_header", "consumption_first_record", "consumption_two_records",
    "duplicate_k1", "duplicate_k1_parse_api", "empty_vs_missing", "duplicate_k2",
)
NEGATIVE_PROPERTIES = {
    "truncated_header_failure_as_success": "harness_one.assertion.1",
    "consumption_one_plus1": "harness_one.assertion.1",
    "consumption_one_minus1": "harness_one.assertion.1",
    "consumption_second_start_plus1": "harness_sequence.assertion.2",
    "consumption_second_start_minus1": "harness_sequence.assertion.2",
    "duplicate_k1_second_value_retained": "harness_sequence.assertion.2",
    "duplicate_k1_count_one": "harness_sequence.assertion.1",
    "empty_value_reported_absent": "harness_sequence.assertion.2",
    "missing_tag_reported_empty": "harness_sequence.assertion.2",
    "empty_value_length_one": "harness_sequence.assertion.3",
    "missing_tag_length_one": "harness_sequence.assertion.3",
    "duplicate_k2_third_overwrites_slot1": "harness_sequence.assertion.2",
    "duplicate_k2_third_overwrites_slot0": "harness_sequence.assertion.2",
    "duplicate_k2_slots_swapped": "harness_sequence.assertion.2",
    "duplicate_k2_count_two": "harness_sequence.assertion.1",
}


def validate_output(suite: str, stdout: str) -> bool:
    lines = stdout.splitlines()
    if suite == "control":
        expected = [f"CASE {name} CONTROL PASS" for name in CONTROL_CASES]
        expected.append(f"SUMMARY control={len(CONTROL_CASES)} negative=0 failures=0")
        return Counter(lines) == Counter(expected)
    if suite == "negative":
        expected = [f"CASE {name} NEGATIVE DETECTED {prop} expected={prop}"
                    for name, prop in NEGATIVE_PROPERTIES.items()]
        expected.append(f"SUMMARY control=0 negative={len(NEGATIVE_PROPERTIES)} failures=0")
        return Counter(lines) == Counter(expected)
    if not lines:
        return False
    if suite == "upstream_native":
        match = re.fullmatch(r"PASS: (\d+) upstream/reference fixtures and sequence prefixes", lines[-1])
        return match is not None and int(match[1]) >= 871
    if suite == "tvlv_equivalence_native":
        return lines[-1] == "PASS: 2688 single-record pairs and 2688 pairs with a TV suffix"
    if suite == "guard_page":
        expected = [f"CASE guard profile={profile} size={size} PASS"
                    for profile in (0, 1) for size in range(17)]
        expected += [f"CASE guard {encoding} {api} PASS"
                     for encoding in ("tlv8", "tvlv-short", "tvlv-long")
                     for api in ("one", "k1", "k2")]
        return (lines[-1] == "PASS guard-page parser reads: 111 calls"
                and Counter(lines[:-1]) == Counter(expected))
    raise ValueError(f"unknown native suite: {suite}")


def compiler_command(explicit: str | None) -> list[str]:
    raw = explicit or os.environ.get("CC")
    if raw:
        if shutil.which(raw):
            return [raw]
        argv = shlex.split(raw, posix=os.name != "nt")
        if os.name == "nt":
            argv = [word.removeprefix('"').removesuffix('"') for word in argv]
        if argv and shutil.which(argv[0]):
            return argv
        raise SystemExit(f"C compiler not found: {raw}")
    for candidate in ("cc", "clang", "gcc", "tcc"):
        if shutil.which(candidate):
            return [candidate]
    raise SystemExit("C compiler not found; set CC or pass --cc")


def run_command(argv: list[str], timeout: float, *, env: dict[str, str] | None = None) -> dict:
    start = time.monotonic()
    try:
        process = subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=timeout, env=env)
        code, out, err = process.returncode, process.stdout, process.stderr
    except subprocess.TimeoutExpired as exc:
        code, out, err = None, exc.stdout or b"", exc.stderr or b""
    return {"argv": argv, "returncode": code, "timed_out": code is None,
            "stdout": out.decode("utf-8", "replace"), "stderr": err.decode("utf-8", "replace"),
            "duration_s": round(time.monotonic() - start, 3)}


def run_suite(executable: Path, compile_argv: list[str], modes: dict[str, list[str]],
              timeout: float) -> dict:
    compile_run = run_command([*compile_argv, "-o", str(executable)], 120)
    result = {"compile": compile_run, "runs": {}, "ok": False}
    if compile_run["returncode"] != 0:
        print(compile_run["stderr"] or compile_run["stdout"] or "Compilation timed out", file=sys.stderr)
        return result
    for suite, args in modes.items():
        run = run_command([str(executable), *args], timeout, env=sanitizer_environment())
        run["ok"] = (run["returncode"] == 0 and not has_sanitizer_error(run["stdout"], run["stderr"])
                     and validate_output(suite, run["stdout"]))
        result["runs"][suite] = run
        print(f"{suite}: {'PASS' if run['ok'] else 'FAIL'}")
        if not run["ok"]:
            print(run["stdout"] + run["stderr"], file=sys.stderr)
    result["ok"] = all(run["ok"] for run in result["runs"].values())
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", help="C compiler command (defaults to CC or a compiler on PATH)")
    parser.add_argument("--timeout", type=float, default=120, help="timeout in seconds per test binary")
    parser.add_argument("--skip-existing", action="store_true", help="omit existing fixture and TvLV sweeps")
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be a positive finite number")
    cc = compiler_command(args.cc)
    source = prepare_source()
    pinned = json.loads(LOCK_PATH.read_text())["libosmocore"]
    parser_c = source / "src/gsm/tlv_parser.c"
    flags = ["-I", str(ROOT / "include"), "-I", str(SHIM / "include"), "-I", str(source / "include")]
    if Path(cc[0]).stem.lower() == "tcc":
        # TCC 0.9.27 lacks these keywords. A negative array bound still fails compilation.
        flags += ["-D__thread=", "-D_Static_assert(a,b)=extern char study_static_assert[(a)?1:-1]"]
    else:
        flags += ["-std=gnu11"]
    common = [*cc, *flags, str(parser_c), str(SHIM / "native_config.c")]
    reference = ROOT / "verification/reference.c"
    jobs = {
        "defect_detection": ([reference, ROOT / "tests/test_defect_detection.c"],
                             [], {"control": ["control"], "negative": ["negative"]}),
        "guard_page": ([SHIM / "guard_parser.c"], [], {"guard_page": []}),
    }
    if not args.skip_existing:
        jobs["upstream_native"] = ([reference, ROOT / "tests/test_upstream.c"], [], {"upstream_native": []})
        jobs["tvlv_equivalence_native"] = (
            [ROOT / "verification/tvlv_equivalence.c", ROOT / "tests/test_tvlv_equivalence.c"],
            ["-DTVLV_NATIVE", "-UNDEBUG"], {"tvlv_equivalence_native": []})
    suites = {}
    inputs = {parser_c, LOCK_PATH, SHIM / "native_config.c", *SHIM.rglob("*.h"),
              ROOT / "tests/tlv_wire_fixtures.h",
              ROOT / "include/reference.h", ROOT / "include/study.h",
              ROOT / "scripts/build_upstream.py", ROOT / "scripts/replay_counterexample.py",
              Path(__file__).resolve()}
    with tempfile.TemporaryDirectory(prefix="defect-", dir=ROOT / "build") as tmp:
        for name, (sources, extra, modes) in jobs.items():
            inputs.update(sources)
            executable = Path(tmp) / (name + (".exe" if os.name == "nt" else ""))
            suites[name] = run_suite(executable, [*common, *extra, *map(str, sources)], modes, args.timeout)

    passed = all(suite["ok"] for suite in suites.values())
    created = datetime.now(timezone.utc)
    results = ROOT / "results/defect-detection"
    results.mkdir(parents=True, exist_ok=True)
    destination = Path(tempfile.mkdtemp(prefix=created.strftime("%Y%m%dT%H%M%SZ-"), dir=results))
    summary = {
        "schema": 2, "run_id": destination.name, "created_utc": created.isoformat(),
        "platform": platform.platform(), "python": platform.python_version(),
        "compiler": run_command([*cc, "-v"], 30), "upstream": pinned,
        "source_hashes": {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in sorted(inputs)},
        "skip_existing": args.skip_existing, "suites": suites, "all_passed": passed,
    }
    (destination / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Summary: {destination / 'summary.json'}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
