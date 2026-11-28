# Osmocom TLV Parser Verification with CBMC

ECE1724H final project: **Memory Safety and Format Conformance: A CBMC
Study of Multi-Record Binary Parsing**.

The main subject is the existing libosmocore 1.14.2 TLV parser, pinned to
commit `73fed749b1e0ccb8f55226adab0f023561e51ed3`. The study checks the original
single-record and sequence APIs against independent encoding rules, using both
uniform TLV8 and Osmocom's real NS IPv4 configuration. The small self-authored
TLV8 parser remains an independently runnable baseline.

## Interactive local demo

Open [demo/index.html](demo/index.html) directly in a browser; it works offline
without installation. Alternatively, run `make demo` and visit
`http://127.0.0.1:8080` (`make demo DEMO_PORT=8081` changes the port).

The page visualizes TLV8 and NS IPv4 records, single-record versus sequence
behavior, truncation, and per-tag K=1/2 retention. Its JavaScript teaching model
explains the format contract; it does not execute the upstream C library or
CBMC. The independent experiment section contains 12 source-attributed snapshots
from the [measured report](docs/osmocom-results.md), including unresolved results
and the full matrix totals. It does not measure the editable input. No external
scripts, fonts, or network requests are needed. `make test-demo` runs the model's
contract tests using Node.js, which is optional for the existing C/Python checks.

## Run the checks

Docker is the only host dependency for the containerized upstream study. The pinned Ubuntu
24.04 ARM64 image installs CBMC 6.11.0 and the upstream build tools. On Apple
Silicon it runs natively. Initial execution downloads the verified toolchain and
complete upstream source, then builds ordinary and ASan/UBSan library prefixes:

```sh
make check
```

`make check` runs native regressions, Python tooling tests, and bounded proof
smoke checks. `make evaluate` runs the original parser's proof, coverage, and
assumption matrix. Each CBMC configuration has a 120-second limit; override it
with `make evaluate TIMEOUT=240`. A timeout is reported as **unresolved** and
causes the evaluation command to exit nonzero. The remaining configurations are
still attempted. A formal counterexample must be replayed and classified
against the chosen contract before treating it as an upstream defect.

Containers have a 4 GiB memory limit with no additional swap; override it with
`MEMORY=8g` when reproducing a larger-resource experiment. Process termination
or incomplete output remains unresolved, and the actual limit is recorded.

```sh
make image                      # Build the pinned ARM64 toolchain image
make evaluate                   # Original-parser measured study
make evaluate-week2             # Single-record TLV255 boundary: 8 GiB, 600 seconds per job
make evaluate-week3             # Sequence study: 8 GiB, 600 seconds per job
make reproduce-week4-sequence   # NS IPv4 sequence, K=1, N<=8: proof, coverage and assumptions
make replay CASE=path/to/case.json
```

`make evaluate-week2` checks one TLV8 record whose length byte is 255. It runs
proof, coverage and assumption checks on the complete 257-byte record and the
256-byte truncation together. A resource-limited check can retry those two
input lengths separately. Both runs keep the tag and payload bytes arbitrary.
The runner writes its measurements to a new directory under `results/week2/`.

The [Week 3 plan](docs/week3-plan.md) adds a separate sequence study. It compares
the original verification settings with formula slicing and array-representation
settings, then partitions unresolved domains by exact input length and queried
occurrence slot. Every partition retains arbitrary input bytes and query tags.
All required lengths and slots must pass before the combined domain is proven.
Empty NULL and non-NULL objects are separate partitions. The study starts with
N=8 and aims for N=16; a smaller proven prefix is reported explicitly.

`make evaluate-week3 WEEK3_MAX_BOUND=6` limits expansion to N=6 while retaining
the N=8 strategy pilots. `WEEK3_TIMEOUT` changes the per-job budget from
600 seconds; proof and its static property census share this budget. Week 3 runs
serially with an 8 GiB cgroup limit and no additional swap. Its manifest, progress, raw output and metadata are stored in a new ignored
`results/week3/` directory. An unresolved result causes a nonzero exit status;
a formal failure stops the study for investigation and ordinary replay. The
existing `make check` and `make evaluate` defaults stay at 4 GiB/120 seconds.

The host checkout is mounted read-only in the container, except for ignored
`build/` and `results/` directories. Source archives and installed libraries stay
under `build/upstream/`; no host package manager or system library installation
is needed. Native tests link the corresponding real ordinary or sanitized
library. CBMC reads the full original source files and generated headers;
native shared objects are not substitutes for source verification.

The original macOS baseline remains available with Clang, Python 3.10+, Make and
CBMC installed on the host:

```sh
make check-baseline
```

To run the native parser contract tests with Python 3.10+ and a C compiler, use
`make test-defect-detection`. It builds the pinned parser on the host and
records the controls, fixture counts and guard-page results for that run.
See [Native defect-detection tests](docs/defect-detection-evaluation.md).

`make clean` removes build products and dependency caches, while preserving
experimental results. The image can be reused after cleaning.

## Contracts and evidence

- [Encoding rules, reference model, CBMC assertions and measured bounds](docs/encoding-proof-map.md)
- [NS TvLV short/long equivalence for every payload of length 0–127](docs/tvlv-equivalence.md)
- [128-byte NS TvLV followed by TV, at exact fit and one byte short](docs/tvlv128-boundary.md)
- [NS IPv4 K=1 proof, coverage and assumption checks for every input through 14 bytes](docs/ns14-followup.md)
- [TLV8 K=2 follow-up covering all checks through nine bytes](docs/tlv8-k2-coverage-followup.md)
- [Week 4 reproduction of the TLV255 boundary and NS IPv4 sequence results](docs/week4-reproduction.md)
- [Week 3 sequence verification results and limits](docs/week3-summary.md)
- [Week 2 single-record results and the TLV255 boundary](docs/week2-summary.md)
- [Measured original-parser results and unresolved limits](docs/osmocom-results.md)
- [Upstream encoding, API contracts, and verification scope](docs/upstream-contract.md)
- [Implementation plan and acceptance](docs/implementation-plan.md)
- [Week 1 baseline format and independent reference relation](docs/format.md)
- [Historical Week 1 results and limits](docs/week1-summary.md)

To audit the bundled NS IPv4 K=1 results from a full clone, run
`python3 scripts/audit_ns14.py check` with Python 3.10+. It reads the raw CBMC
reports offline and verifies them against the recorded revision and checksums.

The main profiles cover ordinary TLV8 and the real NS IPv4 table's TvLV, TV,
and fixed-size encodings. Sequence output is a zero-copy table indexed by tag:
the first K occurrences are retained, further occurrences are parsed and dropped,
and the successful return value counts all records. Initial LV prefixes, IPv6
fallback, networking, and full protocol-state verification are outside scope.

Small-input experiments leave every existing byte unconstrained. Large length
boundaries are separate directed experiments with their assumptions recorded.
Proof and coverage run separately. The baseline and upstream proof runners
require the solver's results to cover the independently generated static
property list and the applicable parser contracts. Assumption checks require
both a before-goal and an after-goal for each expected source location in
the selected configuration.
For configurations with a recorded CBMC 6.11.0 loop inventory, the runner
also requires each expected post-unrolling property ID. Missing IDs produce
an unresolved verdict. In `required_unwind_properties`, an empty list means
the recorded run needed no dynamic unwinding assertions. A `null` value means
the configuration has no recorded inventory.
Results record source hashes, upstream revision, model, bounds, tool versions,
commands, runtime, CPU use, and peak memory in unique run directories. Linux
measurements and the historical macOS measurements are reported separately.

The replay script also supports `--extract` for a recorded failed CBMC trace,
with `--property`, `--target`, `--profile`, and `--output` selecting its case.
Run `python3 scripts/replay_counterexample.py --help` for the complete interface;
host-side JSON extraction requires Python 3.10+. Replaying the resulting ordinary
case through `make replay` uses the actual sanitized library in the container.
The native driver must exit successfully and print a single `MATCH` to stdout
for the replay to pass.

## Upstream source and licensing

The complete [libosmocore source](https://github.com/osmocom/libosmocore/tree/73fed749b1e0ccb8f55226adab0f023561e51ed3)
is fetched by its locked commit and archive SHA-256. Original copyright notices
and `COPYING` remain intact in source and build copies. Parser and NS source
carry GPL-2.0-or-later terms; linked study programs must be distributed under
compatible terms. The native controls exercise the unmodified upstream parser
and test how the reference checks respond to deliberately altered observations.
