# TLV8 sequence coverage through nine bytes at K=2

On November 20, 2026, the remaining coverage partition completed for the
pinned Osmocom TLV8 sequence parser with two slots per tag. Combining that
one run with the November 16 records establishes complete proof, coverage
and assumption evidence for every input length from zero through nine bytes.
The original 600-second budget established all three checks through seven
bytes. The nine-byte result uses an extended budget for one coverage job.
[Original Week 3 measurements](week3-summary.md)

## The missing partition

The partition fixes the input length to eight bytes and queries slot zero
(the first retained occurrence). All input bytes and the queried tag remain
arbitrary. The two new attempts repeated the original CBMC command exactly.
The runner enforced the time budget outside CBMC.

| Attempt | Budget (s) | Outcome | Wall (s) | Peak RSS (MiB) |
|---|---:|---|---:|---:|
| November 16 | 600 | Timeout | 600.023 | 1469.11 |
| November 20 | 600 | Timeout | 600.107 | 1474.77 |
| November 20 | 1,800 | Complete census, 11 of 14 goals reached | 1014.897 | 1473.50 |

The three goals unreachable here require an empty NULL input, an empty
non-NULL input or a query for slot one. The corresponding empty-input and
slot-one partitions reach those goals. CBMC exited zero and reported all 14
statuses. The standalone runner exited one because it requires every named
goal to be reached within a single job. The Week 3 coverage rule checks
completeness for each partition and reachability across their union.

## Evidence for the bound

| Check through nine bytes | November 16 | With the replacement coverage record |
|---|---|---|
| Proof | 22/22 passed | 22/22 passed |
| Coverage | 21/22 complete inventories | 22/22 complete inventories |
| Assumptions | 22/22 passed | 22/22 passed |
| Named goals reached across partitions | 14/14 | 14/14 |

The 22 partitions cover both query slots. Length zero has separate NULL and
non-NULL inputs for each slot. The audit matched the partition keys, CBMC
arguments and source hashes, verified all static and expected dynamic proof
properties, checked the before/after assumption goals, and mapped raw coverage
IDs back to their labels in the historical harness. The November 16 manifest
and metadata retain their original hashes. Proof through ten bytes remains
unresolved for this profile and capacity.

The proof verdict change in `12b37e2` also passed a separate audit of 84
retained successful proofs. Sixteen legitimately had no dynamic unwinding
assertions. Removing each required dynamic assertion individually from an
in-memory copy produced 151 incomplete results, all classified as unresolved.
The host baseline passed. The Linux regression passed on retry with the default
120-second budget. Its duplicate-sequence smoke proof timed out on the first
run and passed all 743 properties in 113.922 seconds on retry.

## Reproducing the coverage job

Use the clean Week 3 checkout at `0c6555b86464bb57da3249ebb09d319cf7dca7cd`
with the configured upstream sources and generated headers. Run the following
command inside the project's Linux ARM64 container with an 8 GiB memory limit
and zero additional swap.

```sh
python3 scripts/run_cbmc.py cover --target osmo-sequence --profile tlv8 \
  --capacity 2 --bounds 8 --case arbitrary --strategy slice \
  --exact-length 8 --query-slot 0 --timeout 1800
```

Both follow-up runs used CBMC 6.11.0 and image
`sha256:2d4a4e581dfa3747401fb66ed27de0cdf1b73a6ae1582bd66af7ed2779b7d866`.
The original image ID was unavailable locally. All 211 recorded package
versions, the three verification-script hashes and all 238 source/header
hashes matched the historical measurement, including the original parser at
`73fed749b1e0ccb8f55226adab0f023561e51ed3`. Both attempts recorded zero OOM
kills. Wall times use the runner's monotonic clock.

The two raw coverage runs are in
`results/cbmc-cover/20261120T061740-6ba99371e9/` and
`results/cbmc-cover/20261120T075738-ba48781a6b/`. The configuration,
resource counters and per-partition audit are in
`results/week3-followup/20261120T061317Z-5ruoqn9b/`, with the proof audit in
`proof-audit.json` and the coverage audit in `prefix-audit.json`. These local
directories are Git-ignored.
