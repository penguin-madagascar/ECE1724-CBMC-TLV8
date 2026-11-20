# Week 4 reproduction of the Osmocom TLV verification results

On November 19, 2026 (Toronto), we reproduced two results for the pinned
Osmocom parser. For a declared TLV8 payload length of 255, separate proofs
confirmed correct handling of both the complete record and a one-byte
truncation. NS IPv4 sequences up to eight bytes, with one occurrence retained
per tag, matched the November 16 proof and reachability results. The TLV255
combined assumption check finished in 585.873 seconds, within the 600-second
limit that the earlier run exhausted.

## Repeated measurements

Both experiments ran on clean project revision `4c757b7fa565da36af6edd99fa83478d5f1bfe3e`
against libosmocore 1.14.2 (`73fed749b1e0ccb8f55226adab0f023561e51ed3`).
The comparison uses the same parser entry points, input domains, CBMC options
and evidence criteria as the selected historical jobs. Each row gives one
observation of verification wall time in seconds and peak resident memory in
MiB. Proof time includes the static property inventory where it ran. Native
build time is excluded.

### Single TLV8 record with a 255-byte payload

The length byte is fixed at 255. The tag and payload bytes vary freely. The
two possible buffer sizes exhaust this directed experiment. At 256 bytes the
last payload byte is missing and `tlv_parse_one` must return −2. At 257 bytes
it must return 257 and write the encoded tag, payload length 255 and pointer
to offset two into the output fields. Both proofs check input preservation.

| Check | Buffer bytes | Nov 19 reference result | Reference s | Reference MiB | Week 4 result | Week 4 s | Week 4 MiB |
|---|---|---|---:|---:|---|---:|---:|
| Proof | 256 or 257 | Timeout | 600.113 | 4026.59 | Timeout | 600.573 | 4026.93 |
| Proof | 256 | 511 passed | 3.069 | 179.21 | 511 passed | 3.183 | 180.77 |
| Proof | 257 | 511 passed | 2.882 | 179.66 | 511 passed | 2.786 | 179.80 |
| Coverage | 256 or 257 | 4/4 | 203.727 | 2862.03 | 4/4 | 214.110 | 2859.16 |
| Assumptions | 256 or 257 | Timeout | 600.137 | 3852.39 | 8/8 | 585.873 | 3855.45 |
| Assumptions | 256 | 6/6 | 1.444 | 159.78 | Skipped | — | — |
| Assumptions | 257 | 6/6 | 1.645 | 159.89 | Skipped | — | — |

In each exact-length proof, all 511 property IDs in its static inventory
appeared with a successful verdict. The property IDs, descriptions and results
matched the earlier proof at each length. The combined coverage reached the call,
return, success and truncated-payload goals in both runs. The fresh combined
assumption check finished within budget, reaching both sides of four
assumptions (input bound, allowed lengths, allocation success and length byte).
The original run reached both sides of three assumptions in each exact-length
job after the combined job timed out. The runner therefore needed five jobs
this time and seven originally. Both give complete evidence for the directed
domain. The fresh container recorded zero OOM kills.

### NS IPv4 sequence, one retained occurrence per tag, at most eight bytes

The experiment calls the original sequence parser with the NS IPv4 definition
table. Input lengths range from zero through eight. Every byte and query tag
can take any value, and an empty input can use a NULL or non-NULL pointer. On
success, `tlv_parse2` must return the total record count, including duplicates
after a tag's slot fills. The output entry for the queried tag must contain
the length and value pointer of its first occurrence, or zero length and a NULL
pointer if absent. The reference reads a pre-call snapshot to check the return
status and retained fields. Each path checks input preservation. Each mode
uses formula slicing in one job covering the full domain.

| Check | Result in both runs | Nov 16 wall s | Nov 16 peak MiB | Week 4 wall s | Week 4 peak MiB |
|---|---|---:|---:|---:|---:|
| Proof | 691 passed | 261.511 | 884.46 | 271.508 | 887.88 |
| Coverage | 15/15 | 429.910 | 872.07 | 437.873 | 865.70 |
| Assumptions | 6/6 | 1.372 | 50.36 | 1.402 | 50.61 |

All 686 properties in the static inventory and five additional loop-unwinding
assertions appeared in each proof. Their IDs, descriptions and results matched.
The named coverage goals matched, including mixed encodings, duplicate tags,
dropped occurrences and failure after a valid prefix. All three before/after
assumption pairs matched.

## Historical results checked against retained records

| Study | Evidence in the original records |
|---|---|
| Week 1 TLV8 prototype on macOS, `38a7863` | At each of N=8 and N=16, all 94 proof properties, nine coverage goals and four assumption goals passed. |
| First upstream matrix on Linux, `f58c5f1` | Of 63 jobs, 25 passed and 38 remained unresolved (26 timeouts and 12 SIGKILL terminations). The container recorded 12 OOM kills. Six single-record domains and a directed duplicate sequence at K=1 had passing proofs. |
| Week 2 upstream single records, `8a2a4b3` follow-up | The directed TLV255 results complete the seventh planned single-record domain. The unrestricted single-record measurements remain bounded at 8 and 16 bytes. |
| Week 3 upstream sequences, `0c6555b` | Of 1,392 planned entries, 221 jobs ran. There were 70 passing proofs out of 81 attempts, 69 complete coverage inventories out of 70, and 70 passing assumption checks out of 70. All 12 unresolved jobs timed out. |

The Week 3 prefix bounds below cover every length from zero through N. The
last column also requires complete coverage inventories, all in-bound named
goals reached across the partitions, and all assumption checks passed.

| Profile | Slots per tag (K) | Largest proven N | Largest N with all checks complete |
|---|---:|---:|---:|
| TLV8 | 1 | 11 | 11 |
| TLV8 | 2 | 9 | 7 |
| NS IPv4 | 1 | 13 | 13 |
| NS IPv4 | 2 | 7 | 7 |

For TLV8 K=2, all 14 named goals were reached through N=9, but the coverage
job for exact length 8, slot 0 timed out. The complete prefix for all three
checks ends at N=7. All four unrestricted sequence domains through 16 bytes
remain unresolved. Both full K=1 proofs timed out at N=16. Both full K=2
proofs were skipped at N=16 after their N=8 jobs timed out. The fresh NS IPv4
run confirms the historical N≤8 row. The larger bounds in the table come from
the original partition results.
[Week 1 baseline](week1-summary.md) · [Initial upstream matrix](osmocom-results.md) ·
[Week 2 single records](week2-summary.md) · [Week 3 sequences](week3-summary.md)

## Adapter correction and regression evidence

The historical tag-252 discrepancy arose when CBMC 6.11.0 and native GCC
interpreted a nested GNU range initializer differently in the study's TLV8
definition table. The study adapter now initializes each of the 256 entries in
a constructor with a checked loop bound of 257. The implementation under study
is the pinned upstream parser. [Adapter implementation](../src/upstream_config.c)

An exploratory run recorded one failed status/consumption assertion for tag 252.
After the adapter change, the same check passed all 502 properties. Only
the adapter changed among the recorded source and header hashes, and the proof
included its new constructor unwind setting. The subsequent clean 63-job
matrix confirmed the corrected row. [Historical analysis](osmocom-results.md)

The fresh Linux regression (`make check`) passed 85 Python tests, 267 baseline
cases per build and 871 upstream/reference fixtures and sequence prefixes per
build, using both ordinary and ASan/UBSan builds. All four retained native
fixtures matched. The single-record smoke proofs passed 502 properties per
profile, and the directed duplicate sequence passed 743. A separate replay
also returned `MATCH` for tag 252. Its executable loaded the instrumented
libosmogsm and libosmocore libraries and both sanitizer runtimes.
[Retained tag-252 fixture](../tests/cases/tlv8-tag252.json)

The host `make check-baseline` also exited successfully. It passed the same
85 Python tests, both sets of 267 native cases, and at each bound (8 and 16)
all 94 proof properties, nine coverage goals and four assumption goals.

## Reproduction and raw evidence

```sh
make evaluate-week2
make reproduce-week4-sequence
make check
make check-baseline
make replay CASE=tests/cases/tlv8-tag252.json
```

The two measured experiments ran serially on Ubuntu 24.04 ARM64, with CBMC
6.11.0, GCC 13.3.0 and Python 3.12.3. Each job had a 600-second budget, an
8 GiB cgroup limit and zero additional swap. The Docker VM reported 8,218,316,800
bytes of physical memory. A proof and its static inventory share one budget.
Package installation uses the configured APT repositories, so future image
builds can differ. The raw measurements identify the actual images used.

| Measured container image ID (SHA-256) | Earlier run | Week 4 |
|---|---|---|
| TLV255 | `e7247497ff18dfefbc9e4f38cadb0cca7f40399df7397974f8ade4b808dded44` | `7a64ee894776af6bbee247e3bdc4beeea97a0ffd0fab684fdb32523751d4b39e` |
| NS IPv4 sequence | `e8060ebe11accf936ebec00b3afa9e223b501bec15b176b5f122be2dea097810` | `09e4f77fc9a1dbcccdf497bdeff63b2b0c4c502b24abb2f4c8a4fd4adbddb1c1` |

All 238 recorded TLV255 source/header hashes matched the earlier run, as did
the CBMC and GCC executable hashes. The Makefile change added the sequence
reproduction entry point. The NS IPv4 jobs used identical CBMC command lines
in both runs. Of 238 source/header hashes, 237 matched. The harness change adds
conditional compilation for exact-length TLV255. The unrestricted NS IPv4
configuration uses the same sequence code and proof settings.

The following paths identify the local, Git-ignored evidence. The commands
above create fresh runs. The run identifiers listed here use UTC.

| Evidence | Local path |
|---|---|
| TLV255 reference | `results/week2/20261120T004445-74a638a541/` |
| TLV255 reproduction | `results/week2/20261120T014124-576f8a4e38/` |
| Sequence reference | `results/week3/20261116T093757-6d9413d9c7/` |
| Sequence proof | `results/cbmc-verify/20261120T020504-8390af7c8e/` |
| Sequence coverage | `results/cbmc-cover/20261120T020935-a1e5181e08/` |
| Sequence assumptions | `results/cbmc-assumptions/20261120T021653-1a1be1b405/` |
| Week 4 command logs, exit codes and replay | `results/week4/20261120T014111Z-y4jmkhmp/` |

The bounded claims apply to the recorded API contracts, configurations and
object sizes. The host prototype and the Linux upstream measurements use
different implementations. Coverage measures reachability of the named goals.
Elapsed time measures the verification workload, including the harness and
independent reference. [Upstream scope and caller contracts](upstream-contract.md)
