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
POSIX and Windows hosts, the guard-page test makes 111 parser calls. The original
102 calls exercise prefixes of length 0–16 under both profiles. Nine more calls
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

The earlier CBMC study proved the TvLV equivalence relation for arbitrary
payloads in the stated domain. Its single-record and sequence entries passed
702 and 703 properties, respectively. The native command runs concrete examples
and leaves the earlier proof measurements as the source for those counts.
[Formal TvLV results](tvlv-equivalence.md) · [Encoding properties and bounds](encoding-proof-map.md)
