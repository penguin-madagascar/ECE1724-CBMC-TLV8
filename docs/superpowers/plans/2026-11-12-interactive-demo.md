# Interactive TLV Demo Implementation Plan

> **For agentic workers:** Execute the independent model and evidence tasks in parallel; integrate and review the browser page in this session.

**Goal:** Deliver a simple offline single-page explanation of TLV parsing and the project's recorded verification results.

**Architecture:** A dependency-free static page uses a pure JavaScript teaching model and a curated snapshot of reviewed experiment summaries. The browser never claims to execute the upstream C library or CBMC.

**Tech Stack:** HTML, CSS, browser JavaScript, Node's built-in test runner.

## Global Constraints

- Work on `main`; make small verified commits; do not push.
- Preserve the upstream parser and existing verification workflow.
- Keep all new text LF-terminated and use no external assets or runtime dependencies.
- Follow `docs/upstream-contract.md`; distinguish single-record bytes from sequence record counts.
- Label unresolved results and bounded/directed scope explicitly.

## Task 1: Independently testable teaching model

Files: `demo/parser.js`, `tests/test_demo.cjs`.

- [x] Write and run failing tests for empty inputs, suffixes, duplicate retention, truncation after full capacity, NS encodings, and hex validation.
- [x] Export `TlvDemo.parseHex(text)` and `TlvDemo.parse(bytes, {profile, mode, capacity})` for browser and Node use.
- [x] Run `node --test tests/test_demo.cjs`; review and commit the complete model.

## Task 2: Browser page and measured evidence

Files: `demo/index.html`, `demo/styles.css`, `demo/app.js`, `demo/evidence.js`, `README.md`, `Makefile`.

- [x] Copy a small source-attributed selection of the reviewed report's actual runs into `TlvEvidence.runs`.
- [x] Render editable hex, presets, record selection, byte roles, retention slots, and model errors.
- [x] Render filterable proof/coverage/assumption results with runtime, memory, and per-run provenance.
- [x] Provide offline opening and a loopback-only `make demo` server without changing existing check dependencies.
- [x] Check browser interactions and responsive layout, then run existing tooling tests and LF checks.
- [x] Review and commit the finished page and usage documentation.

## Verification

Model contract checks: `node --test tests/test_demo.cjs`.
Existing tooling checks: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_*.py'`.
Browser checks: normal/empty/malformed input, K=1/2, truncation, NS presets, result filters, evidence details, desktop and narrow layout.

Verified: 25 model tests and 44 existing Python tests; all 12 snapshots match
their original summary fields, and complete matrix totals match all 63 runs.
Browser interactions, JSON download, and layouts at 320/768/1024/1440 px pass;
no warning/error console messages were recorded. Static inspection confirms
all page assets are local and no network APIs are used. The preview browser's
URL policy blocks `file:` navigation, so direct file-mode execution was not
browser-tested; HTTP preview uses the same static files.
