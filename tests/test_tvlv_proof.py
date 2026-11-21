"""The pre-unroll manifest alone cannot certify a TvLV equivalence proof."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import tvlv_equivalence as pilot


class TvLVProofTests(unittest.TestCase):
    def test_each_measured_unwind_is_required(self):
        for entry in ("one", "sequence"):
            unwinds = ["check_form.unwind.0", "check_form.unwind.1"]
            if entry == "sequence":
                unwinds.append("tlv_parse2.unwind.4")
            contracts = [
                {"property": f"contract.{i}", "description": label, "status": "SUCCESS"}
                for i, label in enumerate(sorted(pilot.CONTRACTS[entry]))
            ]
            static_ids = {prop["property"] for prop in contracts}
            for missing in (None, *unwinds):
                with self.subTest(entry=entry, missing=missing):
                    results = contracts + [{"property": name, "status": "SUCCESS"}
                                           for name in unwinds if name != missing]
                    data = [{"result": results}, {"cProverStatus": "success"}]
                    run = {"entry": entry, "mode": "verify", "exitcode": 0, "timeout": False}
                    pilot.check_result(run, data, static_ids)
                    self.assertEqual(run["verdict"], "unresolved" if missing else "passed")
