# Memory Safety and Format Conformance in Osmocom TLV Parsing

This project uses the C Bounded Model Checker (CBMC) to verify the
type-length-value (TLV) parser in libosmocore 1.14.2. A small C11 parser
provides a baseline for uniform TLV8. For Osmocom's TLV8 and NS IPv4
profiles, an independent model predicts each record's payload length and
position from the input bytes. The harness checks those predictions against
the original C parser, including the record count and retained values when
tags repeat. The verification study collects the methods, measured bounds
and reproduction commands. [Verification study](docs/verification-study.md) · [Final project report (PDF)](docs/final-project-report.pdf)

## What the proofs establish

On success, `tlv_parse_one` returns the number of bytes consumed by one record
and may leave a suffix for the caller. A successful sequence call to `tlv_parse2`
returns the total number of records and retains the first *K* occurrences of
each tag. Later occurrences still count. The harness checks error returns, decoded fields,
retained pointers, input preservation, and memory and arithmetic safety on the
selected paths. The study covers record decoding with caller-supplied storage
and both initial LV prefixes disabled. [API contract and assumptions](docs/upstream-contract.md) · [Encoding rules and proof obligations](docs/encoding-proof-map.md)

The single-record proofs cover every input of 0–16 bytes in both profiles. For
arbitrary sequences, the table gives the largest measured input length for which
proof, coverage and assumption checks are all complete. Each entry includes
every shorter length. The four sequence domains through 16 bytes remain
unresolved. [Sequence results and supporting measurements](docs/verification-study.md#sequence-results)

| Sequence profile | *K* = 1 | *K* = 2 |
| --- | ---: | ---: |
| TLV8 | 11 bytes | 9 bytes |
| NS IPv4 | 14 bytes | 7 bytes |

Directed proofs check one-byte-short and exact-fit TLV8 records with 255-byte
payloads, NS variable-length records (TvLV) around the 127/128-byte length-field
transition, and a 128-byte TvLV followed by a TV record. A separate paired proof
checks that short and long TvLV encodings of the same payload agree for every
length from 0 to 127. [TLV255 results](docs/verification-study.md#tlv255-results) · [TvLV and TV boundary](docs/tvlv128-boundary.md) · [Short/long equivalence](docs/tvlv-equivalence.md)

## Run the checks

The main checks require Make and a Docker installation that can run Linux ARM64
containers. Run this command from the repository root.

```sh
make check
```

The first run downloads the pinned Ubuntu 24.04 base image, CBMC 6.11.0 and the
upstream source, then builds ordinary and ASan/UBSan libraries. The target runs
native regressions, Python tests, and three bounded proofs. Docker mounts the
checkout read-only except for `build/` and `results/`. `make clean` removes the
build cache and keeps experimental results. [Toolchain and source pins](config/upstream.lock.json)

| Command | Experiment |
| --- | --- |
| `make image` | Build the Linux ARM64 toolchain image. |
| `make evaluate-seeded-duplicates` | Check two edits to duplicate-tag handling with CBMC and replay each witness against the original and edited parsers. |
| `make verify-cross-capacity` | Compare one and two retained slots on the same three-record TLV8 input. [Input layout, results and offline audit](docs/cross-capacity.md) |
| `make evaluate` | Run proof, coverage and assumption checks for the 63-configuration parser matrix. |
| `make evaluate-tlv255` | Check the complete 257-byte TLV255 record and its 256-byte truncation. |
| `make evaluate-sequences` | Verify arbitrary sequences across both profiles and capacities, partitioning by length and queried slot if needed. |
| `make reproduce-ns-sequence` | Reproduce the NS IPv4 sequence run at *K* = 1 through eight bytes. |
| `make test-tvlv-equivalence` and `make verify-tvlv-equivalence` | Run the native paired-encoding sweep and the CBMC equivalence proofs. |
| `make replay CASE=tests/cases/tlv8-tag252.json` | Run a concrete regression fixture against the sanitized upstream library. |

The default matrix uses a 4 GiB memory cap, zero additional swap and 120 seconds
per configuration. For a different budget, use `make evaluate MEMORY=8g TIMEOUT=240`.
The TLV255 and arbitrary-sequence studies default to 8 GiB and 600 seconds per job.
`SEQUENCE_MEMORY`, `SEQUENCE_TIMEOUT` and `SEQUENCE_MAX_BOUND` configure the sequence study.
For example, `make evaluate-sequences SEQUENCE_MAX_BOUND=6` requests verification through six bytes
after the eight-byte strategy comparisons. A timeout leaves the outcome unresolved
and makes the evaluation command exit nonzero. [Matrix results](docs/osmocom-results.md) · [Reproduction details](docs/verification-study.md#reproduction)

The host-side command `make test-defect-detection` requires Python 3.10+ and
a C compiler. It exercises the pinned parser with native tests, including guard
pages, comparison with the reference model and 15 negative controls that alter an
observation after parsing. The self-authored C11 TLV8 baseline runs separately
with `make check-baseline` on macOS with Clang, Python 3.10+ and CBMC installed.
[Native tests](docs/defect-detection-evaluation.md) · [Baseline results](docs/verification-study.md#baseline-results)

## Audit the evidence

A full Git clone, Git and Python 3.10+ suffice to check the bundled NS IPv4
*K* = 1 measurement offline.

```sh
python3 scripts/audit_ns14.py check
```

The audit checks the input provenance, digests and 64 raw reports. The 16
partitions cover every positive input length through 14 and both representations
of empty input. Together they reach all 15 coverage goals. Exactly 14 bytes
reaches 13 of them because the two empty-input goals require length zero.
[Evidence archive and reproduction instructions](docs/ns-ipv4-sequence-bounds.md)

The NS14 recorder captures user and system CPU time in seconds and peak
resident memory in bytes for each job, alongside elapsed wall time.

CBMC proof runs check the static property list, applicable output contracts and
recorded loop-unwinding properties. Coverage and assumption reachability run
separately. Experiments write commands, versions, input hashes and measurements
under `results/`. Use `python3 scripts/replay_counterexample.py --help` for trace
extraction options. [Verification harness](verification/upstream_harness.c) · [Independent reference model](verification/reference.c)

## Explore the decoder

Open the offline demo to edit input bytes, compare single-record and sequence
behavior, and inspect which occurrences fit in one or two slots. The interactive
decoder uses a JavaScript model. The evidence panel displays 12 selected
measurements from the 63-job CBMC matrix, with the input bounds, verdict,
runtime, memory use and source for each job. To serve the demo locally, run
`make demo` and open `http://127.0.0.1:8080`. `DEMO_PORT` selects another port,
and `make test-demo` runs the model tests with Node.js. [Open TLV Lab](demo/index.html) · [Parser explorer guide](docs/parser-explorer.md) · [Recorded matrix](docs/osmocom-results.md)

## Upstream source and license

The build verifies the upstream archive by SHA-256 and uses libosmocore commit
`73fed749b1e0ccb8f55226adab0f023561e51ed3`. Source and build copies retain the
original copyright notices and `COPYING`. The parser and NS source carry
GPL-2.0-or-later terms. Linked study programs must be distributed under
compatible terms. [Pinned upstream tree](https://github.com/osmocom/libosmocore/tree/73fed749b1e0ccb8f55226adab0f023561e51ed3)
