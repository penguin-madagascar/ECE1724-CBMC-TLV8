# Bounded verification of TLV record and sequence decoding

Does libosmocore return the record boundaries and field values that a caller
would compute from the bytes on the wire? We checked its single-record and
sequence APIs against an independent C model. A small C11 parser with an
explicit TLV8 contract provides a baseline for checking the method. The
upstream experiments use two tag tables, uniform TLV8 and the Network Service
(NS) IPv4 table, from the perspective of a caller decoding a buffer. The
proofs cover all single-record inputs through 16 bytes in each profile. The
sequence bounds depend on the profile and the number of occurrences kept per
tag. [Encoding rules and proof obligations](encoding-proof-map.md)

## Method

For a single record, the model reads a snapshot of the input, determines
whether the header and payload fit, and computes the expected tag, length,
value offset and number of bytes consumed. A complete first record may leave
a suffix. For a sequence, the model continues until the buffer ends or a record
is incomplete or invalid. The upstream API returns a record count on success,
including occurrences beyond the first *K* of a tag. An arbitrary query tag
and occurrence slot let the harness check each retained table entry, including
the different representations of an absent tag and a present empty value.
[Caller contract](upstream-contract.md) · [Reference decoder](../verification/reference.c)

The upstream subject is libosmocore 1.14.2, revision
`73fed749b1e0ccb8f55226adab0f023561e51ed3`. CBMC reads the original C
translation units and generated headers, including the constructors and
256-entry tables. Unrestricted inputs have arbitrary bytes, even where the
encoded length exceeds the available buffer. The harness supplies valid output
objects and exactly the declared input extent under a successful-allocation
assumption. Empty inputs cover NULL and non-NULL pointers. Initial LV prefixes
are disabled. Successful calls must agree on every checked output. Every return
must agree on status and preserve the input. Upstream output fields after an
error are unspecified. These claims cover record decoding; NS message-level
validity and the caller's IPv6 retry are outside the model.
[Source and build pins](../config/upstream.lock.json)

The study collects three kinds of evidence for each input domain.

- Proof checks the API contract, pointer and arithmetic safety, and loop
  unwinding. The focused upstream experiments compare successful proof results
  with a separate static property inventory and check applicable dynamic
  unwinding assertions.
- Coverage checks which named scenarios can occur. A partitioned domain needs
  a complete status inventory for each partition and a witness for every
  in-scope goal somewhere in their union.
- Assumption checks test reachability on both sides of each restriction. A
  fixed-slot, empty-NULL sequence partition uses an explicit zero-goal
  inventory when it has no allocation assumption.

## Baseline results

The baseline's C11 parser, exposed as `baseline_tlv_parse_one` in the current
tree, returns a type, length, value offset and consumed count. Truncated headers
and values have distinct errors with zeroed result fields. The independent
oracle computes the two-byte header plus the declared length using widened
arithmetic. At each bound all 256 tag and length byte values remain available
where those bytes are present. [Baseline format](format.md)

| Check | Result at each bound | Up to 8 bytes, wall s / peak MiB | Up to 16 bytes, wall s / peak MiB |
|---|---|---:|---:|
| Safety and contract | 94/94 properties passed | 0.372 / 38.28 | 0.376 / 38.83 |
| Named path coverage | 9/9 goals reached | 0.220 / 24.41 | 0.309 / 31.48 |
| Assumption reachability | 4/4 goals reached | 0.306 / 36.41 | 0.483 / 36.53 |

These six measurements used revision `38a78631f38774d28641a249b4b5b643b329713a`,
macOS 26.5 on ARM64, Apple Clang 21.0.0, Python 3.11.9 and CBMC 6.11.0 with
the macOS ARM64 model, an unwind bound of 17 and 60 seconds per job. Both
unwinding assertions passed. The coverage goals included empty inputs, a
one-byte header, truncated values, empty and nonempty successes, and trailing
data. All 267 native cases passed in both ordinary and ASan/UBSan builds,
including exact-fit and one-byte-short records declaring a 255-byte payload.
The upstream symbolic checks for that larger boundary are described below.

## TLV255 results

The upstream single-record study covers seven domains. Each arbitrary-input
row below is a separate check at the stated bound. The directed rows allow
all payload-byte values and cover both one-byte-short and exact-fit inputs.

| Profile and input domain | Successful proof properties | Named goals reached | Assumption goals reached |
|---|---:|---:|---:|
| TLV8, up to 8 bytes | 502 | 10/10 | 4/4 |
| TLV8, up to 16 bytes | 502 | 10/10 | 4/4 |
| NS IPv4, up to 8 bytes | 502 | 17/17 | 4/4 |
| NS IPv4, up to 16 bytes | 502 | 17/17 | 4/4 |
| NS IPv4, short TvLV length 127, 128 or 129 bytes | 526 | 4/4 | 8/8 |
| NS IPv4, long TvLV length 128, 130 or 131 bytes | 538 | 4/4 | 8/8 |
| TLV8, length 255, 256 or 257 bytes | 511 per exact length | 4/4 combined | 6/6 per exact length |

The first six rows come from the 4 GiB, 120-second matrix at `f58c5f1`. Across
all single-record and sequence configurations in that matrix, 25 of 63 jobs
passed, 26 timed out and 12 terminated with SIGKILL. The cgroup recorded
12 OOM kills. All three combined TLV255 jobs timed out. The focused experiment
at `8a2a4b3` used 8 GiB and 600 seconds per job. It tried both lengths together
before splitting modes that exhausted their budget. Those two lengths exhaust
this particular directed domain. [Verification matrix and per-job measurements](osmocom-results.md)

At 256 bytes the last payload byte is missing and the parser must return −2.
At 257 bytes it must return 257, report length 255 and point two bytes into
the original input. Every tag is eligible. Both exact-length proofs matched
their 511-entry static inventories, and the combined coverage check reached
the call, return, successful-record and truncated-value goals.

| Mode and input bytes | Reference outcome | Wall s / peak MiB | Repeat outcome | Wall s / peak MiB |
|---|---|---:|---|---:|
| Proof, 256 or 257 | Timeout | 600.113 / 4026.59 | Timeout | 600.573 / 4026.93 |
| Proof, 256 | 511 passed | 3.069 / 179.21 | 511 passed | 3.183 / 180.77 |
| Proof, 257 | 511 passed | 2.882 / 179.66 | 511 passed | 2.786 / 179.80 |
| Coverage, 256 or 257 | 4/4 reached | 203.727 / 2862.03 | 4/4 reached | 214.110 / 2859.16 |
| Assumptions, 256 or 257 | Timeout | 600.137 / 3852.39 | 8/8 reached | 585.873 / 3855.45 |
| Assumptions, 256 | 6/6 reached | 1.444 / 159.78 | Combined check completed | — |
| Assumptions, 257 | 6/6 reached | 1.645 / 159.89 | Combined check completed | — |

The repeat used five jobs and the reference used seven. The combined
assumption job finished within budget on the repeat, so both separate
assumption jobs could be skipped. The proof property IDs, descriptions
and results agreed at each length. Neither container recorded an OOM kill.

## Sequence results

Here *N* is the largest input length for which every length from zero through
*N* is covered, including both pointer representations for an empty input.
*K* is the number of occurrences stored per tag. The serial sequence study
gave each job 600 seconds. The last column incorporates focused runs that
allowed up to 1,800 seconds for individual jobs.

| Profile | K | Proof N at 600 s | Coverage N at 600 s | Assumptions N at 600 s | All checks N at 600 s | All checks N with focused runs |
|---|---:|---:|---:|---:|---:|---:|
| TLV8 | 1 | 11 | 11 | 11 | 11 | 11 |
| TLV8 | 2 | 9 | 7 | 9 | 7 | 9 |
| NS IPv4 | 1 | 13 | 13 | 13 | 13 | 14 |
| NS IPv4 | 2 | 7 | 7 | 7 | 7 | 7 |

At *K* = 1 the full eight-byte domains passed and the full 16-byte proofs
timed out. At *K* = 2 the full eight-byte proofs timed out and the full
16-byte proofs were skipped. To recover smaller bounds, the runner split
each domain by exact length and query slot, separating the two empty-pointer
cases. A partition keeps all input bytes and the query tag arbitrary.
Expansion stops at the first nonpassing proof for that profile and capacity.
In table order, the first exact-length proof timeouts were 12, 10, 14 and 8
bytes, all for slot zero. All four arbitrary-sequence domains through 16
bytes remain unresolved.

Four strategies were tried for the full eight-byte TLV8 domain with two slots.
The default, formula slicing, slicing with an array-field threshold of 256,
and slicing without array-field sensitivity each timed out near 600 seconds.
Their peak RSS values were 1,810.1, 1,538.0, 1,675.0 and 1,683.2 MiB,
respectively. The TLV8 timeouts triggered the study’s fallback rule. It skipped the
corresponding NS strategy comparisons and used formula slicing for the
partitioned jobs.

Of 1,392 manifest entries, 221 distinct jobs ran and 1,171 were never
attempted. The table totals wall and CPU seconds by mode and reports the
largest individual peak RSS. All 12 unresolved jobs timed out. Cgroup
memory-event counters stayed at zero.

| Mode | Jobs | Complete | Timeouts | Wall s | User CPU s | System CPU s | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Proof | 81 | 70 | 11 | 16822.3141 | 16769.8102 | 41.3648 | 1938.9 |
| Coverage inventories | 70 | 69 | 1 | 11530.9753 | 11500.0270 | 25.3019 | 1477.4 |
| Assumptions | 70 | 70 | 0 | 90.3001 | 82.2925 | 5.5574 | 60.1 |

Focused runs extended two of the four fully checked bounds.

- At TLV8 *K* = 2, all 22 proof and assumption partitions through nine bytes
  passed, and all 14 coverage goals were reached across the partitions.
  The eight-byte, slot-zero job still lacked its complete coverage inventory.
  It finished in 1,014.897 seconds under the extended budget, reporting 11 of
  14 goals reached. Other partitions witnessed the two empty-input goals and
  the slot-one goal. [TLV8 coverage evidence](tlv8-sequence-coverage.md)
- At NS IPv4 *K* = 1, an extended 14-byte proof passed 688 properties.
  The corresponding coverage job reached the 13 goals available to nonempty
  inputs. An independent run across all 16 partitions supplied 64 raw reports,
  10,982 successful property instances, 15 reached coverage goals and 30
  reached assumption goals. Its collector used a 7 GiB container, zero swap,
  three workers and 1,800 seconds per job. The bundled archive contains this
  independent measurement. The original 14-byte run is documented separately
  by its index digest. [NS IPv4 evidence and audit](ns-ipv4-sequence-bounds.md)

Directed studies ask different questions about longer sequences. The NS TvLV
paired proof compares short and long length representations for all shared
lengths from zero to 127. Another proof checks a 128-byte long-form record
followed by a TV record at 132 and 133 total bytes. Each result applies to its
stated wire layout. [Paired encodings](tvlv-equivalence.md) · [Two-record boundary](tvlv128-boundary.md)

## Reproduction

Run these targets from the repository root. The upstream measurements used
Ubuntu 24.04 ARM64, CBMC 6.11.0, GCC 13.3.0 and Python 3.12.3. The TLV255
reference, sequence reference and selected repetitions used serial jobs, an
8 GiB cgroup limit and zero additional swap. The Docker VM reported
8,218,316,800 bytes of physical memory. A proof and its static property census
share one time budget. Times measure the full verification job, including
harness and oracle. Each table entry represents one observed run.

| Command | Check |
|---|---|
| `make check-baseline` | Host-native and sanitizer cases plus the C11 baseline's proof, coverage and assumption checks. |
| `make check` | Linux build, ordinary and sanitized regressions, runner tests and three upstream smoke proofs. |
| `make evaluate` | 63-job upstream matrix at the default 4 GiB and 120 seconds per configuration. |
| `make evaluate-tlv255` | Directed single-record experiment with a 255-byte payload. |
| `make evaluate-sequences` | Arbitrary sequences under both profiles and capacities. |
| `make reproduce-ns-sequence` | Full NS IPv4 domain through eight bytes with one slot per tag. |
| `python3 scripts/audit_ns14.py check` | Offline check of the bundled 14-byte evidence in a full Git clone with Python 3.10+ and Git. |

`SEQUENCE_MEMORY`, `SEQUENCE_TIMEOUT` and `SEQUENCE_MAX_BOUND` select the
sequence study's budget and domain. For example,
`make evaluate-sequences SEQUENCE_MAX_BOUND=6` limits domain expansion to six bytes while retaining the
eight-byte strategy comparisons. A nonzero evaluation status can indicate unresolved
jobs. The 600-second sequence measurement returned Make status 2.

The NS IPv4 eight-byte repeat at `4c757b7` used the same CBMC options and
matched all 686 static properties and five additional unwinding assertions of
the reference proof. The 15 coverage goals and three assumption pairs also
matched.

| Check | Result in both runs | Reference wall s / peak MiB | Repeat wall s / peak MiB |
|---|---|---:|---:|
| Proof | 691 properties passed | 261.511 / 884.46 | 271.508 / 887.88 |
| Coverage | 15/15 goals reached | 429.910 / 872.07 | 437.873 / 865.70 |
| Assumptions | 6/6 goals reached | 1.372 / 50.36 | 1.402 / 50.61 |

The regression suite at that revision also passed 85 Python tests, 267
baseline cases per build, 871 upstream fixtures and sequence prefixes per
build, and four replay fixtures. Smoke proofs passed 502 properties for each
single-record profile and 743 for the directed duplicate sequence. A
discrepancy involving tag 252 had been traced to GCC and CBMC interpreting a
nested initializer in the study adapter differently. Explicit initialization
of all 256 table entries and an unwind bound of 257 resolved the difference.
The same check passed all 502 properties after the adapter correction.
[Adapter and matrix evidence](osmocom-results.md) · [Native controls](defect-detection-evaluation.md)

### Locating the measurements

The table identifies each measurement by UTC run ID in a retained
`results/` directory. These local outputs are Git-ignored. The linked NS IPv4
archive, its manifest and its collector revision allow a reader to check that
measurement directly from the repository.

| Measurement | Project revision | Run ID |
|---|---|---|
| TLV255 reference | `8a2a4b3` | `20261120T004445-74a638a541` |
| TLV255 repeat | `4c757b7` | `20261120T014124-576f8a4e38` |
| Sequence reference | `0c6555b` | `20261116T093757-6d9413d9c7` |
| NS IPv4 eight-byte repeat, proof | `4c757b7` | `20261120T020504-8390af7c8e` |
| Same repeat, coverage | `4c757b7` | `20261120T020935-a1e5181e08` |
| Same repeat, assumptions | `4c757b7` | `20261120T021653-1a1be1b405` |
| Repetition command logs and exit codes | `4c757b7` | `20261120T014111Z-y4jmkhmp` |
| Bundled NS IPv4 fourteen-byte measurement | `9938e49` | [20261128T003617Z](../evidence/ns14-k1-20261128T003617Z.zip) |

| Container image SHA-256 | Reference | Repeat |
|---|---|---|
| TLV255 | `e7247497ff18dfefbc9e4f38cadb0cca7f40399df7397974f8ade4b808dded44` | `7a64ee894776af6bbee247e3bdc4beeea97a0ffd0fab684fdb32523751d4b39e` |
| NS IPv4 eight-byte sequence | `e8060ebe11accf936ebec00b3afa9e223b501bec15b176b5f122be2dea097810` | `09e4f77fc9a1dbcccdf497bdeff63b2b0c4c502b24abb2f4c8a4fd4adbddb1c1` |

The TLV255 repeat matched all 238 source/header hashes and the CBMC and GCC
executable hashes. For the eight-byte NS repeat, 237 of 238 source/header
hashes matched. The remaining harness change added conditional compilation
for the TLV255 exact-length case. The NS configuration used the same sequence
code and CBMC arguments. The pinned upstream archive and tool downloads
identify the principal inputs; APT package selection can vary between image
builds. [Build configuration](../config/upstream.lock.json)
