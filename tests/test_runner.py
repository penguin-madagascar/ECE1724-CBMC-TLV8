"""Fail-closed verdict tests using representative CBMC JSON records."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest
import sys
import tempfile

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
            self.assertEqual(self.verdict("verify", data), "failed" if status == "FAILURE" else "unresolved")

    def test_missing_final_status_and_empty_results(self):
        for data in (self.safety[:1], [{"result": []}, {"cProverStatus": "success"}], []):
            self.assertEqual(self.verdict("verify", data), "unresolved")

    def test_missing_unwind(self):
        self.safety[0]["result"].pop()
        self.assertEqual(self.verdict("verify", self.safety), "unresolved")

    def test_valid_cover(self):
        self.assertEqual(self.verdict("cover", self.cover), "passed")

    def test_unreachable_cover_even_with_exit_zero(self):
        self.cover[0]["goals"][0]["status"] = "failed"
        self.assertEqual(self.verdict("cover", self.cover), "failed")

    def test_empty_and_missing_named_goals(self):
        for goals in ([], self.cover[0]["goals"][:-1]):
            self.assertEqual(self.verdict("cover", [{"goals": goals}]), "unresolved")

    def test_nonzero_exit_overrides_success(self):
        self.assertEqual(self.verdict("verify", self.safety, 10), "failed")
        self.assertEqual(self.verdict("cover", self.cover, 10), "failed")

    def test_assumptions_require_all_returned_goals(self):
        data = json.loads((runner.ROOT / "tests/cases/cbmc/assumptions-one-tlv8.json").read_text())
        self.assertEqual(self.verdict("assumptions", data), "passed")
        data[0]["goals"][1]["status"] = "failed"
        self.assertEqual(self.verdict("assumptions", data), "failed")



class UpstreamRunnerTests(unittest.TestCase):
    def test_linux_rss_is_kib(self):
        self.assertEqual(runner.rss_bytes(123, "Linux"), 123 * 1024)
        self.assertEqual(runner.rss_bytes(123, "Darwin"), 123)

    def test_upstream_command_keeps_full_source_and_unwind_checks(self):
        argv = runner.command("verify", 16, "cbmc", target="osmo-sequence", profile="ns-ipv4", capacity=2)
        self.assertIn(str(runner.ROOT / "build/upstream/source/src/gsm/tlv_parser.c"), argv)
        self.assertEqual(argv[argv.index("--os") + 1], "linux")
        self.assertIn("--unwinding-assertions", argv)
        self.assertIn("--unwindset", argv)
        self.assertIn("257", argv[argv.index("--unwindset") + 1])

    def test_upstream_cover_uses_supplied_exact_goals(self):
        data = [{"goals": [{"goal": "harness_one.coverage.1", "status": "satisfied"}]}]
        self.assertEqual(runner.evaluate("cover", data, 0, expected_goals={"harness_one.coverage.1"})[0], "passed")
        self.assertNotEqual(runner.evaluate("cover", data, 0, expected_goals={"harness_one.coverage.1", "harness_one.coverage.2"})[0], "passed")

    def test_matrix_keeps_small_domain_and_directed_boundaries(self):
        matrix = runner.matrix_configurations()
        self.assertEqual(len([c for c in matrix if c["case"] == "arbitrary"]), 12)
        self.assertTrue(any(c["case"] == "tlv255" and c["bound"] == 257 for c in matrix))
        self.assertTrue(any(c["case"] == "tvlv128-tv" and c["bound"] == 133 for c in matrix))


class UnresolvedTests(unittest.TestCase):
    def test_unknown_and_missing_results_are_unresolved(self):
        for data in ([], [{"result": []}], [{"result": [{"status": "UNKNOWN"}]}],
                     {"result": []}, [None], [{"result": None}]):
            self.assertEqual(runner.evaluate("verify", data, 0)[0], "unresolved")

    def test_constructor_loop_ids_are_exact(self):
        argv = runner.command("verify", 8, "cbmc", target="osmo-one")
        unwinds = argv[argv.index("--unwindset") + 1]
        self.assertIn("on_dso_load_tlv.0:257", unwinds)
        self.assertIn("on_dso_load_tlv.1:257", unwinds)

    def test_profile_and_case_specific_cover_goals(self):
        self.assertEqual(len(runner.cover_goal_names("osmo-one", "tlv8", 1, "arbitrary")), 10)
        self.assertEqual(len(runner.cover_goal_names("osmo-one", "ns-ipv4", 1, "arbitrary")), 17)
        self.assertEqual(len(runner.cover_goal_names("osmo-sequence", "tlv8", 2, "duplicate-smoke")), 5)


class CoverageLocationTests(unittest.TestCase):
    def test_named_goals_follow_source_labels_not_ordinals(self):
        lines = (runner.ROOT / "verification/upstream_harness.c").read_text().splitlines()
        line = lines.index("cover_one_suffix:") + 2
        data = [{"goals": [{"goal": "harness_one.coverage.987", "sourceLocation": {
            "function": "harness_one", "file": "/workspace/verification/upstream_harness.c", "line": str(line)}}]}]
        self.assertEqual(runner.observed_cover_names(data, "osmo-one"),
                         {"harness_one.coverage.987": "cover_one_suffix"})


class ConfigurationTests(unittest.TestCase):
    def test_directed_domains_must_include_their_complete_and_truncated_cases(self):
        for config in ({"target": "osmo-one", "profile": "tlv8", "case": "tlv255", "bound": 16, "capacity": 1},
                       {"target": "osmo-one", "profile": "tlv8", "case": "tvlv128", "bound": 131, "capacity": 1},
                       {"target": "osmo-one", "profile": "ns-ipv4", "case": "tvlv128-tv", "bound": 133, "capacity": 1},
                       {"target": "osmo-sequence", "profile": "ns-ipv4", "case": "duplicate-smoke", "bound": 8, "capacity": 1}):
            with self.subTest(config=config), self.assertRaises(ValueError):
                runner.validate_configuration(config)

    def test_all_matrix_configurations_are_valid(self):
        for config in runner.matrix_configurations():
            runner.validate_configuration(config)


class MeasurementTests(unittest.TestCase):
    def test_timeout_reaps_child_and_retains_partial_output(self):
        with tempfile.TemporaryDirectory() as directory:
            stdout = Path(directory) / "stdout"
            result = runner.measure([sys.executable, "-c", "import time; print('started', flush=True); time.sleep(10)"],
                                    stdout, Path(directory) / "stderr", 0.1)
            self.assertTrue(result["timeout"])
            self.assertEqual(result["exitcode"], -9)
            self.assertIn("started", stdout.read_text())
            self.assertLess(result["wall_seconds"], 5)


class AssumptionCompletenessTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((runner.ROOT / "tests/cases/cbmc/assumptions-one-tlv8.json").read_text())

    def test_historical_four_goal_result_is_complete(self):
        self.assertEqual(runner.evaluate("assumptions", self.data, 0)[0], "passed")

    def test_missing_complete_pair_cannot_pass_with_original_summary(self):
        self.data[0]["goals"] = self.data[0]["goals"][:2]
        self.assertNotEqual(runner.evaluate("assumptions", self.data, 0)[0], "passed")

    def test_missing_before_or_after_cannot_pass_even_with_adjusted_summary(self):
        for index in range(4):
            data = copy.deepcopy(self.data)
            data[0]["goals"].pop(index)
            data[0]["totalGoals"] = data[0]["goalsCovered"] = 3
            with self.subTest(index=index):
                self.assertNotEqual(runner.evaluate("assumptions", data, 0)[0], "passed")

    def test_duplicate_goal_id_wrong_counts_or_missing_summary_cannot_pass(self):
        for alteration in ("duplicate", "covered", "total", "missing"):
            data = copy.deepcopy(self.data)
            record = data[0]
            if alteration == "duplicate":
                record["goals"][3]["goal"] = record["goals"][2]["goal"]
            elif alteration == "covered":
                record["goalsCovered"] = 3
            elif alteration == "total":
                record["totalGoals"] = 6
            else:
                del record["totalGoals"]
            with self.subTest(alteration=alteration):
                self.assertNotEqual(runner.evaluate("assumptions", data, 0)[0], "passed")


if __name__ == "__main__":
    unittest.main()
