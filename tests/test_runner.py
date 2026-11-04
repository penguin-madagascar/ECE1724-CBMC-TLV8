"""Fail-closed verdict tests using representative CBMC JSON records."""
import copy
import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/run_cbmc.py"
spec = importlib.util.spec_from_file_location("run_cbmc", SCRIPT)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class VerdictTests(unittest.TestCase):
    def setUp(self):
        self.safety = [{"result": [
            {"property": "harness.assertion.1", "status": "SUCCESS"},
            {"property": "harness.unwind.0", "status": "SUCCESS"}]},
            {"cProverStatus": "success"}]
        self.cover = [{"goals": [{"goal": f"harness.coverage.{index}", "description": "condition",
                                   "status": "satisfied"}
                                  for index, name in enumerate((
            "cover_parser_call", "cover_normal_return", "cover_empty_null",
            "cover_empty_nonnull", "cover_truncated_header", "cover_truncated_value",
            "cover_success_zero_length", "cover_success_nonzero_length",
            "cover_success_trailing_data"), 1)]}]

    def verdict(self, mode, data, exitcode=0):
        return runner.evaluate(mode, data, exitcode)[0]

    def test_only_assumptions_disables_unrelated_builtin_assertions(self):
        for mode in ("verify", "cover", "assumptions"):
            with self.subTest(mode=mode):
                self.assertEqual(
                    "--no-built-in-assertions" in runner.command(mode, 8, "cbmc"),
                    mode == "assumptions")

    def test_valid_safety(self):
        self.assertEqual(self.verdict("verify", self.safety), "passed")

    def test_failure_and_unknown_property_status(self):
        for status in ("FAILURE", "UNKNOWN", None):
            data = copy.deepcopy(self.safety)
            data[0]["result"][0]["status"] = status
            self.assertEqual(self.verdict("verify", data), "failed")

    def test_missing_final_status_and_empty_results(self):
        for data in (self.safety[:1], [{"result": []}, {"cProverStatus": "success"}], []):
            self.assertEqual(self.verdict("verify", data), "failed")

    def test_missing_unwind(self):
        self.safety[0]["result"].pop()
        self.assertEqual(self.verdict("verify", self.safety), "failed")

    def test_valid_cover(self):
        self.assertEqual(self.verdict("cover", self.cover), "passed")

    def test_unreachable_cover_even_with_exit_zero(self):
        self.cover[0]["goals"][0]["status"] = "failed"
        self.assertEqual(self.verdict("cover", self.cover), "failed")

    def test_empty_and_missing_named_goals(self):
        for goals in ([], self.cover[0]["goals"][:-1]):
            self.assertEqual(self.verdict("cover", [{"goals": goals}]), "failed")

    def test_nonzero_exit_overrides_success(self):
        self.assertEqual(self.verdict("verify", self.safety, 10), "failed")
        self.assertEqual(self.verdict("cover", self.cover, 10), "failed")

    def test_assumptions_require_all_returned_goals(self):
        data = [{"goals": [{"description": "before", "status": "satisfied"},
                            {"description": "after", "status": "satisfied"}]}]
        self.assertEqual(self.verdict("assumptions", data), "passed")
        data[0]["goals"][1]["status"] = "failed"
        self.assertEqual(self.verdict("assumptions", data), "failed")


if __name__ == "__main__":
    unittest.main()
