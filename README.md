# TLV8 Parser Verification with CBMC

ECE1724H final project: **Memory Safety and Format Conformance: A CBMC
Study of Multi-Record Binary Parsing**.

The project studies a small C11 parser for a project-defined, flat TLV8
format: one type byte, one payload-length byte, then that many payload
bytes. Decoded records refer to the input by offset without copying values.

## Week 1: November 2–8, 2026

Establish the format and API contracts, implement a minimal single-record
baseline, and build a reproducible basic CBMC harness. Later milestones
expand single-record verification, study record sequences and seeded faults,
and prepare the evaluation and final presentation.

Source, specifications, tests, and build configuration are tracked in Git.
Generated executables and raw experimental logs are ignored.

## Run the checks

The baseline targets Apple Silicon macOS with Clang, Make, Python 3.10 or
newer, and CBMC. Install CBMC with Homebrew if needed:

```sh
brew install cbmc
make check
```

The Makefile also exposes individual checks:

```sh
make test                 # Native regressions, then AddressSanitizer + UBSan
make test-runner          # Experiment-verdict regression tests
make verify-smoke         # Assertions and loop completion, bounds 8 and 16
make cover-smoke          # All explicit reachability goals, bounds 8 and 16
make check-assumptions    # Before/after assumption reachability, bounds 8 and 16
```

The runner fixes the analysis model to `arm64`/`macos`, C11, and loop
unwinding 17. Proof and coverage run separately: the proof requires all
properties and unwinding assertions to pass; the coverage checks require
every reported goal to be reachable, even if CBMC itself exits zero.
The assumption run uses `--no-built-in-assertions` to select only its four
before/after assumption goals. Library assertions remain enabled and checked
in the separate proof run.

Raw JSON output, stderr, exact commands, source hashes, tool versions, and
per-process wall/CPU/peak-memory measurements are saved under
`results/week1/`. A timeout is unresolved and causes the check to fail.
The default per-run limit is 60 seconds; override tools or the limit with
`make check CC=clang PYTHON=python3 CBMC=cbmc TIMEOUT=120`.

`make clean` removes build products while preserving experiment logs.
The runner uses Python's Unix process/resource interfaces; other hosts
need an explicit port rather than silently changing the baseline model.

## Read the study

- [Format, API contract, and independent reference relation](docs/format.md)
- [Approved first-week plan and remaining schedule](docs/week1-plan.md)
- [First-week results and limits](docs/week1-summary.md)

The public API is in `include/tlv.h`, the parser in `src/tlv.c`, native
regressions in `tests/test_tlv.c`, and CBMC obligations in
`verification/harness.c`. The format is project-defined; the native maximum
payload test and the small CBMC bounds are separate kinds of evidence.
