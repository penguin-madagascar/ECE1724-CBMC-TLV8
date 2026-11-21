"""Proof verdicts require agreement between static properties, symex, and solver results."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import tvlv_equivalence as pilot


class TvLVProofTests(unittest.TestCase):
    def proof(self, entry, reported, traced, *, omit_static=False, extra_static=False, verbose=True):
        contracts = [
            {"property": f"contract.{i}", "description": label, "status": "SUCCESS"}
            for i, label in enumerate(sorted(pilot.CONTRACTS[entry]))
        ]
        inventory = {prop["property"] for prop in contracts}
        results = contracts[1:] if omit_static else contracts.copy()
        if extra_static:
            results.append({"property": "unexpected.assertion.1", "status": "SUCCESS"})
        results.extend({"property": name, "status": "SUCCESS"} for name in reported)
        data = [{"result": results}, {"cProverStatus": "success"}]
        if verbose:
            data.append({"messageText": "Unwinding loop on_dso_load_tlv.0 iteration 1"})
        data.extend({"messageText": message} for message in traced)
        run = {"entry": entry, "mode": "verify", "exitcode": 0, "timeout": False}
        pilot.check_result(run, data, inventory)
        return run["verdict"]

    def test_single_record_proof_without_dynamic_assertions(self):
        self.assertEqual(self.proof("one", [], []), "passed")
        self.assertEqual(self.proof("one", [], [], verbose=False), "unresolved")
        for options in ({"omit_static": True}, {"extra_static": True}):
            with self.subTest(options=options):
                self.assertEqual(self.proof("one", [], [], **options), "unresolved")

    def test_sequence_requires_its_record_loop_in_both_trace_and_results(self):
        reported = ["tlv_parse2.unwind.4"]
        traced = ["Not unwinding loop tlv_parse2.4 iteration 3 file tlv_parser.c line 423"]
        self.assertEqual(self.proof("sequence", reported, traced * 2), "passed")
        for results, messages in (([], traced), (reported, []), ([], [])):
            with self.subTest(results=results, messages=messages):
                self.assertEqual(self.proof("sequence", results, messages), "unresolved")

    def test_unexpected_or_malformed_loop_records_are_rejected(self):
        reported = ["check_form.unwind.0"]
        traced = ["Not unwinding loop check_form.0 iteration 133"]
        for results, messages in (([], traced), (reported, []), (reported, traced),
                                  ([], ["Not unwinding loop malformed"])):
            with self.subTest(results=results, messages=messages):
                self.assertEqual(self.proof("one", results, messages), "unresolved")
