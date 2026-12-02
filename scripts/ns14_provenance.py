"""Check portable NS14 inputs against the pinned build and the collector's Git tree."""
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess


ARCHIVE_SHA256 = "55d815e46a7fcd40c1a130bca9baf355a81ccd537362498dd00a119893f0c7aa"
UPSTREAM_REVISION = "73fed749b1e0ccb8f55226adab0f023561e51ed3"

# SHA-256 over sorted, compact JSON {repository-relative path: hex SHA-256}.
# The first inventory was derived from the checksum-verified upstream tarball:
# the two C units and every .h under include/ or src/. The second was measured
# from config.h and every normal/include/**/*.h in the pinned ARM64 build.
# Both inventories were compared with all 232 external entries in the clean
# 9938e49 collection (independent run 20261128T003617-4c2fd58f29).
EXTERNAL_INVENTORIES = {
    "build/upstream/source/": (221, "a09ab961fb6d8cbcb7c0570d82073554d720f4189eea9d23f48700193f6a2f00"),
    "build/upstream/normal/": (11, "a96f911dd86f4bfd05c3cbe66847e16d1e850adfb22e69231118fb21513ff3d1"),
}
PROJECT_INPUTS = (
    "config/upstream.lock.json", "src/upstream_config.c", "verification/reference.c",
    "verification/upstream_harness.c", "include/study.h", "include/reference.h",
)


def inventory_digest(entries: dict) -> str:
    encoded = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(root), *args],
                                   stderr=subprocess.PIPE)


def collector_tool_hashes(repo: Path, revision: str) -> dict:
    """Hash the collector and its local Python imports under their names at collection time."""
    scripts = set(git(repo, "ls-tree", "--name-only", f"{revision}:scripts").decode().splitlines())
    pending = {"audit_ns14.py"}
    hashes = {}
    while pending:
        name = pending.pop()
        code = git(repo, "cat-file", "blob", f"{revision}:scripts/{name}")
        hashes[name] = hashlib.sha256(code).hexdigest()
        for node in ast.walk(ast.parse(code)):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules = [node.module]
            else:
                continue
            pending.update(module + ".py" for module in modules
                           if module + ".py" in scripts and module + ".py" not in hashes)
    return hashes


def verify_provenance(index: dict, repo: Path) -> str:
    """Validate the collector's inputs even in a checkout with no build cache.

    Returns the harness digest from the collector commit. Git paths come from
    the project input list or the committed collector, independently of the index.
    """
    schema = index.get("schema")
    if type(schema) is not int or schema not in (1, 2):
        raise ValueError("Unsupported NS14 index schema")
    revision = index.get("git_head")
    if (index.get("git_dirty") is not False or not isinstance(revision, str)
            or not re.fullmatch("[0-9a-f]{40}", revision)):
        raise ValueError("NS14 evidence must name a clean, full Git commit")
    try:
        if git(repo, "cat-file", "-t", revision).strip() != b"commit":
            raise ValueError("NS14 collector revision must be a commit object")
        git(repo, "merge-base", "--is-ancestor", revision, "HEAD")
        sources = {path: git(repo, "cat-file", "blob", f"{revision}:{path}") for path in PROJECT_INPUTS}
        tools = collector_tool_hashes(repo, revision)
    except subprocess.CalledProcessError as error:
        raise ValueError(f"Missing or unrelated NS14 collector commit/files: {revision}") from error

    lock = json.loads(sources["config/upstream.lock.json"])["libosmocore"]
    if (lock["sha256"] != ARCHIVE_SHA256 or lock["commit"] != UPSTREAM_REVISION
            or index.get("upstream") != UPSTREAM_REVISION):
        raise ValueError("Unexpected NS14 upstream archive or revision")
    if schema == 1:
        tools_match = index.get("tool_sha256") == tools and "tool_inventory_sha256" not in index
    else:
        tools_match = index.get("tool_inventory_sha256") == inventory_digest(tools) and "tool_sha256" not in index
    if not tools_match:
        raise ValueError("Collector tool inventory differs from the recorded Git commit")

    hashes = index.get("source_hashes")
    if not isinstance(hashes, dict):
        raise ValueError("Missing NS14 source inventory")
    project = {path: hashlib.sha256(content).hexdigest() for path, content in sources.items()}
    if {key: value for key, value in hashes.items() if not key.startswith(tuple(EXTERNAL_INVENTORIES))} != project:
        raise ValueError("Project source inventory differs from the recorded Git commit")
    for prefix, (size, independent_digest) in EXTERNAL_INVENTORIES.items():
        entries = {path: value for path, value in hashes.items() if path.startswith(prefix)}
        if len(entries) != size or inventory_digest(entries) != independent_digest:
            raise ValueError(f"Incomplete or different NS14 input inventory under {prefix}")
    return project["verification/upstream_harness.c"]
