"""Regression checks for the two NS TvLV128 + TV wire lengths."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_cbmc as runner
import tvlv128_boundary as boundary


class TvLVBoundaryTests(unittest.TestCase):
    def test_exact_length_partitions_preserve_the_record_checks(self):
        for config in boundary.CONFIGS:
            runner.validate_configuration(config)
            argv = runner.command("verify", cbmc="cbmc", **config)
            self.assertIn("--unwinding-assertions", argv)
            loops = argv[argv.index("--unwindset") + 1].split(",")
            self.assertIn("tlv_parse2.4:3", loops)
            self.assertIn("reference_sequence.0:3", loops)
            self.assertEqual(runner.recorded_unwind_properties(config),
                             {"tlv_parse2.unwind.4", "reference_sequence.unwind.0"})
            for change in ({"exact_length": 131}, {"bound": 134}, {"capacity": 2},
                           {"query_slot": 0}, {"null_kind": "nonnull"}, {"profile": "tlv8"},
                           {"target": "osmo-one"}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    runner.validate_configuration(config | change)

    def test_length_specific_contracts(self):
        common = {"harness_sequence.assertion.1": "sequence: exact status and count including dropped records",
                  "check_input.assertion.1": "input bytes are preserved"}
        fields = {"harness_sequence.assertion.2": "sequence: first K occurrence offsets and absent slots",
                  "harness_sequence.assertion.3": "sequence: first K occurrence lengths and absent slots"}
        for config in boundary.CONFIGS:
            required = common if config["exact_length"] == 132 else common | fields
            def evidence(contracts):
                return [{"result": [{"property": key, "description": label} for key, label in contracts.items()]}]
            self.assertTrue(runner.complete_upstream_properties(evidence(required), config))
            for missing in required:
                partial = {key: label for key, label in required.items() if key != missing}
                self.assertFalse(runner.complete_upstream_properties(evidence(partial), config))

    def test_coverage_requires_both_full_inventories_and_the_correct_outcomes(self):
        runs = [config | dict(mode="cover", timeout=False, exitcode=0, coverage_complete=True,
                              source="parser", sha256={"parser": "abc"}, model={"arch": "arm64", "os": "linux"},
                              covered_names=sorted(boundary.GOALS - {f"cover_sequence_{unreachable}"}))
                for config, unreachable in zip(boundary.CONFIGS, ("success", "truncated"))]
        self.assertTrue(boundary.coverage_complete(runs))
        self.assertFalse(boundary.coverage_complete(runs[:1]))
        self.assertFalse(boundary.coverage_complete([runs[0], runs[0]]))
        for field, value in (("coverage_complete", False), ("covered_names", runs[1]["covered_names"]),
                             ("exitcode", 10), ("timeout", True), ("sha256", {"parser": "different"})):
            changed = copy.deepcopy(runs)
            changed[0][field] = value
            self.assertFalse(boundary.coverage_complete(changed))


if __name__ == "__main__":
    unittest.main()
