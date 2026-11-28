"""Counterexamples use explicit input markers and exact binary scalars."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
import subprocess

spec = importlib.util.spec_from_file_location("replay", Path(__file__).resolve().parents[1] / "scripts/replay_counterexample.py")
replay = importlib.util.module_from_spec(spec)
if spec.loader and Path(spec.origin).exists():
    spec.loader.exec_module(replay)


def marker(name, *values):
    return {"stepType": "input", "inputID": name,
            "values": [{"binary": f"{v:032b}", "data": "deliberately misleading"} for v in values]}


def trace(length=2, byte_markers=None):
    if byte_markers is None:
        byte_markers = [marker("case_byte", 0, 0), marker("case_byte", 1, 255)]
    return [marker("case_len", length), *byte_markers,
            marker("case_null", 0), marker("case_capacity", 2)]


class ReplayTests(unittest.TestCase):
    def extract(self, steps):
        return replay.extract_case(steps, target="osmo-one", profile="tlv8", upstream_sha="abc", failed_property="p")

    def test_bytes_come_from_binary_not_printable_data(self):
        self.assertEqual(self.extract(trace())["input_hex"], "00ff")

    def test_empty_input_is_a_valid_generic_case(self):
        self.assertEqual(self.extract(trace(0, []))["input_hex"], "")

    def test_incomplete_duplicate_out_of_range_and_missing_markers_rejected(self):
        bad = [trace(2, [marker("case_byte", 0, 7)]),
               trace(2, [marker("case_byte", 0, 7), marker("case_byte", 0, 8)]),
               trace(2, [marker("case_byte", 0, 7), marker("case_byte", 2, 8)]),
               trace()[:-1], trace() + [marker("case_len", 2)]]
        for steps in bad:
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                self.extract(steps)

    def test_nonempty_null_rejected(self):
        steps = trace()
        steps[-2] = marker("case_null", 1)
        with self.assertRaises(ValueError):
            self.extract(steps)

    def test_native_verdict_distinguishes_tool_errors(self):
        self.assertEqual(replay.native_verdict(0, "MATCH\n"), "passed")
        self.assertEqual(replay.native_verdict(2, "CONTRACT MISMATCH: status-consumption\n"), "mismatch")
        self.assertEqual(replay.native_verdict(1, "AddressSanitizer: heap-buffer-overflow"), "sanitizer")
        self.assertEqual(replay.native_verdict(1, "bad input"), "error")


class TraceSelectionTests(unittest.TestCase):
    def test_selects_only_requested_failed_property(self):
        data = [{"result": [{"property": "other", "status": "FAILURE", "trace": []},
                            {"property": "wanted", "status": "FAILURE", "trace": trace()}]}]
        cases = replay.failed_cases(data, target="osmo-one", profile="tlv8", upstream_sha="abc", property_id="wanted")
        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0]["failed_property"], "wanted")


class TraceSizeTests(unittest.TestCase):
    def test_impossible_trace_length_is_rejected_before_allocating_index_set(self):
        with self.assertRaises(ValueError):
            replay.extract_case(trace(1 << 63, []), target="osmo-one", profile="tlv8",
                                upstream_sha="abc", failed_property="p")


class NativeProtocolTests(unittest.TestCase):
    def test_success_requires_one_unambiguous_stdout_match(self):
        for stdout, stderr in (("", ""), ("MATCH\nMATCH\n", ""), ("", "MATCH\n"),
                               ("CONTRACT MISMATCH: tag\n", ""),
                               ("MATCH\nCONTRACT MISMATCH: tag\n", ""),
                               ("MATCH\n", "CONTRACT MISMATCH: length\n")):
            with self.subTest(stdout=stdout, stderr=stderr):
                self.assertEqual(replay.native_verdict(0, stdout, stderr), "error")
        self.assertEqual(replay.native_verdict(2, "MATCH\nCONTRACT MISMATCH: tag\n"), "error")
        self.assertEqual(replay.native_verdict(0, "MATCH\n", "runtime error: test"), "sanitizer")

    def test_each_known_mismatch_has_an_exact_category(self):
        for kind in ("status-consumption", "tag", "length", "value-offset", "status-count",
                     "retained-offset", "retained-length", "input-preservation"):
            output = f"CONTRACT MISMATCH: {kind}\n"
            with self.subTest(kind=kind):
                self.assertEqual(replay.mismatch_kind(output), kind)
                self.assertEqual(replay.native_verdict(2, output), "mismatch")

    def test_exit_two_without_unique_known_category_is_an_error(self):
        for output in ("", "CONTRACT MISMATCH", "CONTRACT MISMATCH: unknown\n",
                       "CONTRACT MISMATCH: tag junk\n",
                       "CONTRACT MISMATCH: tag\nCONTRACT MISMATCH: length\n"):
            with self.subTest(output=output):
                self.assertEqual(replay.native_verdict(2, output), "error")


class ReplayProtocolTests(unittest.TestCase):
    def test_result_retains_stdout_category_and_rejects_stderr_only_marker(self):
        case = {"schema": 1, "target": "osmo-one", "profile": "tlv8", "capacity": 1,
                "input_hex": "", "null_kind": "null"}
        for stdout, stderr, verdict, kind in (
                ("CONTRACT MISMATCH: value-offset\n", "", "mismatch", "value-offset"),
                ("", "CONTRACT MISMATCH: value-offset\n", "error", None),
                ("CONTRACT MISMATCH: tag\n", "AddressSanitizer: heap-buffer-overflow", "sanitizer", None),
                ("CONTRACT MISMATCH: unknown\n", "", "error", None)):
            completed = subprocess.CompletedProcess([], 2, stdout=stdout, stderr=stderr)
            with self.subTest(stdout=stdout, stderr=stderr), patch.dict("os.environ", {
                    "ASAN_OPTIONS": "verbosity=1:log_path=report"}), patch.object(
                    replay.subprocess, "run", return_value=completed) as run:
                result = replay.replay_case(case, Path("unused-test-binary"))
                self.assertEqual(run.call_args.kwargs["env"]["ASAN_OPTIONS"],
                                 "verbosity=1:log_path=report:log_path=stderr")
                self.assertEqual(result["verdict"], verdict)
                self.assertEqual(result["mismatch_kind"], kind)


if __name__ == "__main__":
    unittest.main()
