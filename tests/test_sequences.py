"""Sequence scheduling and conservative aggregation without expensive CBMC calls."""
import contextlib
import importlib.util
import io
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("sequences", ROOT / "scripts/run_sequences.py")
sequences = importlib.util.module_from_spec(spec)
if spec.loader and (ROOT / "scripts/run_sequences.py").exists():
    spec.loader.exec_module(sequences)


class SequenceTests(unittest.TestCase):
    def fake(self, mode, config, **kwargs):
        goals = sequences.runner.cover_goal_names("osmo-sequence", config["profile"], config["capacity"], "arbitrary")
        return {**config, "mode": mode, "verdict": "passed", "sha256": {"source": "same"},
                "source": "original", "model": {"arch": "arm64", "os": "linux"},
                "timeout": False, "exitcode": 0, "coverage_complete": True,
                "covered_names": sorted(goals)}

    def suite(self, execute=None, bound=4):
        with tempfile.TemporaryDirectory() as directory:
            with contextlib.redirect_stdout(io.StringIO()):
                return sequences.run_suite(Path(directory), max_bound=bound, executor=execute or self.fake)

    def test_api_exists(self):
        self.assertTrue(hasattr(sequences, "run_suite"))

    def test_zero_length_covers_each_slot_and_pointer_kind(self):
        leaves = sequences.partition_configs("tlv8", 2, 0, "slice")
        self.assertEqual({(c["query_slot"], c["null_kind"]) for c in leaves},
                         {(0, "null"), (0, "nonnull"), (1, "null"), (1, "nonnull")})

    def test_manifest_missing_and_duplicate_are_rejected(self):
        configs = sequences.partition_configs("tlv8", 1, 1, "slice")
        runs = [self.fake("verify", c) for c in configs]
        self.assertTrue(sequences.valid_runs(configs, runs, "verify"))
        self.assertFalse(sequences.valid_runs(configs, runs[:-1], "verify"))
        self.assertFalse(sequences.valid_runs(configs, runs + runs[:1], "verify"))
        runs[-1]["sha256"] = {"source": "different"}
        self.assertFalse(sequences.valid_runs(configs, runs, "verify"))
        runs[-1]["sha256"] = {"source": "same"}
        runs[-1]["strategy"] = "arrays"
        self.assertFalse(sequences.valid_runs(configs, runs, "verify"))

    def test_cover_union_accepts_unreachable_per_leaf(self):
        configs = sequences.partition_configs("tlv8", 1, 0, "slice")
        runs = [self.fake("cover", c) for c in configs]
        goals = sorted(sequences.expected_goals("tlv8", 1, 0))
        for index, run in enumerate(runs):
            run.update(verdict="failed", exitcode=10, covered_names=goals[index::2])
        result = sequences.coverage(configs, runs, "tlv8", 1, 0)
        self.assertEqual(result["verdict"], "passed")
        runs[0]["coverage_complete"] = False
        self.assertEqual(sequences.coverage(configs, runs, "tlv8", 1, 0)["verdict"], "unresolved")

    def test_omitted_manifest_and_evidence_never_establish_domain(self):
        complete = sequences.partition_configs("tlv8", 2, 4, "slice")
        omissions = ([c for c in complete if c["exact_length"] != 3],
                     [c for c in complete if not (c["exact_length"] == 0 and
                                                  c["query_slot"] == 1 and c["null_kind"] == "null")])
        for configs in omissions:
            covers = [self.fake("cover", c) for c in configs]
            self.assertEqual(sequences.coverage(configs, covers, "tlv8", 2, 4)["verdict"], "unresolved")
            for mode in ("verify", "cover", "assumptions"):
                runs = [self.fake(mode, c) for c in configs]
                self.assertFalse(sequences.valid_domain(configs, runs, mode, "tlv8", 2, 4, "slice", True))

    def test_memory_preflight_enforces_exact_budget_ceiling_and_no_swap(self):
        limit = 8 * 1024 ** 3
        self.assertIsNone(sequences.preflight("Linux", "aarch64", limit, limit, 0))
        self.assertIsNone(sequences.preflight("Linux", "arm64", limit // 2, limit // 2, 0))
        self.assertIsNone(sequences.preflight("Linux", "arm64", limit // 2, limit // 2 + 1, 0, page_size=4096))
        self.assertIsNotNone(sequences.preflight("Linux", "arm64", limit // 2, limit // 2 + 4096, 0, page_size=4096))
        for actual, requested, swap in ((2 * limit, limit, 0), (limit, 2 * limit, 0),
                                        (limit, 0, 0), (None, limit, 0),
                                        (limit // 2, limit, 0), (limit, limit, None),
                                        (limit, limit, 1)):
            self.assertIsNotNone(sequences.preflight("Linux", "aarch64", actual, requested, swap))
        self.assertIsNotNone(sequences.preflight("Darwin", "arm64", limit, limit, 0))

    @unittest.skipUnless(shutil.which("make"), "requires make")
    def test_make_passes_the_docker_budget_to_the_sequence_runner(self):
        for value in ("7g", "7168m", "7GiB", "7516192768", "7.0 GiB", "7e0g", "7.5g"):
            with self.subTest(value=value):
                outer = subprocess.check_output(
                    ["make", "-ns", "-o", "image", "evaluate-sequences", f"SEQUENCE_MEMORY={value}"],
                    cwd=ROOT, text=True)
                docker = shlex.split(outer.splitlines()[-1])
                budget = next(arg.split("=", 1)[1] for arg in docker if arg.startswith("--memory="))
                inner = subprocess.check_output(
                    ["make", "-ns", "-o", "upstream", "-o", "test-upstream",
                     *docker[docker.index("evaluate-sequences-container"):]], cwd=ROOT, text=True)
                argv = shlex.split(inner.splitlines()[-1])
                self.assertEqual(argv[argv.index("--memory-bytes") + 1], budget)
                self.assertEqual(sequences.memory_bytes(budget),
                                 int(7.5 * 1024 ** 3) if value == "7.5g" else 7 * 1024 ** 3)

    def test_failed_pilot_stops_without_fallback(self):
        calls = []
        def execute(mode, config, **kwargs):
            calls.append((mode, config))
            return {**self.fake(mode, config), "verdict": "failed"}
        summary = self.suite(execute)
        self.assertEqual(len(calls), 1)
        self.assertEqual(summary["verdict"], "failed")
        self.assertIsNone(summary["selected_strategy"])

    def test_unresolved_leaf_stops_frontier_and_still_checks_prefix(self):
        calls = []
        def execute(mode, config, **kwargs):
            calls.append((mode, config))
            result = self.fake(mode, config)
            if mode == "verify" and ("exact_length" not in config or config["exact_length"] == 2):
                result["verdict"] = "unresolved"
            return result
        summary = self.suite(execute)
        self.assertEqual(summary["verdict"], "unresolved")
        self.assertTrue(all(d["proven_bound"] == 1 for d in summary["domains"]))
        self.assertFalse(any(c.get("exact_length", 0) > 2 for _, c in calls))
        self.assertTrue(any(mode == "assumptions" for mode, _ in calls))
        self.assertTrue(any(e["status"] == "not_attempted" for e in summary["manifest"]))

    def test_failed_result_is_not_hidden_by_provenance_mismatch(self):
        count = 0
        def execute(mode, config, **kwargs):
            nonlocal count
            count += 1
            result = self.fake(mode, config)
            if count == 2:
                result.update(verdict="failed", sha256={"source": "changed"})
            return result
        self.assertEqual(self.suite(execute)["verdict"], "failed")
        self.assertEqual(count, 2)

    def test_successful_pilots_are_reused_and_no_later_strategy_runs(self):
        calls = []
        def execute(mode, config, **kwargs):
            calls.append((mode, config))
            return self.fake(mode, config)
        summary = self.suite(execute, 16)
        self.assertEqual(summary["selected_strategy"], "default")
        self.assertEqual(len([c for mode, c in calls if mode == "verify" and
                              c["profile"] == "tlv8" and c["capacity"] == 2 and c["bound"] == 8]), 1)
        self.assertTrue(all(c["strategy"] == "default" for _, c in calls))

    def test_failed_assumption_halts_and_preserves_diagnostic(self):
        calls = []
        def execute(mode, config, **kwargs):
            calls.append((mode, config))
            result = self.fake(mode, config)
            if mode == "assumptions":
                result.update(verdict="failed", status_counts={"failed": 1}, log="assumption-failure.json")
            return result
        summary = self.suite(execute, 16)
        self.assertEqual(summary["verdict"], "failed")
        self.assertEqual(summary["failure"]["mode"], "assumptions")
        self.assertEqual(summary["failure"]["log"], "assumption-failure.json")
        self.assertEqual(len(summary["domains"]), 1)
        self.assertEqual(summary["domains"][0]["verdict"], "failed")
        self.assertEqual(summary["domains"][0]["checks"][0]["assumptions"], "failed")
        self.assertEqual(calls[-1][0], "assumptions")
        self.assertEqual(sum(mode == "assumptions" for mode, _ in calls), 1)

    def test_incomplete_lower_bound_check_cannot_be_hidden_by_larger_bound(self):
        def execute(mode, config, **kwargs):
            result = self.fake(mode, config)
            if mode == "assumptions" and config["bound"] == 8:
                result["verdict"] = "unresolved"
            return result
        self.assertEqual(self.suite(execute, 16)["verdict"], "unresolved")

    def test_success_and_missing_assumptions_affect_overall(self):
        self.assertEqual(self.suite(bound=16)["verdict"], "passed")
        def execute(mode, config, **kwargs):
            result = self.fake(mode, config)
            if mode == "assumptions":
                result["verdict"] = "unresolved"
            return result
        self.assertEqual(self.suite(execute, 16)["verdict"], "unresolved")


if __name__ == "__main__":
    unittest.main()
