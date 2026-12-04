# Native defect-detection tests

The native suite checks libosmocore 1.14.2 against the independent reference
model. Positive controls compare the parser's actual return values and decoded
entries with the model. Each negative control changes a test observation after
parsing and passes only when the checker reports the expected property. These
controls measure the sensitivity of the test assertions.

| Behavior | What the suite checks |
| --- | --- |
| Truncated header | The single-record parser returns the expected error. A separate guard-page test checks reads at the input boundary. |
| Bytes consumed | The first record consumes its encoded size, and the next record's payload starts at the expected offset. |
| Duplicate tag, K=1 | The sequence count includes both records. The retained entry points to the first value. |
| Empty value and absent tag | A present empty entry has length zero and points to its wire position. An absent entry has length zero and a null pointer. |
| Duplicate tag, K=2 | Three occurrences count as three records. The two slots retain the first and second values in order. |
| NS TvLV short and long forms | Seven tags and lengths 0–127 decode to equivalent values both alone and with the same TV suffix. The longer header shifts the payload offset by one byte. |

## Run locally

From the project root, with Python 3.10+ and a native C compiler, run

```sh
make test-defect-detection
```

The runner downloads the pinned archive on first use. For offline use, place
`libosmocore-73fed749b1e0ccb8f55226adab0f023561e51ed3.tar.gz` under
`build/upstream/`. The runner verifies its SHA-256 against the
[upstream lock](../config/upstream.lock.json). It compiles the upstream parser
with test adapters for its dependencies and the two parser profiles.

Each run writes a JSON summary under `results/defect-detection/`. On supported
POSIX and Windows hosts, the guard-page test makes 111 parser calls. Of these,
102 exercise prefixes of length 0–16 under both profiles. The remaining nine
use complete TLV8, 127-byte short TvLV and 128-byte long TvLV records ending at
the page boundary. For each record, the single-record API must report its exact
wire size and tag. The sequence API must report one record at both capacities.
All three calls check the payload length and position and preserve the input.
The runner requires a passing result for every encoding and API.

The native experiments and replay driver capture ASan and UBSan diagnostics
in standard error, including when the calling shell sets a different
`log_path`. A reported sanitizer error makes the test fail even if the binary
continues and exits successfully.

To run the controls and guard-page test alone, use
`python3 scripts/run_defect_experiments.py --skip-existing`. The full run also
executes the upstream/reference fixtures and the TvLV equivalence sweep.
The container's `make check` also runs the controls and guard-page test.

## Recorded evidence

The November 26, 2026 package records a Windows 11 AMD64 run with TCC 0.9.27.
All 7 positive controls passed and all 15 negative controls reported their
expected property. The same run passed 871 upstream/reference fixtures, 2,688
single-record TvLV pairs, 2,688 pairs with a TV suffix and 102 guard-page
calls. The guard-page result covers the specific inputs executed on that host.

CBMC proved the TvLV equivalence relation for arbitrary
payloads in the stated domain. Its single-record and sequence entries passed
702 and 703 properties, respectively. The native command exercises the same
encodings with concrete payloads.
[Formal TvLV results](tvlv-equivalence.md) · [Encoding properties and bounds](encoding-proof-map.md)

## Faults seeded in the sequence parser

We made two separate edits to the ordinary record loop in `tlv_parse2` from
libosmocore 1.14.2. The first increments the record count only when a free
output slot exists. The second lets a later occurrence replace the first when
there is one slot per tag. The reference decoder and the verification harness
were identical in all three builds. CBMC 6.11.0 checked every four-byte TLV8
input, every queried tag and slot zero at capacity one.

| Source | CBMC properties passed | Only failed check | Witness bytes | Native replay on this source |
| --- | ---: | --- | --- | --- |
| Original | 688/688 | None | Both inputs below | Both match |
| Count retained occurrences | 687/688 | Record count | `68 00 68 00` | Count differs |
| Keep the last occurrence | 701/702 | Retained value offset | `63 00 63 00` | Offset differs |

Each witness contains two empty records with the same tag. The original
returns two and retains the empty value at offset 2. The counting edit returns
one. The retention edit returns two but retains the empty value at offset 4.
Both offsets are valid positions for an empty slice. All other checks,
including pointer, arithmetic and loop-unwinding assertions, passed in each
build. The two edits measure detection of these specific behaviors.

`make evaluate-seeded-duplicates` runs the three proof jobs, compares each
property list with its static and unwinding inventories, extracts the two
witnesses and replays each against the original and edited sources with
ASan and UBSan. Native replay uses the existing TLV8 test adapter and checks
every tag in the output table. The archived witnesses are also fixtures for
the standard replay driver against the unmodified library.
[Source edits and runner](../scripts/run_seeded_duplicates.py) ·
[Original reports, property inventories, witnesses and replay outcomes](../evidence/seeded-duplicates.zip)

## Resource measurements for the single-record checks

The two eight-byte smoke proofs used CBMC 6.11.0 and GCC 13.3.0 on Linux
ARM64 with a 4 GiB container limit. Wall time adds the proof and the static
property inventory. Peak resident memory is the larger of the two process
peaks, in MiB (1,048,576 bytes).

| Single-record profile | Successful properties | Wall time (s) | Peak RSS (MiB) |
| --- | ---: | ---: | ---: |
| TLV8 | 502 | 1.322 | 150.96 |
| NS IPv4 | 502 | 1.365 | 152.47 |

The archive preserves the two original November 28 UTC run directories,
including their JSON summaries, tool versions, solver output and static
property inventories. [Single-record measurement archive](../evidence/single-record-resources.zip)
