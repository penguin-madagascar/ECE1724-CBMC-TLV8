# NS TvLV short and long length equivalence

The NS receiver must accept a two-octet length indicator even when the same length fits in one octet. The common domain is L=0..127. The experiment compares the two encodings of a complete record in libosmocore 1.14.2 using the original IPv4 NS table. Its TvLV entries have tags 0x00–0x06. Each tag's PDU-level value constraints are outside the record decoder. [3GPP TS 48.016 V17.0.0 §10.1.2, printed page 47](https://www.etsi.org/deliver/etsi_ts/148000_148099/148016/17.00.00_60/ts_148016v170000p.pdf#page=48) · [Encoding rules and proof obligations](encoding-proof-map.md)

## What equivalence means

Both calls use the same tag T, length L and payload P. The short wire is `[T, 0x80 | L, P…]` and the long wire is `[T, 0x00, L, P…]`. Each wire has exactly its encoded size. Comparing pointers uses offsets within each wire object.

| Observation | Required result |
|---|---|
| `tlv_parse_one` | Both calls succeed with tag T, length L and the exact bytes P. The payload begins at offsets 2 and 3. The return values are L+2 and L+3. At L=0 the pointer is checked without reading through it. |
| `tlv_parse2`, K=1, initial LV prefixes disabled | Appending the same two-byte TV record `[0x0a, V]` to both wires yields two records in each. The retained TvLV entry has the expected length, pointer and contents. The TV entry has length one, value V and offset L+3 or L+4. Every other tag is absent. |

The harness copies the same L bytes from one unconstrained 127-byte source into each wire. A single unrestricted byte index `i` selects the assertion in both calls. For every `i < L`, the returned byte must equal source byte `i`. Since both the index and the source are arbitrary, this checks every byte of every payload. At L=0 the harness checks the offsets and lengths without copying or dereferencing the empty interval. An independent query tag checks every absent slot in the sequence. [Harness](../verification/tvlv_equivalence.c) · [CBMC memory primitives](https://diffblue.github.io/cbmc/cprover-manual/md_api.html) · [Pinned CBMC memcpy model](https://github.com/diffblue/cbmc/blob/cbmc-6.11.0/src/ansi-c/library/string.c#L588-L605)

## Full common-domain proof

CBMC proved both relations for all seven TvLV tags, all lengths 0–127 and arbitrary payloads at each length. Each entry ran as one symbolic domain. The sequence uses a single additional TV record with an arbitrary value and K=1. Length 128 has no short representation. Other suffix structures and PDU-level validation fall outside these two claims.

| Entry | Successful properties | Proof time | Peak proof RSS | Coverage goals | Assumption goals |
|---|---:|---:|---:|---:|---:|
| Single record | 702 | 1.869 s | 60.1 MiB | 5/5 | 6/6 |
| TvLV followed by TV | 703 | 126.100 s | 854.5 MiB | 5/5 | 6/6 |

Both proofs include all 702 static properties, including the `memcpy` preconditions for valid source and destination ranges and disjoint storage. The sequence proof includes one further property, `tlv_parse2.unwind.4`, for the upstream record loop. With unwinding assertions enabled, the solver property IDs must match the static manifest plus the dynamic IDs present in the symbolic-execution trace. The five coverage goals witness successful pairs at L=0, L=127, the last byte of the maximum payload (i=126), and the lowest and highest tags. All six before/after goals for the tag, length and allocation assumptions are reachable in each entry.

Ordinary and ASan/UBSan native builds each passed **2,688 single-record pairs and 2,688 pairs with a TV suffix**. These checks compare every payload byte for three concrete patterns at each of the 128 lengths and seven tags. [Native sweep](../tests/test_tvlv_equivalence.c)

## Reproduce

From the project root, use Docker with Linux ARM64 support.

```sh
make test-tvlv-equivalence
make verify-tvlv-equivalence
```

The proof command writes a new directory under `results/tvlv-equivalence/` containing both static manifests, proof and coverage logs, assumptions logs, and a summary with commands, input hashes and resource measurements. Each CBMC process has a 600-second budget. The maximum wire size is 132 bytes including the TV suffix. The global unwind bound is 133 and the two-record parser loop uses three steps including termination. [Experiment runner](../scripts/tvlv_equivalence.py)

The measured run was `20261121T025252-411345914f` on clean project revision `943574d`, with CBMC 6.11.0 on Linux ARM64, an 8 GiB cgroup limit and zero additional swap. Image ID `sha256:5037ed852a198d9750585b04b33e6cb2e5c9019ad1faf148b83ed8663425d726`. Upstream revision `73fed749b1e0ccb8f55226adab0f023561e51ed3`.

A comparison run for lengths 0–8 bytes is recorded as `20261121T024019-2505892629` on revision `76eece9`. That harness checked each byte in a loop and produced 680 and 681 successful properties for the respective entries. [0–8 byte measurements](https://github.com/penguin-madagascar/ECE1724-CBMC-TLV8/blob/f547cef/docs/tvlv-equivalence.md)
