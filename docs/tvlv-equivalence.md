# NS TvLV short and long length equivalence

The NS receiver must accept a two-octet length indicator even when the same length fits in one octet. The common domain is L=0..127. The experiment compares the two encodings of a complete record in libosmocore 1.14.2 using the original IPv4 NS table. Its TvLV entries have tags 0x00–0x06. Each tag's PDU-level value constraints are outside the record decoder. [3GPP TS 48.016 V17.0.0 §10.1.2, printed page 47](https://www.etsi.org/deliver/etsi_ts/148000_148099/148016/17.00.00_60/ts_148016v170000p.pdf#page=48) · [Encoding rules and proof obligations](encoding-proof-map.md)

## What equivalence means

Both calls use the same tag T, length L and payload P. The short wire is `[T, 0x80 | L, P…]` and the long wire is `[T, 0x00, L, P…]`. Each wire has exactly its encoded size. Comparing pointers uses offsets within each wire object.

| Observation | Required result |
|---|---|
| `tlv_parse_one` | Both calls succeed with tag T, length L and the exact bytes P. The payload begins at offsets 2 and 3. The return values are L+2 and L+3. At L=0 the pointer is checked without reading through it. |
| `tlv_parse2`, K=1, initial LV prefixes disabled | Appending the same two-byte TV record `[0x0a, V]` to both wires yields two records in each. The retained TvLV entry has the expected length, pointer and contents. The TV entry has length one, value V and offset L+3 or L+4. Every other tag is absent. |

The harness constructs the two inputs independently from shared data and requires each decoding to match it. An arbitrary query tag checks every absent slot in the sequence proof. The two entry points call the original parser. [Paired CBMC and native checks](../verification/tvlv_equivalence.c)

## Experimental results

Both relations were proved for every payload through eight bytes. Wall times below are per CBMC process. The property totals include instrumented safety and loop checks.

| Entry | Successful properties | Proof time | Peak RSS, proof | Coverage goals | Assumption goals |
|---|---:|---:|---:|---:|---:|
| Single record | 680 | 3.015 s | 188.8 MiB | 4/4 | 6/6 |
| TvLV followed by TV | 681 | 137.805 s | 1,371.8 MiB | 4/4 | 6/6 |

Each proof contained the full separately generated inventory of 678 static property IDs. The two additional single-record IDs were the unwind checks for copying and reading the payload. The sequence also required the upstream record-loop unwind check. Removing any one of these required IDs from an otherwise successful log causes the result checker to report `unresolved`.

The symbolic runs range over all seven tags, all lengths 0–8 and every byte of the payload. The suffix value and queried tag are unrestricted. Each entry's four coverage goals witness successful pairs at lengths 0 and 8 and tags 0x00 and 0x06. The six assumption goals check reachability before and after the tag bound, length bound and successful-allocation assumption. Coverage is measured separately from the proofs with unwinding assertions.

The native sweep covers all seven tags and all 128 lengths shared by the encodings. It tries all-zero, all-0xff and position-dependent payloads and queries the absent tag 0xff. Ordinary and ASan/UBSan builds each passed **2,688 single-record pairs and 2,688 sequence pairs**. The lengths 9–127 therefore have concrete test evidence for three payload patterns. Arbitrary payloads at those lengths remain an open proof domain. L=128 has no short representation. [Native sweep](../tests/test_tvlv_equivalence.c)

## Reproduce

From the project root, use Docker with Linux ARM64 support.

```sh
make test-tvlv-equivalence
make verify-tvlv-equivalence
```

The second command preserves the commands, raw CBMC JSON, exit codes, resource measurements and input hashes under `results/tvlv-equivalence/`. Each CBMC process has a 600-second budget. Proofs use formula slicing, a global unwind of 14 and three unwind steps for the two-record parser loop, with unwinding assertions enabled. [Experiment runner](../scripts/tvlv_equivalence.py)

The retained run is `results/tvlv-equivalence/20261121T024019-2505892629/`, measured on clean project revision `76eece9` with CBMC 6.11.0 on Linux ARM64, an 8 GiB container limit and zero additional swap. The measured image ID was `sha256:01c2a9fe402f16e6d489d33b0030301175f5c099f0a933e0c1339ae9713c419e`. The upstream revision was `73fed749b1e0ccb8f55226adab0f023561e51ed3`. The eight original CBMC logs were rechecked at `e8887fc` with the required dynamic IDs. This second check used the same solver commands and proof inputs. The run's `summary.json` records all measurements and `proof-audit.json` records the recheck.
