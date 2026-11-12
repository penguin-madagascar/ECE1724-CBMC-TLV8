# Original Osmocom parser: implementation and bounded evaluation

Measured on November 12, 2026. This iteration implements the existing-parser
route and evaluates the unmodified upstream parser. Artificial-defect
experiments are deferred; no defect-detection-rate result is claimed.

## Measured matrix results

| Mode | Configurations | Passed | Failed | Unresolved | Timeouts | SIGKILL |
|---|---:|---:|---:|---:|---:|---:|
| verify | 21 | 7 | 0 | 14 | 10 | 4 |
| cover | 21 | 7 | 0 | 14 | 10 | 4 |
| assumptions | 21 | 11 | 0 | 10 | 6 | 4 |

All 63 configurations were attempted: **25 passed, 0 failed, 38 unresolved**.
Unresolved outcomes comprise 26 timeouts and 12 non-timeout SIGKILL terminations
near the 4 GiB limit. The container recorded 12 cgroup OOM kills by the final
directed-sequence stage. `make evaluate` exited 2 because unresolved results
propagate through Make; this is distinct from the successful `make check`.

Seven proof configurations completed: both small single-record profiles at
both bounds, directed TvLV127 and TvLV128, and the directed tag-42 duplicate
sequence with K=1. General sequence correctness, K=2 correctness, and the
directed TLV255 proof remain unestablished under these budgets. Successful
coverage rows reached 67 named goals; successful assumption rows reached 76
before/after goals (38 pairs). Reachability results do not establish parser correctness.

## Implementation and source identity

The implementation revision is `f58c5f1387a554900c8697bfe75ce1fd1fc40e3a`.
The measured checkout was clean when the formal matrix started. Subsequent
report-only commits do not change that implementation. The subject is
libosmocore 1.14.2, commit `73fed749b1e0ccb8f55226adab0f023561e51ed3`.

The complete configured upstream library set is built, including Gb and VTY.
All 826 canonical source files match the locked archive, and original files in
both private compilation copies match it. The build retains original copyright
notices and COPYING. Ordinary and ASan/UBSan prefixes each contain nine AArch64
shared libraries. Tests explicitly link the real ordinary or instrumented
libosmogsm/libosmocore libraries. Source, versions, configuration, installed files,
and generated headers are hashed; build artifacts and raw evidence are ignored.
All 63 runs used the same 238 recorded source/header hashes and the same tool
hashes, verified again against the unchanged implementation files after the run.

CBMC reads the complete original parser source and generated headers. A small
configuration unit includes complete original NS source to expose its static
IPv4 definition table. Unreachable functions are removed after parsing; no
source slice, replacement parser, or parser stub is used. The original
constructors and all 256 output tag entries remain present.

## Environment and validation

The selected environment is Ubuntu 24.04 Linux ARM64 in Docker on Apple Silicon,
using CBMC 6.11.0, GCC 13.3.0, Python 3.12.3, and talloc 2.4.2. The Ubuntu base
digest, official CBMC package, and upstream archive are pinned and verified.
APT dependencies are not pinned to a package snapshot: this is source/tool-input
pinning, not a hermetic or bit-identical toolchain. The measured image ID and
full package manifest are retained under `results/environment/`. The measured
image ID is `sha256:39a8833da50427d396e3a6af6969058045415371634c0c685d3ab83c226147e3`.

The default container has 4 GiB memory and no additional swap. CBMC configurations
run serially with a 120-second limit each. Run identifiers inside the container
use UTC. Native builds and image downloads are outside measured CBMC runtimes.
Wall and CPU times and peak child RSS are recorded for each process; Linux RSS
is converted from KiB to bytes. Tables use MiB = 1,048,576 bytes. Each row is one
measurement, not a statistical performance comparison.

These costs include input-object construction, snapshots/preservation checks,
and the independent reference model as well as the parser. They do not isolate
parser execution cost. Unresolved small-sequence proof logs end during SSA
conversion; the observations describe this complete verification setup.

`make check` exited zero with the following outcomes:

| Check | Outcome |
|---|---|
| Baseline native and ASan/UBSan regressions | 267 fixtures each |
| Upstream ordinary and actual ASan/UBSan library regressions | 525 fixtures each, plus duplicate and API parity checks |
| Python build/runner/replay regression tests | 44 passed |
| Ordinary native replay fixtures | Four passed, including empty NULL/non-NULL and the tag-252 regression |
| Single-record TLV8 and NS IPv4, full bytes, N<=8 | 502 emitted CBMC properties passed per profile |
| Directed duplicate sequence, tag/query 42, K=1, N<=8 | 743 emitted CBMC properties passed |

The preserved macOS baseline also passes `make check-baseline`: at each bound
8 and 16, all 94 proof properties, nine explicit cover goals, and four assumption
goals pass. These are separate host measurements, not directly comparable Linux
timings. The historical Week 1 report remains unchanged.

## Claims and limits

The profiles and assumptions are specified in the [upstream contract](upstream-contract.md),
with [source/tool input pins](../config/upstream.lock.json). Small
full-domain experiments leave every present byte unrestricted; declared lengths
are not assumed to fit. Large TLV255/TvLV127/TvLV128 cases are directed and retain
their explicit header and input-length constraints. The duplicate smoke fixes
encoded and queried tag 42, so it is not an unrestricted sequence proof or a
claim about capacity two.

Successful single-record returns are compared with exact consumed size, tag,
length, and value offset. Successful sequences are compared with total record
count and retained per-tag occurrences, including parsed-but-dropped duplicates.
An arbitrary query checks all output slots in full-domain sequence experiments;
native tests compare the complete table. Errors do not require unspecified
output fields to be zeroed. Input must remain unchanged.

Proof, coverage, and assumption reachability run separately. Proof mode checks
all emitted safety, contract, and unwinding assertions. Coverage requires the
expected named goals, and assumption results require consistent total/covered
counts, unique identifiers, and complete before/after pairs. No timeout or
incomplete process output is interpreted as a proof or an upstream defect.

The first study adapter used a nested GNU range initializer for its uniform
TLV8 table. A naturally generated tag-252 counterexample disagreed with native
execution. An isolated language-feature reproduction showed native GCC and CBMC
6.11.0 interpreting that initializer differently. The adapter now initializes
the complete table explicitly in a constructor, with a checked 257 unwind bound.
The retained `tlv8-tag252` native fixture passes. This finding concerns frontend/
integration modeling and is not classified as an Osmocom parser defect.

The study verifies record decoding for the chosen configurations. Mandatory
protocol fields, NS IPv6 fallback, initial LV prefixes, networking, and protocol
state machines are outside scope. Passing native examples is not a proof for
larger unrestricted inputs; directed results are not full-domain results.

## Reproduction

```sh
make check
make evaluate TIMEOUT=120 MEMORY=4g
make check-baseline
make replay CASE=tests/cases/tlv8-tag252.json
```

The first two commands use the pinned Linux container. `make check-baseline`
requires the host macOS tools. Evaluation returns nonzero if any configuration
fails or remains unresolved, while still attempting the remaining matrix. Raw
JSON, stderr, commands, hashes, versions, bounds, resource data, and verdicts
remain in unique ignored result directories. Approved regression fixtures and
this interpreted report are tracked; raw experimental logs are not.

## Detailed proof matrix

| Target / profile | Case | N | K | Proof | Checks | Wall (s) | Peak RSS (MiB) |
|---|---|---:|---:|---|---:|---:|---:|
| osmo-one / tlv8 | arbitrary | 8 | 1 | passed | 502 | 1.731 | 151.38 |
| osmo-sequence / tlv8 | arbitrary | 8 | 1 | unresolved (timeout) | - | 120.057 | 1043.26 |
| osmo-sequence / tlv8 | arbitrary | 8 | 2 | unresolved (timeout) | - | 120.133 | 1809.74 |
| osmo-one / tlv8 | arbitrary | 16 | 1 | passed | 502 | 1.923 | 159.91 |
| osmo-sequence / tlv8 | arbitrary | 16 | 1 | unresolved (timeout) | - | 120.075 | 2137.00 |
| osmo-sequence / tlv8 | arbitrary | 16 | 2 | unresolved (timeout) | - | 120.137 | 3632.73 |
| osmo-one / ns-ipv4 | arbitrary | 8 | 1 | passed | 502 | 1.959 | 151.77 |
| osmo-sequence / ns-ipv4 | arbitrary | 8 | 1 | unresolved (timeout) | - | 120.054 | 1063.34 |
| osmo-sequence / ns-ipv4 | arbitrary | 8 | 2 | unresolved (timeout) | - | 120.059 | 1830.22 |
| osmo-one / ns-ipv4 | arbitrary | 16 | 1 | passed | 502 | 1.971 | 159.73 |
| osmo-sequence / ns-ipv4 | arbitrary | 16 | 1 | unresolved (timeout) | - | 120.083 | 2161.33 |
| osmo-sequence / ns-ipv4 | arbitrary | 16 | 2 | unresolved (timeout) | - | 120.100 | 3659.36 |
| osmo-one / tlv8 | tlv255 | 257 | 1 | unresolved (timeout) | - | 120.139 | 4017.14 |
| osmo-one / ns-ipv4 | tvlv127 | 129 | 1 | passed | 526 | 59.901 | 1152.83 |
| osmo-one / ns-ipv4 | tvlv128 | 131 | 1 | passed | 538 | 64.415 | 1179.52 |
| osmo-sequence / tlv8 | tlv255 | 257 | 1 | unresolved (SIGKILL) | - | 24.912 | 4086.63 |
| osmo-sequence / ns-ipv4 | tvlv127 | 129 | 1 | unresolved (SIGKILL) | - | 14.326 | 4087.87 |
| osmo-sequence / ns-ipv4 | tvlv128 | 131 | 1 | unresolved (SIGKILL) | - | 14.358 | 4087.64 |
| osmo-sequence / ns-ipv4 | tvlv128-tv | 133 | 1 | unresolved (SIGKILL) | - | 14.829 | 4087.69 |
| osmo-sequence / tlv8 | duplicate-smoke | 8 | 1 | passed | 743 | 69.689 | 1182.78 |
| osmo-sequence / tlv8 | duplicate-smoke | 8 | 2 | unresolved (timeout) | - | 120.063 | 1944.90 |

## Coverage and assumption matrix

| Target / profile | Case | N | K | Cover | Assumptions |
|---|---|---:|---:|---|---|
| osmo-one / tlv8 | arbitrary | 8 | 1 | passed (10 goals); 1.726s; 150.04 MiB | passed (4 goals); 1.578s; 150.16 MiB |
| osmo-sequence / tlv8 | arbitrary | 8 | 1 | unresolved (timeout); 120.050s; 1018.77 MiB | passed (6 goals); 43.743s; 816.18 MiB |
| osmo-sequence / tlv8 | arbitrary | 8 | 2 | unresolved (timeout); 120.057s; 1791.38 MiB | unresolved (timeout); 120.084s; 1481.14 MiB |
| osmo-one / tlv8 | arbitrary | 16 | 1 | passed (10 goals); 1.739s; 156.21 MiB | passed (4 goals); 1.890s; 157.53 MiB |
| osmo-sequence / tlv8 | arbitrary | 16 | 1 | unresolved (timeout); 120.058s; 1989.41 MiB | passed (6 goals); 88.643s; 1773.21 MiB |
| osmo-sequence / tlv8 | arbitrary | 16 | 2 | unresolved (timeout); 120.085s; 3558.23 MiB | unresolved (timeout); 120.076s; 3079.46 MiB |
| osmo-one / ns-ipv4 | arbitrary | 8 | 1 | passed (17 goals); 1.670s; 151.06 MiB | passed (4 goals); 1.831s; 150.55 MiB |
| osmo-sequence / ns-ipv4 | arbitrary | 8 | 1 | unresolved (timeout); 120.047s; 1043.12 MiB | passed (6 goals); 47.778s; 829.85 MiB |
| osmo-sequence / ns-ipv4 | arbitrary | 8 | 2 | unresolved (timeout); 120.066s; 1816.72 MiB | unresolved (timeout); 120.055s; 1512.64 MiB |
| osmo-one / ns-ipv4 | arbitrary | 16 | 1 | passed (17 goals); 1.829s; 157.07 MiB | passed (4 goals); 1.852s; 157.66 MiB |
| osmo-sequence / ns-ipv4 | arbitrary | 16 | 1 | unresolved (timeout); 120.103s; 2017.52 MiB | passed (6 goals); 89.504s; 1792.56 MiB |
| osmo-sequence / ns-ipv4 | arbitrary | 16 | 2 | unresolved (timeout); 120.092s; 3581.20 MiB | unresolved (timeout); 120.143s; 3112.31 MiB |
| osmo-one / tlv8 | tlv255 | 257 | 1 | unresolved (timeout); 120.106s; 2863.33 MiB | unresolved (timeout); 120.129s; 3851.15 MiB |
| osmo-one / ns-ipv4 | tvlv127 | 129 | 1 | passed (4 goals); 32.303s; 851.18 MiB | passed (8 goals); 42.503s; 1118.54 MiB |
| osmo-one / ns-ipv4 | tvlv128 | 131 | 1 | passed (4 goals); 32.116s; 866.16 MiB | passed (8 goals); 42.227s; 1145.40 MiB |
| osmo-sequence / tlv8 | tlv255 | 257 | 1 | unresolved (SIGKILL); 18.922s; 4087.61 MiB | unresolved (SIGKILL); 18.530s; 4088.04 MiB |
| osmo-sequence / ns-ipv4 | tvlv127 | 129 | 1 | unresolved (SIGKILL); 13.718s; 4087.20 MiB | unresolved (SIGKILL); 13.186s; 4087.50 MiB |
| osmo-sequence / ns-ipv4 | tvlv128 | 131 | 1 | unresolved (SIGKILL); 13.391s; 4087.54 MiB | unresolved (SIGKILL); 13.014s; 4087.97 MiB |
| osmo-sequence / ns-ipv4 | tvlv128-tv | 133 | 1 | unresolved (SIGKILL); 14.031s; 4087.02 MiB | unresolved (SIGKILL); 14.437s; 4087.29 MiB |
| osmo-sequence / tlv8 | duplicate-smoke | 8 | 1 | passed (5 goals); 67.427s; 1150.23 MiB | passed (20 goals); 48.504s; 833.71 MiB |
| osmo-sequence / tlv8 | duplicate-smoke | 8 | 2 | unresolved (timeout); 120.062s; 1913.36 MiB | unresolved (timeout); 120.093s; 1500.49 MiB |

## Local raw evidence

- verify: `results/cbmc-verify/20261112T071526-de22c487b7/summary.json`
- cover: `results/cbmc-cover/20261112T073959-9831e29189/summary.json`
- assumptions: `results/cbmc-assumptions/20261112T080320-bd607ba909/summary.json`
- End-to-end checks: `results/check-final.log` and `results/check-baseline-final.log`.
- Environment: `results/environment/image-id.txt`, `packages.tsv`, and `memory-events-final.txt`.

The raw directories are local and ignored by Git. Re-run the commands above
to generate new evidence; the report records the measured revision and budgets.
