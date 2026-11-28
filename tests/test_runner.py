"""Fail-closed verdict tests using representative CBMC JSON records."""
import copy
import importlib.util
import json
import re
from pathlib import Path
import unittest
import sys
import tempfile
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/run_cbmc.py"
spec = importlib.util.spec_from_file_location("run_cbmc", SCRIPT)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


# Stable sites in the checked-in CBMC report from upstream_harness.c at f58c5f1.
FIXTURE_SITES = {("verification/upstream_harness.c", "make_input", line) for line in ("36", "51")}


class VerdictTests(unittest.TestCase):
    def setUp(self):
        self.safety = [{"result": [
            {"property": "harness.assertion.1", "status": "SUCCESS"},
            {"property": "harness.unwind.0", "status": "SUCCESS"}]},
            {"cProverStatus": "success"}]
        lines = (runner.ROOT / "verification/harness.c").read_text().splitlines()
        goals = [{"goal": f"harness.coverage.{i}", "status": "satisfied",
                  "sourceLocation": {"function": "harness", "file": "verification/harness.c",
                                     "line": str(lines.index(name + ":") + 2)}}
                 for i, name in enumerate(reversed(runner.GOALS), 1)]
        self.cover = [{"goals": goals, "goalsCovered": len(goals), "totalGoals": len(goals)}]

    def verdict(self, mode, data, exitcode=0):
        return runner.evaluate(mode, data, exitcode, expected_properties={"harness.assertion.1"},
                               expected_unwinds={"harness.unwind.0"}, expected_assumption_sites=FIXTURE_SITES)[0]

    def test_only_assumptions_disables_unrelated_builtin_assertions(self):
        for mode in ("verify", "cover", "assumptions"):
            with self.subTest(mode=mode):
                self.assertEqual(
                    "--no-built-in-assertions" in runner.command(mode, 8, "cbmc"),
                    mode == "assumptions")

    def test_baseline_unwind_keeps_recorded_bounds_and_covers_larger_inputs(self):
        for bound, expected in ((8, 17), (16, 17), (17, 18), (32, 33)):
            with self.subTest(bound=bound):
                argv = runner.command("verify", bound, "cbmc")
                self.assertEqual(int(argv[argv.index("--unwind") + 1]), expected)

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
        self.assertEqual(runner.observed_cover_names(self.cover, "baseline")["harness.coverage.1"],
                         "cover_success_trailing_data")

    def test_baseline_cover_rejects_inconsistent_counts_and_unknown_locations(self):
        config = dict(target="baseline", profile="tlv8", capacity=1, case="arbitrary", bound=8)
        for counts in ({"totalGoals": 100, "goalsCovered": 0}, {"goalsCovered": None}):
            data = [self.cover[0] | counts]
            self.assertEqual(self.verdict("cover", data), "unresolved")

            def measure(argv, stdout, stderr, timeout):
                stdout.write_text(json.dumps(data))
                return {"timeout": False, "exitcode": 0}

            with tempfile.TemporaryDirectory() as directory, patch.object(runner, "ROOT", Path(directory)), \
                    patch.object(runner, "measure", measure), patch.object(runner, "source_inputs", return_value=[]):
                (Path(directory) / "verification").symlink_to(SCRIPT.parents[1] / "verification")
                run = runner.run_configuration("cover", config, cbmc="cbmc", timeout=1, destination=Path(directory))
            self.assertEqual(run["verdict"], "unresolved")
            self.assertFalse(run["coverage_complete"])
        self.cover[0]["goals"][0].pop("sourceLocation")
        self.assertEqual(self.verdict("cover", self.cover), "unresolved")

    def test_unreachable_cover_even_with_exit_zero(self):
        self.cover[0]["goals"][0]["status"] = "failed"
        self.cover[0]["goalsCovered"] -= 1
        self.assertEqual(self.verdict("cover", self.cover), "failed")

    def test_empty_and_missing_named_goals(self):
        for goals in ([], self.cover[0]["goals"][:-1]):
            self.assertEqual(self.verdict("cover", [{"goals": goals}]), "unresolved")

    def test_nonzero_exit_overrides_success(self):
        self.assertEqual(self.verdict("verify", self.safety, 10), "failed")
        self.assertEqual(self.verdict("cover", self.cover, 10), "unresolved")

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

    def test_relative_upstream_checkout_has_the_same_command_and_input_inventory(self):
        relative = Path("build/upstream/source")
        absolute = relative.resolve()
        for target in ("osmo-one", "osmo-sequence"):
            with self.subTest(target=target):
                argv = runner.command("verify", 8, "cbmc", target=target, source=relative)
                self.assertEqual(argv, runner.command("verify", 8, "cbmc", target=target, source=absolute))
                self.assertIn(f'-DSTUDY_NS_SOURCE="{absolute / "src/gb/gprs_ns2.c"}"', argv)
                self.assertEqual(runner.source_inputs(target, relative), runner.source_inputs(target, absolute))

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

    def verdict(self, data):
        return runner.evaluate("assumptions", data, 0, expected_assumption_sites=FIXTURE_SITES)[0]

    def test_historical_four_goal_result_is_complete(self):
        self.assertEqual(self.verdict(self.data), "passed")

    def test_missing_whole_site_or_substituted_site_cannot_pass(self):
        record = self.data[0]
        for start in (0, 2):
            subset = record["goals"][start:start + 2]
            self.assertEqual(self.verdict([dict(record, goals=subset, totalGoals=2, goalsCovered=2)]),
                             "unresolved")
        for goal in record["goals"][2:]:
            goal["sourceLocation"]["line"] = "37"
        self.assertEqual(self.verdict(self.data), "unresolved")

    def test_preprocessed_domains_have_independent_assumption_inventories(self):
        full = dict(target="osmo-sequence", case="arbitrary", bound=8, capacity=2)
        checks = [
            (dict(target="baseline", case="arbitrary"), 2),
            (full, 3), (full | {"case": "duplicate-smoke"}, 10),
            (full | {"target": "osmo-one", "case": "tlv255", "exact_length": 256}, 3),
            (full | {"case": "tvlv128-tv", "exact_length": 132}, 5),
            (full | {"exact_length": 0, "query_slot": 0, "null_kind": "null"}, 0),
            (full | {"exact_length": 0, "query_slot": 0, "null_kind": "nonnull"}, 1),
            (full | {"exact_length": 14, "query_slot": 0}, 1),
        ]
        for config, count in checks:
            with self.subTest(config=config):
                self.assertEqual(len(runner.expected_assumption_sites(config)), count)

    def test_missing_complete_pair_cannot_pass_with_original_summary(self):
        self.data[0]["goals"] = self.data[0]["goals"][:2]
        self.assertNotEqual(self.verdict(self.data), "passed")

    def test_missing_before_or_after_cannot_pass_even_with_adjusted_summary(self):
        for index in range(4):
            data = copy.deepcopy(self.data)
            data[0]["goals"].pop(index)
            data[0]["totalGoals"] = data[0]["goalsCovered"] = 3
            with self.subTest(index=index):
                self.assertNotEqual(self.verdict(data), "passed")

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
                self.assertNotEqual(self.verdict(data), "passed")



class PartitionTests(unittest.TestCase):
    one_status = {"harness_one.assertion.1": "one: exact status and consumption"}
    one_fields = {"harness_one.assertion.2": "one: encoded tag",
                  "harness_one.assertion.3": "one: payload length",
                  "harness_one.assertion.4": "one: payload starts at exact wire offset"}
    sequence_status = {"harness_sequence.assertion.1": "sequence: exact status and count including dropped records"}
    sequence_fields = {"harness_sequence.assertion.2": "sequence: first K occurrence offsets and absent slots",
                       "harness_sequence.assertion.3": "sequence: first K occurrence lengths and absent slots"}
    preserved = {"check_input.assertion.1": "input bytes are preserved"}

    @staticmethod
    def proof(contracts):
        return [{"result": [{"property": ident, "status": "SUCCESS", "description": text}
                            for ident, text in contracts.items()]}, {"cProverStatus": "success"}]

    config = dict(target="osmo-sequence", profile="tlv8", bound=8, capacity=2, case="arbitrary")
    tlv255 = dict(target="osmo-one", profile="tlv8", bound=257, capacity=1, case="tlv255")

    def test_single_tlv255_partition_keeps_the_complete_bound_and_checks(self):
        for mode in ("verify", "cover", "assumptions"):
            combined = runner.command(mode, cbmc="cbmc", **self.tlv255)
            for length in (256, 257):
                with self.subTest(mode=mode, length=length):
                    argv = runner.command(mode, cbmc="cbmc", exact_length=length, **self.tlv255)
                    argv.remove(f"-DEXACT_LENGTH={length}")
                    self.assertEqual(argv, combined)

    def test_single_tlv255_rejects_other_partitions(self):
        config = self.tlv255 | {"exact_length": 256}
        for change in ({"exact_length": 255}, {"exact_length": 258}, {"exact_length": 256.0},
                       {"bound": 256}, {"bound": 258}, {"query_slot": 0}, {"null_kind": "nonnull"},
                       {"capacity": 2}, {"profile": "ns-ipv4"}, {"case": "arbitrary"},
                       {"case": "tvlv127", "profile": "ns-ipv4"}, {"target": "osmo-sequence"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                runner.validate_configuration(config | change)

    def test_one_requires_reachable_fields_with_the_correct_ids(self):
        cases = [(self.tlv255, True), (self.tlv255 | {"exact_length": 256}, False),
                 (self.tlv255 | {"exact_length": 257}, True)]
        cases.extend((self.tlv255 | {"case": "arbitrary", "profile": profile, "bound": bound}, bound >= 2)
                     for profile in ("tlv8", "ns-ipv4") for bound in (1, 2))
        for config, reaches_success in cases:
            contracts = self.one_status | self.preserved | self.one_fields
            self.assertTrue(runner.complete_upstream_properties(self.proof(contracts), config))
            for field in self.one_fields:
                wrong_id = contracts.copy()
                wrong_id["other.assertion.1"] = wrong_id.pop(field)
                with self.subTest(config=config, field=field):
                    self.assertEqual(runner.complete_upstream_properties(self.proof(wrong_id), config),
                                     not reaches_success)

    def test_strategy_and_partition_arguments(self):
        for strategy, flags in {"default": [], "slice": ["--slice-formula"],
                                "fields256": ["--slice-formula", "--max-field-sensitivity-array-size", "256"],
                                "arrays": ["--slice-formula", "--no-array-field-sensitivity"]}.items():
            argv = runner.command("verify", 8, "cbmc", target="osmo-sequence", capacity=2,
                                  strategy=strategy, exact_length=0, query_slot=1, null_kind="nonnull")
            for flag in flags + ["-DEXACT_LENGTH=0", "-DQUERY_SLOT=1", "-DEMPTY_NULL=0"]:
                self.assertIn(flag, argv)
            self.assertIn("--unwinding-assertions", argv)

    def test_invalid_domains(self):
        for change in ({"strategy": "unknown"}, {"exact_length": -1}, {"exact_length": 9},
                       {"exact_length": True}, {"query_slot": 0},
                       {"exact_length": 1, "query_slot": 2}, {"exact_length": 0, "query_slot": -1},
                       {"null_kind": "null"}, {"exact_length": 1, "null_kind": "null"},
                       {"exact_length": 0, "null_kind": "other"},
                       {"target": "osmo-one", "exact_length": 0},
                       {"target": "baseline", "capacity": 1, "strategy": "slice"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                runner.validate_configuration(self.config | change)

    def test_valid_domains(self):
        for length in range(9):
            for slot in range(2):
                runner.validate_configuration(self.config | dict(exact_length=length, query_slot=slot))

    def test_cli_rejects_partitions_with_matrix_before_launch(self):
        with patch.object(sys, "argv", [str(SCRIPT), "verify", "--matrix", "--exact-length", "0"]):
            with self.assertRaises(SystemExit) as error:
                runner.main()
            self.assertEqual(error.exception.code, 2)

    def test_complete_partition_coverage_can_contain_unreachable_goals(self):
        names = runner.cover_goal_names("osmo-sequence", "tlv8", 2, "arbitrary")
        lines = (runner.ROOT / "verification/upstream_harness.c").read_text().splitlines()
        goals = [{"goal": f"harness_sequence.coverage.{i}",
                  "status": "satisfied" if i == 0 else "failed",
                  "sourceLocation": {"function": "harness_sequence", "file": "upstream_harness.c",
                                     "line": str(lines.index(name + ":") + 2)}}
                 for i, name in enumerate(sorted(names))]
        data = [{"goals": goals, "totalGoals": len(goals), "goalsCovered": 1}]
        observed = runner.observed_cover_names(data, "osmo-sequence")
        self.assertTrue(runner.complete_cover_goals(data, observed, names, 0))
        for alteration in ("duplicate", "total", "status", "missing", "error"):
            broken = copy.deepcopy(data)
            if alteration == "duplicate":
                broken[0]["goals"][1]["goal"] = broken[0]["goals"][0]["goal"]
            elif alteration == "total":
                broken[0]["totalGoals"] += 1
            elif alteration == "status":
                broken[0]["goals"][1]["status"] = "unknown"
            elif alteration == "missing":
                broken[0]["goals"].pop()
            else:
                broken.append({"messageType": "ERROR", "messageText": "tool error"})
            with self.subTest(alteration=alteration):
                self.assertFalse(runner.complete_cover_goals(broken, observed, names, 0))
        self.assertFalse(runner.complete_cover_goals(data, observed, names, 10))

    def test_run_metadata_forwarding_unique_outputs_and_unreachable_census(self):
        lines = (runner.ROOT / "verification/upstream_harness.c").read_text().splitlines()
        names = sorted(runner.cover_goal_names("osmo-sequence", "tlv8", 2, "arbitrary"))
        data = [{"goals": [{"goal": f"harness_sequence.coverage.{i}",
                           "status": "satisfied" if i == 0 else "failed",
                           "sourceLocation": {"function": "harness_sequence", "file": "upstream_harness.c",
                                              "line": str(lines.index(name + ":") + 2)}}
                          for i, name in enumerate(names)], "totalGoals": len(names), "goalsCovered": 1}]
        def measure(argv, stdout, stderr, timeout):
            stdout.write_text(json.dumps(data))
            return {"timeout": False, "exitcode": 0}
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(runner, "ROOT", Path(directory)), \
                patch.object(runner, "measure", side_effect=measure), \
                patch.object(runner, "source_inputs", return_value=[]):
            (runner.ROOT / "verification").mkdir()
            (runner.ROOT / "verification/upstream_harness.c").write_text("\n".join(lines) + "\n")
            kwargs = dict(cbmc="cbmc", timeout=1, destination=Path(directory))
            config = self.config | dict(strategy="arrays", exact_length=0, query_slot=1, null_kind="null")
            run = runner.run_configuration("cover", config, **kwargs)
            self.assertTrue(run["coverage_complete"])
            self.assertEqual(run["covered_names"], names[:1])
            self.assertEqual(run["verdict"], "failed")
            self.assertIn("-DEMPTY_NULL=1", run["argv"])
            self.assertEqual(run["domain"]["query_slot"], 1)
            other = runner.run_configuration("cover", config | {"null_kind": "nonnull"}, **kwargs)
            self.assertNotEqual(run["log"], other["log"])
            with self.assertRaises(FileExistsError):
                runner.run_configuration("cover", config, **kwargs)

    def test_malformed_assumption_locations_fail_closed(self):
        for location in (None, [], {"file": [], "function": "h", "line": "1"}):
            data = [{"goals": [{"goal": "h.1", "status": "satisfied",
                              "description": "assert(false) before assume(x)", "sourceLocation": location}],
                     "totalGoals": 1, "goalsCovered": 1}]
            with self.subTest(location=location):
                self.assertNotEqual(runner.evaluate("assumptions", data, 0, expected_assumption_sites=FIXTURE_SITES)[0], "passed")

    def test_sequence_requires_fields_for_empty_and_complete_records(self):
        for profile in ("tlv8", "ns-ipv4"):
            for length in (None, 0, 1, 2):
                config = self.config | {"profile": profile, "exact_length": length}
                contracts = self.sequence_status | self.sequence_fields
                if length != 0:
                    contracts.update(self.preserved)
                self.assertTrue(runner.complete_upstream_properties(self.proof(contracts), config))
                for field in contracts:
                    partial = {key: value for key, value in contracts.items() if key != field}
                    with self.subTest(config=config, field=field):
                        self.assertEqual(runner.complete_upstream_properties(self.proof(partial), config),
                                         length == 1 and field in self.sequence_fields)

    def test_manifest_enumeration_shares_budget_and_records_measurements(self):
        contracts = self.sequence_status | self.sequence_fields
        data = self.proof(contracts)
        calls = []
        def measure(argv, stdout, stderr, timeout):
            calls.append((argv, timeout))
            stdout.write_text(json.dumps([{"properties": [{"name": key} for key in contracts]}]
                                         if "--show-properties" in argv else data))
            return dict(timeout=False, exitcode=0, wall_seconds=0.2, user_seconds=0.1,
                        system_seconds=0.05, peak_rss_bytes=100)
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(runner, "ROOT", Path(directory)), \
                patch.object(runner, "measure", side_effect=measure), \
                patch.object(runner, "source_inputs", return_value=[]):
            config = self.config | dict(strategy="slice", bound=0, exact_length=0,
                                        query_slot=0, null_kind="null")
            run = runner.run_configuration("verify", config, cbmc="cbmc", timeout=1,
                                           destination=Path(directory))
            self.assertEqual(run["verdict"], "passed")
            self.assertEqual([timeout for argv, timeout in calls], [1, 0.8])
            self.assertEqual(calls[1][0], calls[0][0] + ["--show-properties"])
            self.assertEqual(run["wall_seconds"], 0.4)
            self.assertEqual(run["property_manifest"]["property_count"], len(contracts))
            self.assertEqual(run["required_unwind_properties"], [])
            self.assertIn("--unwinding-assertions", calls[1][0])

    def test_static_property_census_allows_statically_complete_loops(self):
        data = [{"result": [{"property": "h.assertion.1", "status": "SUCCESS"}]},
                {"cProverStatus": "success"}]
        self.assertEqual(runner.evaluate("verify", data, 0)[0], "unresolved")
        self.assertEqual(runner.evaluate("verify", data, 0,
                         expected_properties={"h.assertion.1"})[0], "passed")
        for expected in (set(), {"h.assertion.1", "h.assertion.2"}):
            self.assertNotEqual(runner.evaluate("verify", data, 0, expected_properties=expected)[0], "passed")
        data[0]["result"].append({"property": "h.unwind.0", "status": "FAILURE"})
        self.assertEqual(runner.evaluate("verify", data, 0,
                         expected_properties={"h.assertion.1"}, expected_unwinds={"h.unwind.1"})[0], "failed")

    def test_baseline_requires_census_and_named_contracts_with_both_unwinds(self):
        harness = (runner.ROOT / "verification/harness.c").read_text()
        contracts = {f"harness.assertion.{i}": name for i, name in
                     enumerate(re.findall(r'^\s*"([^"]+)"\);$', harness, re.MULTILINE), 1)}
        self.assertGreater(len(contracts), 10)
        for bound in (8, 16):
            config = dict(target="baseline", profile="tlv8", capacity=1, case="arbitrary", bound=bound)
            unwinds = runner.recorded_unwind_properties(config)

            def measure(argv, stdout, stderr, timeout):
                if "--show-properties" in argv:
                    data = [{"properties": [{"name": name} for name in manifest]}]
                else:
                    rows = [dict(property=name, description=label, status="SUCCESS")
                            for name, label in observed.items()]
                    rows += [dict(property=name, status="SUCCESS") for name in unwinds]
                    data = [{"result": rows}, {"cProverStatus": "success"}]
                stdout.write_text(json.dumps(data))
                return dict(timeout=False, exitcode=0, wall_seconds=0.1, user_seconds=0,
                            system_seconds=0, peak_rss_bytes=100)

            partial = {k: v for k, v in contracts.items() if v != "success consumes exactly one encoded record"}
            for manifest, observed, verdict in ((contracts, contracts, "passed"), (contracts, {}, "unresolved"),
                                                 ({}, contracts, "unresolved"), (partial, partial, "unresolved"),
                                                 (partial, contracts, "unresolved"),
                                                 (dict(contracts, safety="safety check"), contracts, "unresolved")):
                with self.subTest(bound=bound, manifest=len(manifest), observed=len(observed)), \
                        tempfile.TemporaryDirectory() as directory, patch.object(runner, "ROOT", Path(directory)), \
                        patch.object(runner, "source_inputs", return_value=[]), \
                        patch.object(runner, "measure", side_effect=measure):
                    run = runner.run_configuration("verify", config, cbmc="cbmc", timeout=1,
                                                   destination=Path(directory))
                    self.assertEqual(run["verdict"], verdict)
                    self.assertEqual(run["property_manifest"]["argv"][-1], "--show-properties")

    def test_unwind_inventories_depend_on_the_measured_partition_and_source(self):
        config = self.config | dict(strategy="slice", bound=1, exact_length=1, query_slot=0)
        self.assertEqual(runner.recorded_unwind_properties(config), {"tlv_parse2.unwind.4"})
        self.assertEqual(runner.recorded_unwind_properties(config | {"profile": "ns-ipv4"}),
                         {"tlv_parse2.unwind.4", "reference_sequence.unwind.0"})
        for change in ({"bound": 8}, {"strategy": "arrays"}, {"query_slot": None},
                       {"bound": 10, "exact_length": 10}):
            with self.subTest(change=change):
                self.assertIsNone(runner.recorded_unwind_properties(config | change))
        self.assertIsNone(runner.recorded_unwind_properties(config, Path("other-checkout")))
        for length in (256, 257):
            self.assertEqual(runner.recorded_unwind_properties(self.tlv255 | {"exact_length": length}), set())

    def test_ns_ipv4_slot_zero_unwind_inventory_reaches_fourteen_bytes(self):
        config = self.config | dict(profile="ns-ipv4", capacity=1, strategy="slice",
                                    bound=14, exact_length=14, query_slot=0)
        self.assertEqual(runner.recorded_unwind_properties(config),
                         {"tlv_parse2.unwind.4", "reference_sequence.unwind.0"})
        for change in ({"bound": 15, "exact_length": 15}, {"capacity": 2}, {"profile": "tlv8"}):
            with self.subTest(change=change):
                self.assertIsNone(runner.recorded_unwind_properties(config | change))

    def test_sequence_proof_requires_every_dynamic_unwind_in_addition_to_static_census(self):
        config = dict(target="osmo-sequence", case="arbitrary", profile="ns-ipv4",
                      capacity=1, bound=8, strategy="slice")
        static = self.sequence_status | self.sequence_fields | self.preserved
        unwinds = {"make_input.unwind.0", "make_input.unwind.1", "check_input.unwind.0",
                   "reference_sequence.unwind.0", "tlv_parse2.unwind.4"}

        def measure(argv, stdout, stderr, timeout):
            if "--show-properties" in argv:
                data = [{"properties": [{"name": name} for name in static.keys() - missing]}]
            else:
                properties = {key: value for key, value in static.items() if key not in missing}
                properties.update({name: "unwinding assertion" for name in unwinds - missing})
                data = [{"result": [{"property": name, "description": desc, "status": "SUCCESS"}
                                    for name, desc in properties.items()]}, {"cProverStatus": "success"}]
            stdout.write_text(json.dumps(data))
            return dict(timeout=False, exitcode=0, wall_seconds=0.1, user_seconds=0.1,
                        system_seconds=0, peak_rss_bytes=100)

        for missing in [set(), *({name} for name in sorted(unwinds | self.sequence_fields.keys())), unwinds]:
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as directory, \
                    patch.object(runner, "ROOT", Path(directory)), \
                    patch.object(runner, "source_inputs", return_value=[]), \
                    patch.object(runner, "measure", side_effect=measure):
                run = runner.run_configuration("verify", config, cbmc="cbmc", timeout=1,
                                               destination=Path(directory))
                self.assertEqual(run["verdict"], "unresolved" if missing else "passed")
                self.assertEqual(run["required_unwind_properties"], sorted(unwinds))

    def test_zero_assumptions_require_explicit_complete_census_and_opt_in(self):
        data = [{"goals": [], "totalGoals": 0, "goalsCovered": 0}]
        self.assertEqual(runner.evaluate("assumptions", data, 0)[0], "unresolved")
        self.assertEqual(runner.evaluate("assumptions", data, 0, expected_assumption_sites=set())[0], "passed")
        for broken in ([], [{"goals": []}], [{"goals": [], "totalGoals": 1, "goalsCovered": 0}]):
            self.assertNotEqual(runner.evaluate("assumptions", broken, 0,
                                expected_assumption_sites=set())[0], "passed")

    def test_static_manifest_requires_unique_nonempty_property_names(self):
        self.assertEqual(runner.static_property_names([{"properties": [{"name": "h.1"}]}]), {"h.1"})
        for data in ([], [{"properties": []}], [{"properties": [{"name": "h.1"}] * 2}],
                     [{"properties": [None]}], [{"messageType": "ERROR"}]):
            self.assertIsNone(runner.static_property_names(data))

    def test_proof_failure_survives_incomplete_or_malformed_census(self):
        failure = {"property": "h.unwind.0", "status": "FAILURE"}
        for data in ([{"result": [failure]}, {"messageType": "ERROR"}],
                     [{"result": [failure, failure]}], [{"result": [failure, None]}],
                     [{"result": [failure]}, None]):
            with self.subTest(data=data):
                self.assertEqual(runner.evaluate("verify", data, 0)[0], "failed")
        for data in (None, [], [{"result": None}]):
            self.assertEqual(runner.evaluate("verify", data, 10)[0], "failed")

    def test_exit_ten_with_malformed_proof_log_is_failed(self):
        def measure(argv, stdout, stderr, timeout):
            stdout.write_text("partial invalid JSON")
            return dict(timeout=False, exitcode=10)
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(runner, "ROOT", Path(directory)), \
                patch.object(runner, "measure", side_effect=measure), \
                patch.object(runner, "source_inputs", return_value=[]):
            run = runner.run_configuration("verify", self.config, cbmc="cbmc", timeout=1,
                                           destination=Path(directory))
            self.assertEqual(run["verdict"], "failed")

    def test_timed_out_proof_keeps_diagnostic_but_remains_unresolved(self):
        diagnostic = [{"result": [{"property": "h.assertion.1", "status": "FAILURE"}]}]

        def measure(argv, stdout, stderr, timeout):
            stdout.write_text(json.dumps(diagnostic))
            return dict(timeout=True, exitcode=-9)

        with tempfile.TemporaryDirectory() as directory, \
                patch.object(runner, "ROOT", Path(directory)), \
                patch.object(runner, "measure", side_effect=measure) as probe, \
                patch.object(runner, "source_inputs", return_value=[]):
            run = runner.run_configuration("verify", self.config, cbmc="cbmc", timeout=1,
                                           destination=Path(directory))
            self.assertEqual(run["verdict"], "unresolved")
            self.assertEqual(json.loads((Path(directory) / run["log"]).read_text()), diagnostic)
            probe.assert_called_once()

    def test_duplicate_property_ids_and_malformed_entries_fail_closed(self):
        for entries in ([{"property": "h.unwind.0", "status": "SUCCESS"}] * 2,
                        [None], [{"status": []}], [{"property": [], "status": "SUCCESS"}]):
            with self.subTest(entries=entries):
                self.assertNotEqual(runner.evaluate("verify", [{"result": entries},
                                    {"cProverStatus": "success"}], 0)[0], "passed")

if __name__ == "__main__":
    unittest.main()
