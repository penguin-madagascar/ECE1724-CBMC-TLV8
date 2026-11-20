# Week 2 single-record verification

All seven planned single-record configurations for libosmocore 1.14.2 have
passing proof, coverage and assumption evidence. The November 19 follow-up
resolved the TLV255 boundary by proving the complete record and its one-byte
truncation separately. The unrestricted input bounds remain 8 and 16 bytes.

## Results by input domain

The proof column counts successful CBMC properties. Coverage counts named goals
reached, and assumptions count reachable before/after goals. The November 12 rows
were checked against the original JSON from clean revision `f58c5f1`.
Historical proofs used the emitted results and unwinding checks. The follow-up
also checked each successful proof against a separate static property inventory.
[November 12 report and raw run identifiers](osmocom-results.md)

| Profile and input domain | Measurement | Proof | Coverage | Assumptions |
|---|---|---:|---:|---:|
| TLV8, all inputs of 0–8 bytes | Nov 12 | 502 passed | 10/10 | 4/4 |
| TLV8, all inputs of 0–16 bytes | Nov 12 | 502 passed | 10/10 | 4/4 |
| NS IPv4, all inputs of 0–8 bytes | Nov 12 | 502 passed | 17/17 | 4/4 |
| NS IPv4, all inputs of 0–16 bytes | Nov 12 | 502 passed | 17/17 | 4/4 |
| NS IPv4, short TvLV127, 128 or 129 bytes | Nov 12 | 526 passed | 4/4 | 8/8 |
| NS IPv4, long TvLV128, 130 or 131 bytes | Nov 12 | 538 passed | 4/4 | 8/8 |
| TLV8, TLV255, 256 or 257 bytes | Nov 12 | Timeout | Timeout | Timeout |
| TLV8, TLV255, 256 or 257 bytes | Nov 19 | 511 passed per length | 4/4 combined | 6/6 per length |

The arbitrary-input rows include empty buffers, truncated headers and payloads,
and valid records with trailing bytes. Successful calls must consume exactly
the first record. The three directed boundary cases constrain the encoded
length and available buffer size. The two NS TvLV cases also select tags
0x00–0x06. Their payload bytes remain arbitrary.

## TLV255 follow-up measurements

| Mode | Input bytes | Outcome | Wall seconds | Peak RSS (MiB) |
|---|---|---|---:|---:|
| Proof | 256 or 257 | Timeout | 600.113 | 4026.59 |
| Proof | 256 | Passed | 3.069 | 179.21 |
| Proof | 257 | Passed | 2.882 | 179.66 |
| Coverage | 256 or 257 | Passed | 203.727 | 2862.03 |
| Assumptions | 256 or 257 | Timeout | 600.137 | 3852.39 |
| Assumptions | 256 | Passed | 1.444 | 159.78 |
| Assumptions | 257 | Passed | 1.645 | 159.89 |

The two exact lengths exhaust the directed domain. Each proof returned the
same 511 property IDs as its own static inventory, with the configured safety
checks and unwinding assertions enabled. The complete record exercises the
successful output assertions. Combined coverage reached all four goals, so the
two optional coverage jobs were skipped. The container recorded zero OOM kills.

## What the boundary checks

A TLV8 record starts with a tag and a one-byte payload length. The length byte is
fixed to 255 for this experiment. With 256 readable bytes the last payload byte
is missing, so `tlv_parse_one` must return −2. With 257 readable bytes it must
return 257 and report the encoded tag, length 255 and a value pointer two bytes
past the start. The tag and every payload byte can take any byte value.

The Linux/ARM64 harness allocates exactly the logical input size, assumes a
successful allocation, and gives the parser valid independent output objects.
An independent reference decodes a snapshot taken before the call. Both paths
check input preservation and CBMC's memory, arithmetic and unwinding
assertions. The API specifies the decoded output fields on success.
[Encoding rules and caller contract](upstream-contract.md)

The runner checks the two lengths together first. Only a timeout or SIGKILL in a
mode can schedule separate 256- and 257-byte jobs for that mode. A partitioned
proof requires both lengths to pass. Partitioned coverage requires two complete
goal inventories whose union reaches the call, return, success and truncated
payload goals. Assumption checks require reachable before/after pairs.
A formal failure is retained with its mode and raw result.

## Reproduction

```sh
make check
make check-baseline
make evaluate-week2
```

The follow-up used clean project revision `8a2a4b3` and upstream revision
`73fed749b1e0ccb8f55226adab0f023561e51ed3`. CBMC 6.11.0, GCC 13.3.0 and
Python 3.12.3 ran in Ubuntu 24.04 ARM64 with an 8 GiB cgroup limit, zero swap
and a 600-second budget per job. A proof and its static census share that
budget. Wall time and peak RSS measure the verification job. The historical
measurements used 4 GiB and 120 seconds per job.

The follow-up and both regression commands exited successfully. The regression
checks included 85 Python tests, 871 upstream fixtures and sequence prefixes in
each of the ordinary and ASan/UBSan builds, four replay fixtures, and the host
baseline checks. Raw logs are retained locally under
`results/week2/20261120T004445-74a638a541/` (UTC run identifier).
`summary.json` indexes the jobs and raw output. `metadata.json` records the
environment, image ID, and source and tool hashes.
