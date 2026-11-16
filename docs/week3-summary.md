# Week 3 sequence verification results

Measured November 16, 2026. The approved implementation, regression checks and
serial experiment are complete. The requested N<=16 domains remain unresolved
within the budget; no formal assertion failure was observed. The table separates
proven behavior from the smaller bounds with complete evidence for every check.

## Measured domains

A proof bound includes every length from zero through N, every query slot j<K,
both empty pointer kinds and every query tag. A fully checked bound additionally
requires complete coverage censuses, union coverage of every in-bound named
goal, and complete assumption evidence. Bounds use either one complete full
configuration or the complete exact-length/slot family.

| Profile | K | Full N=8 | Full N=16 | Proof N | Coverage N | Assumptions N | All checks N |
|---|---:|---|---|---:|---:|---:|---:|
| TLV8 | 1 | Passed | Timeout | 11 | 11 | 11 | 11 |
| TLV8 | 2 | Timeout | Not attempted | 9 | 7 | 9 | 7 |
| NS IPv4 | 1 | Passed | Timeout | 13 | 13 | 13 | 13 |
| NS IPv4 | 2 | Timeout | Not attempted | 7 | 7 | 7 | 7 |

Full N=8/N=16 columns are proof outcomes. Numeric columns give complete prefix
bounds for each check; coverage requires both complete censuses and all in-bound
named goals. The first unresolved exact proof leaves were L=12/slot=0,
L=10/slot=0, L=14/slot=0 and L=8/slot=0, respectively. Each exhausted its
nominal 600-second budget; higher leaves and any remaining slot at that length
were not attempted.

TLV8 K=1 has all 13 named goals and complete censuses at N=11. Its partition
prefix contains 13 required leaves per mode. TLV8 K=2 has all 14 named goals
reached at N=9, but the L=8/slot=0 coverage job timed out before producing a
complete census; the official N=9 coverage result remains unresolved. Its 22
proof leaves and 22 assumption checks passed. Independently restricting the
existing evidence to the 18 leaves through N=7 establishes the smaller fully
checked bound without new CBMC runs or changes to the suite-generated `summary.json`.

NS IPv4 K=1 has complete evidence through N=13 across 15 leaves per mode and all
15 named goals. NS IPv4 K=2 has complete evidence through N=7 across 18 leaves
per mode and all 16 goals. Both K=1 full N=8 configurations independently passed
proof, coverage and assumption checks. All reported coverage bounds include the
dropping goal; no named goal is outside these final bounds.

## Job counts and resources

The 1,392-entry expected manifest records 221 unique attempted jobs, 1,171 not
attempted and none left running. A reused pilot counts once. Higher lengths,
remaining slots after a timed-out leaf, unselected strategies and skipped full
domains remain explicitly not attempted.

| Mode | Jobs | Complete evidence | Unresolved | Wall s | User CPU s | System CPU s | Peak RSS MiB |
|---|---:|---|---:|---:|---:|---:|---:|
| Proof | 81 | 70 passed | 11 | 16822.3141 | 16769.8102 | 41.3648 | 1938.9 |
| Coverage | 70 | 69 complete censuses | 1 | 11530.9753 | 11500.0270 | 25.3019 | 1477.4 |
| Assumptions | 70 | 70 passed | 0 | 90.3001 | 82.2925 | 5.5574 | 60.1 |

All 12 unresolved jobs timed out. No proof or assumption check failed. Coverage
has 67 generic `failed` job labels for unreachable goals within individual
leaves, two `passed` full-domain jobs and one timeout. These labels are not
parser safety failures. The successful proof records and static property
manifests, coverage unions, assumption pairs, source hashes and exact leaf sets
passed an independent raw-output audit. All cgroup memory-event counters,
including `oom` and `oom_kill`, were zero at both start and end.

The experiment command returned Make exit status 2 because the requested domains
remain unresolved. This is separate from the passing regression checks below.

## Strategy pilots

| Strategy | TLV8 N=8/K=2 | Wall seconds | Peak MiB | NS IPv4 pilot |
|---|---|---:|---:|---|
| default | Timeout | 600.0409 | 1810.1 | Not attempted |
| slice | Timeout | 600.0313 | 1538.0 | Not attempted |
| fields256 | Timeout | 600.0289 | 1675.0 | Not attempted |
| arrays | Timeout | 600.0201 | 1683.2 | Not attempted |

Each NS pilot was skipped after its strategy's TLV8 pilot remained unresolved.
The slice N=8/K=2 result was reused rather than rerun during domain expansion.

## Method and scope

The selected sequence APIs are studied in the complete, unchanged libosmocore
1.14.2 checkout at commit `73fed749b1e0ccb8f55226adab0f023561e51ed3`. CBMC uses
the Linux/ARM64 model and parses the original parser, upstream headers and
generated configuration headers, including the original 256-tag structures and
constructors. The selected sequence calls use TLV8 or the original NS IPv4
table, capacity K=1 or K=2, and both initial LV tags zero. Every present input
byte and the queried tag remain arbitrary. Non-NULL inputs are assumed
successfully allocated and contain exactly their logical length; output contains
exactly K table objects. An independent oracle computes expectations from
immutable pre-call bytes. Successful calls check retained fields, absence, exact
value offsets and total record counts, including occurrences parsed after their
tag's slots fill. NULL with positive length is outside the call domain; empty
NULL behavior is limited to the selected paths. Failure outputs are unspecified;
return values, safety and input preservation remain checked on every path.

The strategy order is `default`, `slice` (`--slice-formula`), `fields256`
(`--slice-formula --max-field-sensitivity-array-size 256`), then `arrays`
(`--slice-formula --no-array-field-sensitivity`). Each attempted N=8/K=2 TLV8
pilot timed out, so its NS pilot was skipped. Formula slicing was selected by
the approved fallback rule, not because measurements established it as the best
strategy. The suite attempts N=8, then N=16 if N=8 passes; an unresolved full
domain triggers exhaustive exact-length, query-slot and empty NULL/non-NULL
partitions. A reported prefix requires every expected leaf through its bound
with matching provenance. Expansion stops at the first nonpassing leaf for that
profile and capacity.

## Evidence requirements

Proofs retain all safety, contract and unwinding assertions, including settings
for loops that terminate statically. A successful upstream proof must include
all static property IDs from a separate census using the same arguments plus
`--show-properties`. Missing or incomplete evidence cannot establish a proof.
Coverage and assumption reachability run separately from proof. Named goals
check reachability, not exhaustive branch or path coverage. Coverage is the
union of satisfied named goals across all required leaves; a generic `failed`
coverage label can denote an unreachable goal in one leaf, rather than a failed
safety assertion. Goals outside a bound are identified separately, including K=2
third-record dropping below N=6. Assumption validation checks every before and after goal pair. An explicit zero-goal census is accepted only for an empty NULL leaf
with a fixed query slot; absent evidence is never substituted for it.

## Budget and provenance

The environment is Ubuntu 24.04 ARM64 with CBMC 6.11.0, GCC 13.3.0 and Python
3.12.3. Jobs run serially with an 8 GiB cgroup cap, no additional swap, and a
600-second budget per job. Proof and static property census share that time
budget. The measured run is `results/week3/20261116T093757-6d9413d9c7`, started
from clean code HEAD `0c6555b86464bb57da3249ebb09d319cf7dca7cd`. Recorded memory
is 8,589,934,592 bytes for the cgroup cap, 8,218,316,800 bytes for physical VM
memory, and a zero-byte swap limit. The cgroup cap is not reserved physical RAM.
The actual image is
`sha256:e8060ebe11accf936ebec00b3afa9e223b501bec15b176b5f122be2dea097810`.
Package versions are in `results/week3-environment/packages.tsv`; provenance
also records 238 source/header hashes and three tool hashes. APT dependencies
are not pinned, so rebuilding the environment is not fully hermetic.

## Validation and reproduction

The final container check passed 72 Python tests, 267 baseline fixtures in each
ordinary and sanitized executable, and 871 upstream/reference fixtures and
sequence prefixes in each ordinary and sanitized executable. Four replay
fixtures matched. CBMC smoke proofs passed 502 properties for each single-record
profile and 743 for the directed duplicate sequence case. The historical
prototype's host baseline check separately passed N=8 and N=16 proofs with 94
properties each, coverage with nine satisfied goals each, and assumption checks
with four satisfied goals each. These checks validate the infrastructure and
regressions; the measured Week 3 domain rows provide the sequence proof
frontier.

Run `make check` for regressions and smoke proofs, then `make evaluate-week3`
for the separate sequence study. `make evaluate-week3 WEEK3_MAX_BOUND=6` limits
target-domain and partition expansion to N=6 but still runs N=8 strategy pilots.
Raw manifests, commands, output and resource measurements are retained under
ignored `results/`. Each timing is one observation of full verification cost,
including the property census where applicable, rather than a native parser
benchmark. Claims depend on the recorded source, OS model, input bounds and
selected configuration; they exclude full NS receive behavior and
artificial-defect experiments or detection rates, initial LV parsing, IPv6
retry, SINGLE_TV/GAN encodings and nested or full protocol-state validation.
Timeout and resource termination are unresolved verification outcomes, not
evidence of a parser defect.
