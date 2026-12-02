# NS IPv4 sequence verification through 14 bytes at K=1

The fully checked arbitrary-input bound is **14 bytes** for NS IPv4 sequences
at K=1. The exact-length proof for 14 bytes used a 1,800-second budget. All
16 length and empty-pointer partitions passed the proof and assumption
checks. Each coverage report accounts for every expected goal, and the 16
partitions together reach all 15.
Lengths 15 and 16 remain unresolved for this profile and capacity.

## Verify the bundled measurement offline

From a full Git clone with Python 3.10+ and Git, run:

```sh
python3 scripts/audit_ns14.py check
```

The [evidence archive](../evidence/ns14-k1-20261128T003617Z.zip) contains an
independent measurement started on November 28, 2026 UTC at revision
`9938e49ad8c8473d64d22d9cf8504d7e545a23d6`. The collector ran CBMC 6.11.0
in a Linux ARM64 container with 7 GiB of memory, zero swap, three workers and a
1,800-second limit for each of the 48 jobs. The audit checks
the archive and index digests from the [tracked manifest](../config/ns14-audit.json),
then reads all 64 original JSON reports. It verifies 10,982 proof properties,
all 15 named coverage goals across the 16 partitions, and 30 reached assumption
goals. At exactly 14 bytes the proof passed 688 properties and the coverage
job reached the 13 goals available to a nonempty input.

The bundled index and new recordings use schema 2. The field
`tool_inventory_sha256` identifies the complete map from collector script
filenames to their SHA-256 hashes. The audit reconstructs that map from the
collector commit. It also accepts schema 1 indexes that store the map directly.
Repackaging preserved all 64 raw reports and every job measurement. The
[manifest](../config/ns14-audit.json) records the original publication commit
and its archive and index digests.

## Input domain

The experiment calls libosmocore's `tlv_parse2` with the original NS IPv4 tag
definition and one retained occurrence per tag. Every input byte and the queried
tag are arbitrary. On success, the parser must report the reference record count
and store the first occurrence's payload pointer and length for the queried tag,
including the expected empty entry for an absent tag. On every return, the
proof checks the status, memory safety and preservation of the original input.

The 600-second sequence study covered lengths zero through 13. Its first unresolved
partition was exactly 14 bytes with query slot zero, the only slot at K=1. The
original proof reached its 600-second limit before reporting a verdict. The
coverage and assumption jobs for that partition were skipped.
[Sequence results](verification-study.md#sequence-results)

## Evidence for the bound

In the November 25 measurement, the proof for exactly 14 bytes reported all
686 static properties from its
`--show-properties` census and two dynamic unwinding assertions. An independent
symbolic-execution trace of that configuration identified the two loops
that reached their bounds, `reference_sequence.unwind.0` and
`tlv_parse2.unwind.4`. All 688 results were `SUCCESS`.

| Exact-length 14 check | Result | Wall (s) | Peak RSS (MiB) |
|---|---|---:|---:|
| Proof and static property census | 688/688 passed | 795.781 | 1321.60 |
| Coverage census | 13/15 reached | 854.495 | 1312.89 |
| Allocation assumption | Before and after both reached | 2.851 | 50.16 |

This measurement allowed 1,800 seconds per job in one 8 GiB container with zero
additional swap. Proof and coverage ran concurrently. The times are individual
elapsed observations with both jobs sharing the container. All container memory-event counters
were zero before and after the run.

The two goals unreachable at exactly 14 bytes require an empty NULL input or an
empty non-NULL input. Each was reached in its corresponding zero-length partition.
The CBMC coverage process exited zero after reporting statuses for all 15 goals.
The standalone `cover` command shown below exits one because it demands every
goal in a single invocation. The sequence study checks reachability across
the exhaustive family of partitions.

The raw-output audit checked 16 partitions per mode, including two empty pointer
cases and one partition for each positive length from 1 through 14. Across these
partitions it matched 10,982 successful property results against static and
dynamic inventories, and checked the coverage labels against the pinned harness.
All 30 before/after assumption goals were satisfied. The empty NULL case has
an explicit zero-goal assumption census. Each of the other 15 cases has two
goals for the successful allocation assumption.

## Reproduction

Use a clean checkout of `0c6555b86464bb57da3249ebb09d319cf7dca7cd` with
the project's configured upstream tree and generated headers. From the project
root in the Linux ARM64 container, run each mode with the following arguments.

```sh
for mode in verify assumptions cover; do
  python3 scripts/run_cbmc.py "$mode" --target osmo-sequence --profile ns-ipv4 \
    --capacity 1 --bounds 14 --case arbitrary --strategy slice \
    --exact-length 14 --query-slot 0 --timeout 1800
done
```

The measured run used CBMC 6.11.0, GCC 13.3.0 and libosmocore 1.14.2 at
`73fed749b1e0ccb8f55226adab0f023561e51ed3`. The container image ID was
`sha256:5037ed852a198d9750585b04b33e6cb2e5c9019ad1faf148b83ed8663425d726`.
All 211 installed package versions, 238 source and header hashes, and three
verification-script hashes matched the 600-second run. Preprocessing the two
harness versions at exact length 14, with coverage both enabled and
disabled, found one difference in the diagnostic text of a true compile-time
assertion. Both produced the same executable C statements for this partition.

The 600-second sequence sweep has run ID `20261116T093757-6d9413d9c7`.
The November 25 measurement has run ID `20261125T234151Z-ae43baff`. Its
`prefix-audit.json` indexed each partition and the SHA-256 digests of
all 64 raw proof, static census, coverage and assumption reports. The index's
SHA-256 is `4ba375a4697e5990fbfdad10a5a6790becac991114788616509b8065d80a365a`.
These local result directories were excluded from Git.

## Auditing an independent measurement

The original November 25 index is identified by its SHA-256 above. This checkout
does not include that index or the 64 original JSON files. A SHA-256 value
identifies a recovered file but cannot reconstruct its contents. The tracked
[domain and November 25 index checksum](../config/ns14-audit.json) and
[audit program](../scripts/audit_ns14.py) describe and check an independent
measurement of the same 16 partitions. A fresh run receives its own index digest.

With the configured Linux ARM64 image, from the mounted project root:

```sh
make upstream
python3 scripts/audit_ns14.py record --timeout 1800
```

The default is one solver process. Set `--jobs 3` to run up to three jobs in
separate processes. The index records the worker count, actual cgroup memory
and swap limits, compiler and CBMC versions, command arguments, source hashes,
tool inventory digest and Git revision. Set `CBMC_IMAGE_ID` in the container
to the image ID from Docker. Each new recording runs from a private copy of the verified
project and generated inputs. Workers clear the GCC `CPATH` and
`C_INCLUDE_PATH` overrides and use the container's standard system headers.
Each new job entry records elapsed seconds (`wall_seconds`), user and system
CPU seconds (`user_seconds`, `system_seconds`), and peak resident memory in
bytes (`peak_rss_bytes`). A proof job includes the static property census.
Its times sum the two invocations and its peak RSS is the larger of their
peaks. Each value describes one job even when workers run concurrently.
Older indexes contain elapsed time only.

The recorder prints its directory under `results/ns14-audit/` and writes
`index.json` as jobs finish. Completion requires 48 jobs and 64 raw reports:
proof, static census, coverage and assumptions for every partition. The check
maps coverage IDs to the pinned harness, compares proof IDs to the static and
dynamic inventories, and checks assumption sites separately for each partition.
The locked CBMC 6.11.0 image also produced a separate `--show-properties`
census for each of the 16 partitions. The empty NULL partition has 664 static
IDs. The other 15 partitions share a set of 686. The audit checks the exact
ID set against the corresponding digest in `config/ns14-audit.json`. Each
digest covers the sorted IDs encoded in UTF-8, with LF after every ID.
Any missing job, timeout, digest mismatch or incomplete evidence prevents a
passing result. The final line group includes the SHA-256 of the completed index.

To share a completed run, archive the **entire run directory**, including
`index.json`, `upstream_harness.c` and the three mode directories. Provide the
printed index SHA-256 alongside the archive through a trusted channel. After
unpacking, use a full clone containing the collector commit and the current
audit script:

```sh
python3 scripts/audit_ns14.py check /path/to/unpacked/run --sha256 <trusted-index-sha256>
```

Replace both placeholders with the delivered path and digest. This offline
check requires Python 3.10+ and a Git clone containing the collector commit.
The checker verifies the recorded tools and inputs against that commit and the
pinned upstream source and generated headers. Keep tracked files clean when
recording a new measurement. Omitting `--sha256` checks bundle consistency
without authenticating its index against an independently supplied digest.
