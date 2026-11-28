#!/usr/bin/env python3
"""Extract explicit CBMC input markers and replay them against the native driver."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def binary_scalar(value: dict) -> int:
    """CBMC's printable `data` may be a character literal; only binary is exact."""
    bits = value.get("binary", "")
    if not bits or any(bit not in "01" for bit in bits):
        raise ValueError("input marker has no concrete binary scalar")
    return int(bits, 2)


def extract_case(trace: list, *, target: str, profile: str, upstream_sha: str,
                 failed_property: str) -> dict:
    scalars = {}
    byte_values = {}
    for step in trace:
        if step.get("stepType") != "input":
            continue
        name = step.get("inputID")
        if name not in ("case_len", "case_byte", "case_null", "case_capacity"):
            continue
        values = [binary_scalar(value) for value in step.get("values", [])]
        if name == "case_byte":
            if len(values) != 2 or values[0] in byte_values or values[1] > 255:
                raise ValueError("invalid or duplicate case_byte marker")
            byte_values[values[0]] = values[1]
        else:
            if len(values) != 1 or name in scalars:
                raise ValueError(f"invalid or duplicate {name} marker")
            scalars[name] = values[0]
    if set(scalars) != {"case_len", "case_null", "case_capacity"}:
        raise ValueError("incomplete case markers")
    length = scalars["case_len"]
    if length > 65535:
        raise ValueError("trace length exceeds the runner's supported domain")
    if set(byte_values) != set(range(length)):
        raise ValueError("missing or out-of-range byte markers")
    if scalars["case_null"] not in (0, 1) or (length and scalars["case_null"]):
        raise ValueError("invalid NULL case")
    if scalars["case_capacity"] not in (1, 2):
        raise ValueError("invalid capacity")
    return {"schema": 1, "target": target, "profile": profile,
            "capacity": scalars["case_capacity"],
            "null_kind": "null" if scalars["case_null"] else "nonnull",
            "input_hex": bytes(byte_values[index] for index in range(length)).hex(),
            "upstream_sha": upstream_sha,
            "failed_property": failed_property}


def failed_cases(data: list, *, property_id: str | None = None, **metadata) -> list[dict]:
    return [extract_case(item["trace"], failed_property=item["property"], **metadata)
            for record in data for item in record.get("result", [])
            if item.get("status") == "FAILURE" and "trace" in item
            and (property_id is None or item.get("property") == property_id)]


MISMATCH_KINDS = frozenset(("status-consumption", "tag", "length", "value-offset", "status-count",
                            "retained-offset", "retained-length", "input-preservation"))


def mismatch_kind(stdout: str) -> str | None:
    lines = [line for line in stdout.splitlines() if line.startswith("CONTRACT MISMATCH")]
    if len(lines) != 1:
        return None
    prefix = "CONTRACT MISMATCH: "
    kind = lines[0].removeprefix(prefix)
    return kind if lines[0].startswith(prefix) and kind in MISMATCH_KINDS else None


def has_sanitizer_error(stdout: str, stderr: str) -> bool:
    # Verbose ASan also prints informational lines under its own name.
    pattern = (r"runtime error:|(?:ERROR|SUMMARY): (?:AddressSanitizer|UndefinedBehaviorSanitizer):"
               r"|(?:AddressSanitizer|UndefinedBehaviorSanitizer):[ \t]*(?:[A-Z]{2,}|[a-z]+(?:-[a-z]+)+)\b")
    return re.search(pattern, stdout) is not None or re.search(pattern, stderr) is not None


def sanitizer_environment() -> dict[str, str]:
    """Keep recoverable diagnostics in the output captured by the verifier."""
    env = os.environ.copy()
    for name in ("ASAN_OPTIONS", "UBSAN_OPTIONS"):
        options = env.get(name)
        env[name] = options + ":log_path=stderr" if options else "log_path=stderr"
    return env


def native_verdict(exitcode: int, stdout: str, stderr: str = "") -> str:
    if has_sanitizer_error(stdout, stderr):
        return "sanitizer"
    if any(line == "MATCH" or line.startswith("CONTRACT MISMATCH") for line in stderr.splitlines()):
        return "error"
    if exitcode == 0 and stdout.splitlines() == ["MATCH"]:
        return "passed"
    if exitcode == 2 and "MATCH" not in stdout.splitlines() and mismatch_kind(stdout):
        return "mismatch"
    return "error"


def replay_case(case: dict, binary: Path, *, timeout: float = 120) -> dict:
    if case["schema"] != 1 or case["target"] not in ("osmo-one", "osmo-sequence"):
        raise ValueError("unsupported replay schema or target")
    data = bytes.fromhex(case["input_hex"])
    if case["profile"] not in ("tlv8", "ns-ipv4") or case["capacity"] not in (1, 2):
        raise ValueError("unsupported replay profile/capacity")
    if case["null_kind"] not in ("null", "nonnull") or (data and case["null_kind"] == "null"):
        raise ValueError("invalid NULL case")
    with tempfile.TemporaryDirectory(prefix="cbmc-replay-") as directory:
        input_path = Path(directory) / "input.bin"
        input_path.write_bytes(data)
        argv = [str(binary.resolve()), "--target", case["target"].removeprefix("osmo-"),
                "--profile", case["profile"], "--capacity", str(case["capacity"]),
                "--input", str(input_path), "--null-empty", str(int(case["null_kind"] == "null"))]
        try:
            run = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                                 env=sanitizer_environment())
        except subprocess.TimeoutExpired:
            return {"argv": argv, "verdict": "unresolved", "timeout": True}
    verdict = native_verdict(run.returncode, run.stdout, run.stderr)
    return {"argv": argv, "exitcode": run.returncode, "stdout": run.stdout,
            "stderr": run.stderr, "verdict": verdict,
            "mismatch_kind": mismatch_kind(run.stdout) if verdict == "mismatch" else None}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path, nargs="?")
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--extract", type=Path, metavar="CBMC_JSON")
    parser.add_argument("--property", dest="property_id")
    parser.add_argument("--target", choices=("osmo-one", "osmo-sequence"))
    parser.add_argument("--profile", choices=("tlv8", "ns-ipv4"))
    parser.add_argument("--upstream-sha")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--timeout", type=float, default=120)
    args = parser.parse_args()
    if not 0 < args.timeout < float("inf"):
        parser.error("--timeout must be positive finite seconds")
    if args.extract:
        if not args.target or not args.profile or not args.output or args.case or args.binary:
            parser.error("--extract requires --target, --profile and --output, without a replay case/binary")
        upstream_sha = args.upstream_sha or json.loads(
            (Path(__file__).resolve().parents[1] / "config/upstream.lock.json").read_text())["libosmocore"]["commit"]
        cases = failed_cases(json.loads(args.extract.read_text()), property_id=args.property_id,
                             target=args.target, profile=args.profile, upstream_sha=upstream_sha)
        if len(cases) != 1:
            parser.error("extraction requires exactly one complete failed trace; select --property")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(cases[0], indent=2) + "\n")
        print(args.output)
        return 0
    if not args.case or not args.binary:
        parser.error("replay requires CASE --binary PATH")
    result = replay_case(json.loads(args.case.read_text()), args.binary, timeout=args.timeout)
    print(json.dumps(result, indent=2))
    return int(result["verdict"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
