"""Check the portable NS14 evidence format with small synthetic CBMC reports."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit_ns14 as audit
import run_cbmc as runner


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def make_bundle(folder):
    harness = folder / audit.HARNESS.name
    shutil.copyfile(runner.ROOT / audit.HARNESS, harness)
    index = {"schema": 1, "cbmc": "6.11.0", "upstream": audit.SPEC["upstream_commit"],
             "source_hashes": {audit.HARNESS.as_posix(): audit.sha256(harness)}, "jobs": {}}
    lines = harness.read_text().splitlines()
    cover = [{"goal": f"g{i}", "status": "satisfied", "sourceLocation": {
        "function": "harness_sequence", "file": str(audit.HARNESS), "line": str(lines.index(label + ":") + 2)}}
             for i, label in enumerate(sorted(audit.GOALS))]
    for config in audit.CONFIGS:
        n, kind = config["bound"], config["null_kind"]
        stem = f"osmo-sequence-ns-ipv4-{n}-1-arbitrary-strategy-slice-exact_length-{n}-query_slot-0"
        if kind:
            stem += "-null_kind-" + kind
        for mode in audit.MODES:
            path = folder / mode / (stem + ".json")
            job = {"argv": audit.normalized_command(mode, config), "exitcode": 0, "timeout": False,
                   "raw": path.relative_to(folder).as_posix()}
            if mode == "verify":
                props = [{"property": "harness_sequence.assertion.1", "status": "SUCCESS",
                          "description": "sequence: exact status and count including dropped records"}]
                if n:
                    props.append({"property": "check_input.assertion.1", "status": "SUCCESS",
                                  "description": "input bytes are preserved"})
                census = path.with_suffix(".properties.json")
                write(census, [{"properties": [{"name": p["property"]} for p in props]}])
                job.update(census_exitcode=0, census_timeout=False, census_sha256=audit.sha256(census))
                props.extend({"property": ident, "status": "SUCCESS"} for ident in
                             runner.recorded_unwind_properties(config))
                write(path, [{"result": props}, {"cProverStatus": "success"}])
            elif mode == "cover":
                write(path, [{"goals": cover, "totalGoals": len(cover), "goalsCovered": len(cover)}])
            else:
                goals = []
                for file, function, line in runner.expected_assumption_sites(config, harness):
                    for side in ("before", "after"):
                        goals.append({"goal": f"g{len(goals)}", "status": "satisfied",
                                      "description": f"assert(false) {side} assume(input != NULL)",
                                      "sourceLocation": {"file": file, "function": function, "line": line}})
                write(path, [{"goals": goals, "goalsCovered": len(goals), "totalGoals": len(goals)}])
            job["sha256"] = audit.sha256(path)
            index["jobs"][audit.job_name(mode, config)] = job
    audit.save(folder, index)
    return index


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.index = make_bundle(self.folder)

    def test_complete_bundle_is_rechecked_from_raw_files(self):
        digest = audit.sha256(self.folder / "index.json")
        result = audit.check(self.folder, digest)
        self.assertEqual((result["partitions"], result["raw_reports"], result["covered_goals"],
                          result["assumption_goals"]), (16, 64, 15, 30))
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            audit.check(self.folder, "0" * 64)

    def test_missing_partition_and_substituted_command_are_rejected(self):
        job = self.index["jobs"].pop("cover/14-bytes")
        audit.save(self.folder, self.index)
        with self.assertRaisesRegex(ValueError, "partition"):
            audit.check(self.folder)
        job["argv"] = self.index["jobs"]["cover/13-bytes"]["argv"]
        self.index["jobs"]["cover/14-bytes"] = job
        audit.save(self.folder, self.index)
        with self.assertRaisesRegex(ValueError, "wrong configuration"):
            audit.check(self.folder)

    def test_missing_raw_and_changed_static_or_semantic_evidence(self):
        job = self.index["jobs"]["verify/14-bytes"]
        path = self.folder / job["raw"]
        content = json.loads(path.read_bytes())
        content[0]["result"].pop()
        write(path, content)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            audit.check(self.folder)
        job["sha256"] = audit.sha256(path)
        audit.save(self.folder, self.index)
        with self.assertRaisesRegex(ValueError, "unsuccessful proof"):
            audit.check(self.folder)
        path.with_suffix(".properties.json").unlink()
        with self.assertRaises(FileNotFoundError):
            audit.check(self.folder)


if __name__ == "__main__":
    unittest.main()
