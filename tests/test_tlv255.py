"""TLV255 scheduling and aggregation tests using recorded-result stand-ins."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/run_tlv255.py"
spec = importlib.util.spec_from_file_location("tlv255", SCRIPT)
tlv255 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tlv255)

MODES = ("verify", "cover", "assumptions")
CONFIG = {"target": "osmo-one", "profile": "tlv8", "capacity": 1, "case": "tlv255",
          "bound": 257, "strategy": "default"}
SOURCE = Path("/workspace/upstream/source")
PROVENANCE = {"source": str(SOURCE.resolve()), "model": {"arch": "arm64", "os": "linux"},
              "sha256": {"tlv_parser.c": "a" * 64}}
GOALS = {"cover_one_call", "cover_one_return", "cover_one_success", "cover_one_value"}


def result(mode, config):
    length = config.get("exact_length")
    run = {**PROVENANCE, **config, "mode": mode, "verdict": "passed", "timeout": False,
           "exitcode": 0, "log": f"{mode}/{length}.json"}
    if mode == "verify":
        run["property_manifest"] = {"timeout": False, "exitcode": 0, "property_count": 12}
    elif mode == "cover":
        covered = GOALS.copy()
        if length == 256:
            covered.remove("cover_one_success")
        elif length == 257:
            covered.remove("cover_one_value")
        run.update(coverage_complete=True, covered_names=sorted(covered),
                   named_goals={f"harness_one.coverage.{i}": name
                                for i, name in enumerate(sorted(GOALS), 1)},
                   verdict="passed" if covered == GOALS else "failed")
    return run


class Tlv255Tests(unittest.TestCase):
    def test_preflight_requires_linux_arm64_and_recorded_resource_limits(self):
        limit = 8 * 1024 ** 3
        self.assertIsNone(tlv255.preflight("Linux", "aarch64", limit, 0))
        self.assertIsNone(tlv255.preflight("Linux", "arm64", limit, 0))
        for system, arch, mem, swap in (
                ("Darwin", "arm64", limit, 0), ("Linux", "x86_64", limit, 0),
                ("Linux", "arm64", limit // 2, 0), ("Linux", "arm64", limit * 2, 0),
                ("Linux", "arm64", None, 0), ("Linux", "arm64", limit, None),
                ("Linux", "arm64", limit, 1)):
            with self.subTest(system=system, arch=arch, mem=mem, swap=swap):
                self.assertIsNotNone(tlv255.preflight(system, arch, mem, swap))

    def suite(self, change=None):
        calls = []

        def execute(mode, config, **kwargs):
            self.assertEqual(kwargs["timeout"], 600)
            self.assertEqual({key: config.get(key) for key in CONFIG}, CONFIG)
            calls.append((mode, config.get("exact_length")))
            run = result(mode, config)
            if change:
                change(run)
            return run

        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            path = Path(directory)
            summary = tlv255.run_suite(path, source=SOURCE, provenance=PROVENANCE, executor=execute)
            self.assertEqual(json.loads((path / "summary.json").read_text()), summary)
        return summary, calls

    def test_passing_combined_runs_finish_without_partitioning(self):
        summary, calls = self.suite()
        self.assertEqual(summary["verdict"], "passed")
        self.assertCountEqual(calls, [(mode, None) for mode in MODES])
        for mode in MODES:
            self.assertEqual(summary["modes"][mode]["method"], "combined")

    def test_only_resource_limited_modes_retry_both_lengths(self):
        for retry in MODES:
            with self.subTest(retry=retry):
                def timeout_combined(run):
                    if run["mode"] == retry and run.get("exact_length") is None:
                        run.update(timeout=True, exitcode=-9, verdict="unresolved")

                summary, calls = self.suite(timeout_combined)
                self.assertEqual(summary["verdict"], "passed")
                self.assertCountEqual(calls, [(mode, None) for mode in MODES] +
                                      [(retry, 256), (retry, 257)])
                self.assertEqual(summary["modes"][retry]["method"], "partitioned")
                if retry == "cover":
                    self.assertEqual(set(summary["modes"]["cover"]["covered_names"]), GOALS)

    def test_killed_proof_or_property_listing_triggers_partitioning(self):
        for update in ({"exitcode": -9},
                       {"property_manifest": {"timeout": False, "exitcode": -9}}):
            with self.subTest(update=update):
                def kill_job(run):
                    if run["mode"] == "verify" and run.get("exact_length") is None:
                        run.update(verdict="unresolved", **update)

                summary, calls = self.suite(kill_job)
                self.assertEqual(summary["verdict"], "passed")
                self.assertCountEqual(calls, [(mode, None) for mode in MODES] +
                                      [("verify", 256), ("verify", 257)])

    def test_missing_static_property_manifest_cannot_trigger_retry(self):
        def miss_manifest(run):
            if run["mode"] == "verify" and run.get("exact_length") is None:
                del run["property_manifest"]
                run.update(verdict="unresolved", exitcode=0, timeout=False)

        summary, calls = self.suite(miss_manifest)
        self.assertEqual(summary["verdict"], "unresolved")
        self.assertEqual(summary["modes"]["verify"]["verdict"], "unresolved")
        self.assertCountEqual(calls, [(mode, None) for mode in MODES])

    def test_both_exact_lengths_are_required_in_the_same_domain(self):
        for mode in MODES:
            leaves = [result(mode, {**CONFIG, "exact_length": length}) for length in (256, 257)]
            for label, records in {
                    "missing": leaves[:1],
                    "repeated": leaves + leaves[:1],
                    "duplicate instead of second": [leaves[0], leaves[0]],
                    "wrong length": [leaves[0], {**leaves[1], "exact_length": 258}],
                    "wrong bound": [leaves[0], {**leaves[1], "bound": 256}],
                    "wrong source": [leaves[0], {**leaves[1], "sha256": {"tlv_parser.c": "b" * 64}}],
                    "both from wrong source": [{**r, "source": "/unrelated/source"} for r in leaves],
                    "wrong model": [leaves[0], {**leaves[1], "model": {"arch": "x86_64", "os": "linux"}}],
                    "wrong mode": [leaves[0], {**leaves[1], "mode": "other"}],
            }.items():
                with self.subTest(mode=mode, label=label):
                    check = tlv255.aggregate(mode, records, partitioned=True, provenance=PROVENANCE)
                    self.assertEqual(check["verdict"], "unresolved")

    def test_complete_cover_union_requires_a_valid_census_from_each_length(self):
        a, b = [result("cover", {**CONFIG, "exact_length": length}) for length in (256, 257)]
        self.assertEqual(set(a["covered_names"]) | set(b["covered_names"]), GOALS)
        for change in ({"coverage_complete": False}, {"named_goals": {}}, {"exitcode": 10},
                       {"named_goals": {key: "cover_one_call" for key in b["named_goals"]}}):
            with self.subTest(change=change):
                check = tlv255.aggregate("cover", [a, {**b, **change}], partitioned=True,
                                        provenance=PROVENANCE)
                self.assertEqual(check["verdict"], "unresolved")

    def test_complete_census_that_misses_an_obligation_fails_without_more_retries(self):
        for partitioned in (False, True):
            with self.subTest(partitioned=partitioned):
                def miss_success(run):
                    if run["mode"] == "cover":
                        if partitioned and run.get("exact_length") is None:
                            run.update(verdict="unresolved", exitcode=-9, timeout=True)
                        else:
                            run.update(verdict="failed", covered_names=[
                                name for name in run["covered_names"] if name != "cover_one_success"])

                summary, calls = self.suite(miss_success)
                self.assertEqual(summary["verdict"], "failed")
                check = summary["modes"]["cover"]
                self.assertEqual(check["verdict"], "failed")
                self.assertEqual(check["missing"], ["cover_one_success"])
                self.assertEqual(calls[-1], ("cover", 257 if partitioned else None))

    def test_unresolved_length_cannot_be_hidden_by_a_passing_sibling(self):
        for retry in ("verify", "assumptions"):
            with self.subTest(retry=retry):
                def mark_incomplete(run):
                    if run["mode"] == retry and run.get("exact_length") in (None, 257):
                        run.update(verdict="unresolved")
                        if run.get("exact_length") is None:
                            run.update(exitcode=-9, timeout=True)

                summary, calls = self.suite(mark_incomplete)
                self.assertEqual(summary["verdict"], "unresolved")
                self.assertEqual(summary["modes"][retry]["verdict"], "unresolved")
                self.assertIn((retry, 256), calls)
                self.assertIn((retry, 257), calls)

    def test_failed_proof_or_assumption_halts_and_retains_evidence(self):
        for mode in ("verify", "assumptions"):
            for failed_length in (None, 256):
                with self.subTest(mode=mode, failed_length=failed_length):
                    def inject_failure(run):
                        if run["mode"] == mode:
                            length = run.get("exact_length")
                            if length == failed_length:
                                run.update(verdict="failed", source="/unexpected/source",
                                           log="failure.json")
                            elif length is None:
                                run.update(verdict="unresolved", exitcode=-9, timeout=True)

                    summary, calls = self.suite(inject_failure)
                    self.assertEqual(summary["verdict"], "failed")
                    self.assertEqual(summary["failure"]["log"], "failure.json")
                    self.assertEqual(calls[-1], (mode, failed_length))


if __name__ == "__main__":
    unittest.main()
