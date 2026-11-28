#!/usr/bin/env python3
"""Fetch a verified complete libosmocore tree and build native library prefixes.

The canonical source is never bootstrapped in place. Each build uses its own
complete copy; build_variant also accepts explicit experimental source trees.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = ROOT / "config/upstream.lock.json"
UPSTREAM = ROOT / "build/upstream"


def verify_checksum(path: Path, expected: str) -> None:
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch for {path}: expected {expected}, got {actual}")


def tree_hashes(directory: Path) -> dict[str, str]:
    return {str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(directory.rglob("*")) if path.is_file()}


def extract_source(archive: Path, destination: Path) -> None:
    """Extract only regular files/directories from the pinned one-root archive."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        unpacked = Path(temporary) / "source"
        unpacked.mkdir()
        with tarfile.open(archive, "r:gz") as stream:
            members = stream.getmembers()
            roots = {Path(member.name).parts[0] for member in members}
            if len(roots) != 1:
                raise ValueError("archive must have exactly one source root")
            for member in members:
                parts = Path(member.name).parts
                if member.name.startswith("/") or ".." in parts or not (member.isfile() or member.isdir()):
                    raise ValueError(f"unsafe source archive entry: {member.name}")
                relative = Path(*parts[1:])
                target = unpacked / relative
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with stream.extractfile(member) as source, target.open("wb") as output:
                        shutil.copyfileobj(source, output)
                    target.chmod(member.mode)
        if not destination.exists():
            try:
                unpacked.rename(destination)
                return
            except OSError:
                if not destination.is_dir():
                    raise
                # Another build may have installed the canonical tree first.
        if tree_hashes(destination) != tree_hashes(unpacked):
            raise ValueError(f"canonical source was modified: {destination}")


def prepare_source() -> Path:
    lock = json.loads(LOCK_PATH.read_text())["libosmocore"]
    archive = UPSTREAM / f"libosmocore-{lock['commit']}.tar.gz"
    archive.parent.mkdir(parents=True, exist_ok=True)
    if not archive.exists():
        with tempfile.TemporaryDirectory(dir=UPSTREAM) as tmp:
            partial = Path(tmp) / archive.name
            urllib.request.urlretrieve(lock["url"], partial)
            verify_checksum(partial, lock["sha256"])
            try:
                partial.replace(archive)
            except PermissionError:
                # Windows may hold a concurrently installed archive open for reading.
                if not archive.is_file():
                    raise
    verify_checksum(archive, lock["sha256"])
    source = UPSTREAM / "source"
    extract_source(archive, source)
    return source


def run(command: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> None:
    print("+ " + " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd, env=env, check=True)


def tool_versions(compiler: str) -> dict[str, str]:
    commands = {"compiler": shlex.split(compiler) + ["--version"],
                "make": ["make", "--version"], "autoconf": ["autoconf", "--version"],
                "automake": ["automake", "--version"], "libtool": ["libtoolize", "--version"]}
    return {name: subprocess.check_output(command, text=True).splitlines()[0]
            for name, command in commands.items()}


def build_variant(source: Path, build_dir: Path, prefix: Path, sanitize: bool) -> None:
    """Build all configured upstream libraries, including gb and vty.

    Explicit sources are used as supplied (including mutations); this function
    makes no pristine-source claim. Only prepare_source verifies canonical input.
    """
    source, build_dir, prefix = source.resolve(), build_dir.resolve(), prefix.resolve()
    build_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    # Upstream git-version-gen probes dirty status even with .tarball-version.
    # Stop it from discovering this study repository above the build tree.
    # Git ignores a ceiling equal to cwd, so include its parent for helpers
    # run directly in the out-of-tree build directory as well.
    env["GIT_CEILING_DIRECTORIES"] = os.pathsep.join((str(build_dir), str(build_dir.parent)))
    env["CC"] = env.get("CC", "gcc")
    env["CFLAGS"] = "-std=gnu11 -g -O1 -fno-omit-frame-pointer"
    env["LDFLAGS"] = ""
    if sanitize:
        env["CFLAGS"] += " -fsanitize=address,undefined -fno-sanitize-recover=all"
        env["LDFLAGS"] = "-fsanitize=address,undefined"
    # Disable leak checking for upstream configure/build helper executables;
    # native regression/replay processes select their own sanitizer options.
    env["ASAN_OPTIONS"] = "detect_leaks=0"
    bootstrap = build_dir / "bootstrap-source"
    configure = [str(bootstrap / "configure"), f"--prefix={prefix}", "--libdir=" + str(prefix / "lib"),
                 "--enable-gb", "--enable-vty", "--disable-doxygen", "--disable-uring",
                 "--disable-pcsc", "--disable-libusb", "--disable-gnutls", "--disable-libmnl",
                 "--disable-libsctp", "--disable-systemd-logging", "--disable-sctp-tests",
                 "--disable-uring-tests"]
    metadata = {"source": str(source), "source_hashes": tree_hashes(source),
                "sanitize": sanitize, "prefix": str(prefix), "configure": configure,
                "environment": {key: env.get(key, "") for key in ("CC", "CFLAGS", "CPPFLAGS", "LDFLAGS", "LIBS", "GIT_CEILING_DIRECTORIES")},
                "tool_versions": tool_versions(env["CC"])}
    stamp = build_dir / "study-source.json"
    if stamp.exists() and json.loads(stamp.read_text()) != metadata:
        raise ValueError(f"source or configuration changed; use a fresh build directory: {build_dir}")
    if bootstrap.exists():
        compiled_hashes = tree_hashes(bootstrap)
        if any(compiled_hashes.get(name) != digest for name, digest in metadata["source_hashes"].items()
               if name != ".tarball-version"):
            raise ValueError(f"bootstrap source was modified: {bootstrap}")
    else:
        shutil.copytree(source, bootstrap)
        # GitHub snapshots omit release tarball metadata. Generate it only in
        # the private bootstrap copy, so git-version-gen never reads our repo.
        version = json.loads(LOCK_PATH.read_text())["libosmocore"]["version"]
        (bootstrap / ".tarball-version").write_text(version + "\n")
    stamp.write_text(json.dumps(metadata, indent=2) + "\n")
    if not (bootstrap / "configure").exists():
        run(["autoreconf", "-fi"], cwd=bootstrap, env=env)
    if not (build_dir / "Makefile").exists():
        run(configure, cwd=build_dir, env=env)
    run(["make", f"-j{min(os.cpu_count() or 1, 8)}"], cwd=build_dir, env=env)
    run(["make", "install"], cwd=build_dir, env=env)
    metadata["installed_hashes"] = tree_hashes(prefix) if prefix.exists() else {}
    metadata["generated_headers"] = {str(path.relative_to(build_dir)): hashlib.sha256(path.read_bytes()).hexdigest()
                                     for path in (build_dir / "config.h", build_dir / "include/osmocom/core/bit16gen.h",
                                                  build_dir / "include/osmocom/core/bit32gen.h",
                                                  build_dir / "include/osmocom/core/bit64gen.h") if path.exists()}
    (build_dir / "study-build.json").write_text(json.dumps(metadata, indent=2) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=("fetch", "normal", "sanitize", "all"), default="all", nargs="?")
    args = parser.parse_args()
    source = prepare_source()
    for variant in ("normal", "sanitize"):
        if args.variant in (variant, "all"):
            build_variant(source, UPSTREAM / variant, UPSTREAM / f"prefix-{variant}", variant == "sanitize")


if __name__ == "__main__":
    main()
