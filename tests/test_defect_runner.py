"""A native run must report the expected cases and fixture counts."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_defect_experiments as runner


class DefectRunnerTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc"), "requires a C compiler")
    def test_reference_only_build_cannot_supply_native_fixture_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "test-reference.exe"
            subprocess.run(["cc", "-std=c11", "-DREFERENCE_ONLY", "-Iinclude",
                            "tests/test_upstream.c", "verification/reference.c", "-o", str(binary)],
                           cwd=runner.ROOT, check=True)
            report = subprocess.check_output([str(binary)], text=True)
        self.assertIn("reference-only fixtures", report)
        self.assertFalse(runner.validate_output("upstream_native", report))

    def test_recovering_sanitizer_overrides_pass_marker(self):
        marker = "PASS: 871 upstream/reference fixtures and sequence prefixes\n"
        diagnostic = "test.c:4: runtime error: signed integer overflow\n"
        for stdout, stderr, passed in (
            (marker, diagnostic, False), (diagnostic + marker, "", False),
            (marker, "==42==AddressSanitizer: libc interceptors initialized\n", True),
        ):
            run = {"returncode": 0, "stdout": stdout, "stderr": stderr}
            with self.subTest(stdout=stdout, stderr=stderr), patch.object(
                runner, "run_command", side_effect=[{"returncode": 0}, run]
            ) as command, patch.dict("os.environ", {"UBSAN_OPTIONS": "halt_on_error=0:log_path=report"}), \
                    redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                result = runner.run_suite(Path("test"), ["cc"], {"upstream_native": []}, 10)
                self.assertEqual(command.call_args.kwargs["env"]["UBSAN_OPTIONS"],
                                 "halt_on_error=0:log_path=report:log_path=stderr")
                self.assertEqual(result["runs"]["upstream_native"]["ok"], passed)
                self.assertEqual(result["ok"], passed)

    def test_control_report_requires_each_case_and_summary(self):
        cases = [f"CASE {name} CONTROL PASS" for name in runner.CONTROL_CASES]
        summary = "SUMMARY control=7 negative=0 failures=0"
        self.assertTrue(runner.validate_output("control", "\n".join([*cases, summary])))
        for lines in ([*cases[:-1], cases[0], summary], cases, [*cases, summary, summary]):
            with self.subTest(lines=lines):
                self.assertFalse(runner.validate_output("control", "\n".join(lines)))

    def test_single_negative_case_cannot_stand_in_for_all_fifteen(self):
        case = ("CASE consumption_one_plus1 NEGATIVE DETECTED "
                "harness_one.assertion.1 expected=harness_one.assertion.1")
        report = "\n".join([case] * 15 + ["SUMMARY control=0 negative=15 failures=0"])
        self.assertFalse(runner.validate_output("negative", report))

    def test_native_results_require_the_expected_number_of_checks(self):
        reports = [
            ("upstream_native", "PASS: {} upstream/reference fixtures and sequence prefixes",
             (871, 872), (0, 870)),
            ("tvlv_equivalence_native", "PASS: {} single-record pairs and 2688 pairs with a TV suffix",
             (2688,), (0, 2687)),
            ("tvlv_equivalence_native", "PASS: 2688 single-record pairs and {} pairs with a TV suffix",
             (2688,), (0, 2687)),
        ]
        for suite, template, passing, failing in reports:
            for count in (*passing, *failing):
                with self.subTest(suite=suite, report=template.format(count)):
                    self.assertEqual(runner.validate_output(suite, template.format(count)), count in passing)

    def test_guard_requires_each_encoding_and_api_at_the_page_boundary(self):
        prefixes = [f"CASE guard profile={profile} size={size} PASS"
                    for profile in (0, 1) for size in range(17)]
        records = [f"CASE guard {encoding} {api} PASS"
                   for encoding in ("tlv8", "tvlv-short", "tvlv-long")
                   for api in ("one", "k1", "k2")]
        summary = "PASS guard-page parser reads: 111 calls"
        lines = [*prefixes, *records, summary]
        self.assertTrue(runner.validate_output("guard_page", "\n".join(lines)))
        for report in ([summary], [*prefixes, summary],
                       [*prefixes[1:], *records, summary],
                       [*prefixes, *records[:-1], records[0], summary],
                       [*prefixes, *records, "PASS guard-page parser reads: 102 calls"]):
            with self.subTest(report=report):
                self.assertFalse(runner.validate_output("guard_page", "\n".join(report)))


if __name__ == "__main__":
    unittest.main()
