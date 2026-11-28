"""Check the portable NS14 evidence format with small synthetic CBMC reports."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit_ns14 as audit
import run_cbmc as runner
from ns14_provenance import PROJECT_INPUTS


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def make_bundle(folder):
    harness = folder / audit.HARNESS.name
    shutil.copyfile(runner.ROOT / audit.HARNESS, harness)
    index = {"schema": 1, "cbmc": "6.11.0", "upstream": audit.SPEC["upstream_commit"],
             "source_hashes": {audit.HARNESS.as_posix(): audit.sha256(harness)}, "jobs": {}}
    lines = harness.read_text().splitlines()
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
                if kind != "null":
                    props.append({"property": "check_input.assertion.1", "status": "SUCCESS",
                                  "description": "input bytes are preserved"})
                for i, field in enumerate(("offsets", "lengths"), start=2):
                    props.append({"property": f"harness_sequence.assertion.{i}", "status": "SUCCESS",
                                  "description": f"sequence: first K occurrence {field} and absent slots"})
                props.append({"property": "synthetic.safety.0", "status": "SUCCESS"})
                census = path.with_suffix(".properties.json")
                write(census, [{"properties": [{"name": p["property"]} for p in props]}])
                job.update(census_exitcode=0, census_timeout=False, census_sha256=audit.sha256(census))
                props.extend({"property": ident, "status": "SUCCESS"} for ident in
                             runner.recorded_unwind_properties(config))
                write(path, [{"result": props}, {"cProverStatus": "success"}])
            elif mode == "cover":
                if n == 0:
                    reached = {"cover_sequence_call", "cover_sequence_return", "cover_sequence_success",
                               f"cover_sequence_empty_{kind}"}
                else:
                    reached = audit.GOALS - {"cover_sequence_empty_null", "cover_sequence_empty_nonnull"}
                    if n == 1:
                        reached = {"cover_sequence_" + goal for goal in
                                   ("call", "return", "header", "value", "unknown", "first_error")}
                cover = [{"goal": f"g{i}", "status": "satisfied" if label in reached else "failed",
                          "sourceLocation": {"function": "harness_sequence", "file": str(audit.HARNESS),
                                             "line": str(lines.index(label + ":") + 2)}}
                         for i, label in enumerate(sorted(audit.GOALS))]
                write(path, [{"goals": cover, "totalGoals": len(cover), "goalsCovered": len(reached)}])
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


class RecorderInputTests(unittest.TestCase):
    def test_index_preserves_the_measurements_returned_for_each_job(self):
        config = audit.CONFIGS[0]
        metrics = {"wall_seconds": 1.75, "user_seconds": 1.25,
                   "system_seconds": 0.125, "peak_rss_bytes": 98304}

        def execute(snapshot, folder, mode, config, timeout):
            log = Path(mode) / "raw.json"
            write(folder / log, [])
            return {**metrics, "argv": audit.normalized_command(mode, config), "log": str(log),
                    "sha256": {}, "exitcode": 0, "timeout": False, "verdict": "unresolved",
                    "coverage_complete": False}

        with tempfile.TemporaryDirectory() as tmp, patch.object(audit, "CONFIGS", [config]), \
                patch.object(audit, "ProcessPoolExecutor", ThreadPoolExecutor), \
                patch.object(audit, "run_snapshot_job", execute):
            folder = Path(tmp)
            audit.collect_jobs(folder, {"source_hashes": {}, "jobs": {}}, runner.ROOT, 1, 30)
            jobs = json.loads((folder / "index.json").read_bytes())["jobs"]
        for mode in audit.MODES:
            recorded = jobs[audit.job_name(mode, config)]
            self.assertEqual({key: recorded[key] for key in metrics}, metrics)

    def test_jobs_use_only_verified_project_and_build_inputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            checkout, snapshot, results = (base / name for name in ("checkout", "snapshot", "results"))
            names = (*PROJECT_INPUTS, "build/upstream/source/src/gsm/tlv_parser.c",
                     "build/upstream/source/src/gb/gprs_ns2.c", "build/upstream/normal/config.h",
                     "build/upstream/source/include/osmocom/gsm/tlv.h")
            for name in (*names, "scripts/run_cbmc.py"):
                dest = checkout / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                original = runner.ROOT / name
                dest.write_bytes(original.read_bytes() if not name.startswith("build/") else b"/* fixture */\n")
            for shadow in ("include/osmocom/gsm/tlv.h", "verification/study.h", "src/study.h",
                           "build/upstream/normal/osmocom/gsm/tlv.h"):
                dest = checkout / shadow
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text("/* unlisted */\n")
            hashes = {name: audit.sha256(checkout / name) for name in names}
            runner_hash = audit.sha256(checkout / "scripts/run_cbmc.py")
            with patch.object(runner, "ROOT", checkout):
                audit.copy_inputs(snapshot, hashes, runner_hash)
                (checkout / "include/study.h").write_text("/* changed after initial hash */\n")
                with self.assertRaisesRegex(ValueError, "Input changed"):
                    audit.copy_inputs(base / "next-snapshot", hashes, runner_hash)
            self.assertEqual({str(p.relative_to(snapshot)) for p in snapshot.rglob("*") if p.is_file()},
                             {*names, "scripts/run_cbmc.py"})

            # Observe the actual runner invocation and result path without a solver.
            (results / "assumptions").mkdir(parents=True)
            cbmc = base / "cbmc"
            cbmc.write_text('#!/bin/sh\nprintf "%s\\n" "$PWD" "${CPATH-unset}" "${C_INCLUDE_PATH-unset}" "$@" >&2\n'
                            'echo "[]"\n')
            cbmc.chmod(0o755)
            env = {"PATH": str(base) + os.pathsep + os.environ["PATH"],
                   "CPATH": str(checkout / "include"), "C_INCLUDE_PATH": str(checkout / "src")}
            config = audit.CONFIGS[-1]
            with patch.dict(os.environ, env):
                job = audit.run_snapshot_job(snapshot, results, "assumptions", config, 10)
            log = results / job["log"]
            invocation = log.with_suffix(".stderr").read_text().splitlines()
            self.assertEqual(invocation[:3], [str(snapshot), "unset", "unset"])
            self.assertEqual(audit.normalize(invocation[3:], snapshot),
                             audit.normalized_command("assumptions", config)[1:])
            self.assertEqual(job["sha256"], {str(snapshot / name): digest for name, digest in hashes.items()})
            self.assertEqual(log.read_text().strip(), "[]")


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.index = make_bundle(self.folder)
        # Independent expected ID lists for the synthetic proof reports.
        common = (b"harness_sequence.assertion.1\nharness_sequence.assertion.2\n"
                  b"harness_sequence.assertion.3\nsynthetic.safety.0\n")
        inventories = patch.dict(audit.SPEC, {"static_inventories": {
            "empty_null": {"count": 4, "sha256": hashlib.sha256(common).hexdigest()},
            "other_partitions": {"count": 5,
                                 "sha256": hashlib.sha256(b"check_input.assertion.1\n" + common).hexdigest()},
        }})
        inventories.start()
        self.addCleanup(inventories.stop)
        # These reports exercise solver semantics. Git/source checks have their own fixtures.
        provenance = patch.object(audit, "verify_provenance",
                                  return_value=audit.sha256(self.folder / audit.HARNESS.name))
        provenance.start()
        self.addCleanup(provenance.stop)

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

    def test_rehashed_zero_length_coverage_cannot_be_swapped(self):
        jobs = [self.index["jobs"][f"cover/0-{kind}"] for kind in ("null", "nonnull")]
        paths = [self.folder / job["raw"] for job in jobs]
        left, right = [p.read_bytes() for p in paths]
        paths[0].write_bytes(right)
        paths[1].write_bytes(left)
        for job, path in zip(jobs, paths):
            job["sha256"] = audit.sha256(path)
        audit.save(self.folder, self.index)
        with self.assertRaisesRegex(ValueError, "empty-input coverage"):
            audit.check(self.folder)

    def change_property(self, partition, ident, replacement=None):
        job = self.index["jobs"][f"verify/{partition}"]
        path = self.folder / job["raw"]
        census = path.with_suffix(".properties.json")
        for raw, group, key, digest in ((path, "result", "property", "sha256"),
                                        (census, "properties", "name", "census_sha256")):
            doc = json.loads(raw.read_bytes())
            prop = next(p for p in doc[0][group] if p[key] == ident)
            if replacement is None:
                doc[0][group].remove(prop)
            else:
                prop[key] = replacement
            write(raw, doc)
            job[digest] = audit.sha256(raw)
        audit.save(self.folder, self.index)

    def test_rehashed_proof_and_census_both_omit_retained_length(self):
        self.change_property("2-bytes", "harness_sequence.assertion.3")
        with self.assertRaisesRegex(ValueError, "missing contract harness_sequence.assertion.3"):
            audit.check(self.folder)

    def test_rehashed_proof_and_census_must_match_the_independent_ids(self):
        for partition in ("0-null", "0-nonnull", "1-bytes", "14-bytes"):
            with self.subTest(partition=partition):
                self.change_property(partition, "synthetic.safety.0", "synthetic.substitute")
                with self.assertRaisesRegex(ValueError, f"verify/{partition}: static IDs"):
                    audit.check(self.folder)
                self.change_property(partition, "synthetic.substitute", "synthetic.safety.0")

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
