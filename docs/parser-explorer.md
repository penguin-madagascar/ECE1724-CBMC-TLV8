# TLV Lab parser explorer

Open the [parser explorer](../demo/index.html) in a browser, or run `make demo`
from the repository root and open `http://127.0.0.1:8080`. The page works
offline. It combines an editable JavaScript model of the wire format with a
read-only snapshot of CBMC measurements on libosmocore.

## Inspect a byte sequence

Choose an encoding profile, select a preset or enter up to 512 bytes in hex.
Single-record mode shows the bytes consumed by the first record and allows a
trailing suffix. Sequence mode decodes the entire input and counts each
complete record, including repeated tags. Selecting a record highlights its
tag, length field (when present) and payload. The displayed intervals start
at the first included byte and end immediately after the last included byte.
[Encoding profiles and parser contract](upstream-contract.md)

The **Repeated tag** example contains three records with the same tag. In
sequence mode, changing from one slot per tag to two retains one more payload.
The returned count stays at three. Removing the last byte truncates the third
record, even though the earlier records already fill the available slots.
For a rejected input, the record list shows the completed prefix and the
retention table is hidden because the upstream API leaves its contents
unspecified. [Browser model](../demo/parser.js)

## Read the verification results

The evidence panel shows 12 selected runs from the 63-configuration Linux
ARM64 matrix. Choose proof, goal coverage or assumption reachability, then
select a row for its input scope, wall time, peak memory and source. Editing
the hex input changes the browser model only. **Download data** saves the
recorded snapshot as JSON. Run `make test-demo` to check the model and its
evidence labels with Node.js. [Recorded matrix](osmocom-results.md) ·
[Verification methods and bounds](verification-study.md)
