"""A portable evidence index binds every build input and collector tool to its source."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ns14_provenance as provenance


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        lock = {"libosmocore": {"sha256": provenance.ARCHIVE_SHA256, "commit": provenance.UPSTREAM_REVISION}}
        for name in provenance.PROJECT_INPUTS:
            self.put(name, json.dumps(lock) if name.endswith("lock.json") else name)
        self.put("scripts/audit_ns14.py", "import run_cbmc as runner\nfrom collection import partitions\n")
        self.put("scripts/collection.py", "from budgets import limit\n")
        self.put("scripts/budgets.py", "limit = 1\n")
        self.put("scripts/run_cbmc.py", "import json\n")
        self.commit("initial collector")
        self.revision = self.git("rev-parse", "HEAD").strip()
        def digest(data):
            return hashlib.sha256(data).hexdigest()

        inputs = {name: digest((self.root / name).read_bytes()) for name in provenance.PROJECT_INPUTS}

        # Small independent build inventory fixture. Exercise the actual group hash
        # format, including names, memberships and contents, without an upstream build.
        groups = {}
        for prefix in provenance.EXTERNAL_INVENTORIES:
            raw = {prefix + "a.h": digest(b"alpha"), prefix + "b.h": digest(b"beta")}
            groups[prefix] = (len(raw), provenance.inventory_digest(raw))
            inputs.update(raw)
        mock_groups = patch.dict(provenance.EXTERNAL_INVENTORIES, groups, clear=True)
        mock_groups.start()
        self.addCleanup(mock_groups.stop)
        self.index = {"schema": 1, "git_head": self.revision, "git_dirty": False,
                      "upstream": provenance.UPSTREAM_REVISION,
                      "source_hashes": inputs, "tool_sha256": {
                          p.name: digest(p.read_bytes()) for p in (self.root / "scripts").glob("*.py")}}
        (self.root / "scripts/collection.py").rename(self.root / "scripts/run_sequences.py")
        self.put("scripts/audit_ns14.py", "import run_cbmc, build_upstream\n"
                 "from ns14_provenance import verify_provenance\nfrom run_sequences import partitions\n")
        self.put("scripts/ns14_provenance.py", "import ast\n")
        self.put("scripts/build_upstream.py", "import hashlib\n")
        self.put("verification/upstream_harness.c", "different current harness")
        self.commit("revised collector")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True)

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, message):
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", message)

    def test_older_collector_is_verified_offline_against_its_own_tree(self):
        result = provenance.verify_provenance(self.index, self.root)
        self.assertEqual(result, self.index["source_hashes"]["verification/upstream_harness.c"])
        self.assertFalse((self.root / "build").exists())

    def test_compact_tool_inventory_authenticates_the_same_filenames_and_contents(self):
        compact = dict(self.index, schema=2)
        tools = compact.pop("tool_sha256")
        compact["tool_inventory_sha256"] = provenance.inventory_digest(tools)
        self.assertEqual(provenance.verify_provenance(compact, self.root),
                         provenance.verify_provenance(self.index, self.root))
        substituted = dict(tools)
        substituted["other.py"] = substituted.pop("collection.py")
        for override in ({"tool_inventory_sha256": provenance.inventory_digest(substituted)},
                         {"tool_inventory_sha256": tools}, {"tool_inventory_sha256": "0" * 64},
                         {"tool_sha256": tools}, {"schema": 1}):
            with self.subTest(override=override), self.assertRaisesRegex(ValueError, "tool inventory"):
                provenance.verify_provenance(compact | override, self.root)
        for schema in (None, True, "1", 2.0, 3):
            with self.subTest(schema=schema), self.assertRaisesRegex(ValueError, "schema"):
                provenance.verify_provenance(compact | {"schema": schema}, self.root)

    def test_tool_inventory_tracks_the_new_collector_and_source_preparation(self):
        current = copy.deepcopy(self.index)
        current["git_head"] = self.git("rev-parse", "HEAD").strip()
        current["source_hashes"]["verification/upstream_harness.c"] = hashlib.sha256(b"different current harness").hexdigest()
        with self.assertRaisesRegex(ValueError, "tool"):
            provenance.verify_provenance(current, self.root)
        del current["tool_sha256"]["collection.py"]
        for name in ("audit_ns14.py", "run_sequences.py", "ns14_provenance.py", "build_upstream.py"):
            current["tool_sha256"][name] = hashlib.sha256((self.root / "scripts" / name).read_bytes()).hexdigest()
        provenance.verify_provenance(current, self.root)

    def test_rejects_wrong_names_hashes_missing_members_and_dirty_collector(self):
        for name in ("src/upstream_config.c", "build/upstream/source/a.h", "build/upstream/normal/b.h"):
            for change in ("drop", "alter", "rename"):
                bad = copy.deepcopy(self.index)
                old = bad["source_hashes"].pop(name)
                if change == "alter":
                    bad["source_hashes"][name] = "1" * 64
                elif change == "rename":
                    bad["source_hashes"][name + "/../../wrong"] = old
                with self.subTest(name=name, change=change), self.assertRaises(ValueError):
                    provenance.verify_provenance(bad, self.root)
        for fields in ({"git_dirty": True}, {"git_head": "HEAD"}, {"git_head": "a" * 40},
                       {"tool_sha256": {}}, {"upstream": "b" * 40}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                provenance.verify_provenance(self.index | fields, self.root)


if __name__ == "__main__":
    unittest.main()
