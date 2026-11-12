"""Integrity and complete-build configuration for the pinned upstream."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("build_upstream", ROOT / "scripts/build_upstream.py")


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if SPEC.origin and Path(SPEC.origin).exists():
            cls.builder = importlib.util.module_from_spec(SPEC)
            SPEC.loader.exec_module(cls.builder)
        else:
            cls.builder = None

    def test_builder_exists(self):
        self.assertIsNotNone(self.builder, "verified upstream build tool is missing")

    def test_lock_pins_approved_release(self):
        lock = json.loads((ROOT / "config/upstream.lock.json").read_text())
        self.assertEqual(lock["platform"], "linux/arm64")
        self.assertEqual(lock["libosmocore"]["commit"], "73fed749b1e0ccb8f55226adab0f023561e51ed3")
        self.assertEqual(lock["cbmc"]["version"], "6.11.0")

    def test_archive_existing_tree_rejects_modifications(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive, source = root / "source.tar.gz", root / "source"
            with tarfile.open(archive, "w:gz") as stream:
                member = tarfile.TarInfo("upstream/COPYING")
                member.size = 7
                stream.addfile(member, io.BytesIO(b"license"))
            self.builder.extract_source(archive, source)
            self.builder.extract_source(archive, source)
            (source / "COPYING").write_text("tampered")
            with self.assertRaisesRegex(ValueError, "modified"):
                self.builder.extract_source(archive, source)

    def test_rebuild_rejects_stale_experimental_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            (source / "configure.ac").write_text("original\n")
            with patch.object(self.builder, "run"), patch.object(self.builder, "tool_versions", return_value={}):
                self.builder.build_variant(source, root / "build", root / "prefix", False)
                (source / "configure.ac").write_text("mutated\n")
                with self.assertRaisesRegex(ValueError, "configuration changed"):
                    self.builder.build_variant(source, root / "build", root / "prefix", False)

    def test_rebuild_rejects_modified_compilation_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            (source / "configure.ac").write_text("original\n")
            with patch.object(self.builder, "run"), patch.object(self.builder, "tool_versions", return_value={}):
                self.builder.build_variant(source, root / "build", root / "prefix", False)
                (root / "build/bootstrap-source/configure.ac").write_text("tampered\n")
                with self.assertRaisesRegex(ValueError, "bootstrap source was modified"):
                    self.builder.build_variant(source, root / "build", root / "prefix", False)

    def test_build_tools_cannot_discover_parent_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "--quiet", str(root)], check=True)
            source, build = root / "source", root / "build"
            source.mkdir()
            (source / "configure.ac").write_text("original\n")
            with patch.object(self.builder, "run") as run, patch.object(self.builder, "tool_versions", return_value={}):
                self.builder.build_variant(source, build, root / "prefix", False)
            env = run.call_args_list[0].kwargs["env"]
            for cwd in (build, build / "bootstrap-source"):
                result = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd,
                                        env=env, capture_output=True)
                self.assertNotEqual(result.returncode, 0, f"parent repository visible from {cwd}")

    def test_checksum_rejects_corruption(self):
        if self.builder is None:
            self.skipTest("build tool missing")
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "archive"
            archive.write_bytes(b"original")
            self.builder.verify_checksum(archive, hashlib.sha256(b"original").hexdigest())
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                self.builder.verify_checksum(archive, "0" * 64)

    def test_archive_rejects_escape(self):
        if self.builder is None:
            self.skipTest("build tool missing")
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "archive.tar.gz"
            with tarfile.open(archive, "w:gz") as stream:
                member = tarfile.TarInfo("top/../../escape")
                member.size = 1
                stream.addfile(member, io.BytesIO(b"x"))
            with self.assertRaises(ValueError):
                self.builder.extract_source(archive, Path(directory) / "source")

    def test_build_preserves_input_and_keeps_complete_libraries(self):
        if self.builder is None:
            self.skipTest("build tool missing")
        for sanitize in (False, True):
            with self.subTest(sanitize=sanitize), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source, build, prefix = (root / name for name in ("source", "build", "prefix"))
                source.mkdir()
                (source / "configure.ac").write_text("upstream source\n")
                (source / "COPYING").write_text("upstream license\n")
                with patch.object(self.builder, "run") as run, patch.object(self.builder, "tool_versions", return_value={}):
                    self.builder.build_variant(source, build, prefix, sanitize)
                self.assertEqual(sorted(path.name for path in source.iterdir()), ["COPYING", "configure.ac"])
                calls = run.call_args_list
                configure = next(call for call in calls if str(call.args[0][0]).endswith("/configure"))
                self.assertIn("--enable-gb", configure.args[0])
                self.assertIn("--enable-vty", configure.args[0])
                self.assertNotIn("--disable-ctrl", configure.args[0])
                self.assertEqual(configure.kwargs["env"].get("GIT_CEILING_DIRECTORIES"),
                                 str(build.resolve()) + ":" + str(build.resolve().parent))
                self.assertIn("-std=gnu11", configure.kwargs["env"]["CFLAGS"])
                self.assertEqual("-fsanitize=address,undefined" in configure.kwargs["env"]["CFLAGS"], sanitize)
                self.assertTrue(any(call.args[0][-1] == "install" for call in calls))
                self.assertTrue((build / "bootstrap-source/COPYING").exists())


if __name__ == "__main__":
    unittest.main()
