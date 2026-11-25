# NS TvLV128 followed by TV at K=1

The original matrix exhausted its 4 GiB memory budget on this two-record NS
IPv4 case. The follow-up checks the same directed wire domain in two
fixed-length partitions. Both use the original libosmocore 1.14.2
`tlv_parse2`, its IPv4 NS definition and the project's independent reference
parser. Each tag has one output slot and both initial LV prefixes are
disabled. [Original matrix](osmocom-results.md) · [Sequence contract](upstream-contract.md)

| Total wire size | Last record | Expected parser result |
|---|---|---|
| 132 bytes | The TV tag is present at offset 131 and its value is missing. | `-2` for a truncated value. |
| 133 bytes | The TV has its one-byte value at offset 132. | `2` complete records. The retained TvLV has length 128 at offset 3. The TV has length 1 at offset 132. All other tags have a null pointer and length zero. |

In both partitions, the first tag ranges over all seven NS TvLV tags
(`0x00`–`0x06`). The two length bytes encode 128, all 128 payload bytes are
arbitrary, and the following TV tag is `0x0a`. The TV value, when present,
is also arbitrary. The harness allocates precisely the selected wire size
and checks that every input byte is preserved on success and failure. It
quantifies over every queried tag. Output table contents are checked on
success only. An independent native fixture also checks every prefix of one
concrete two-record wire. [Harness](../verification/upstream_harness.c) ·
[Reference model](../verification/reference.c) · [Native prefix fixture](../tests/test_upstream.c)

## Measured results

CBMC proved the sequence contract at both lengths. Across the two cover
jobs it reached all four named goals. Each assumption job reached all five
before/after pairs for wire length, successful allocation, TvLV header, TV
tag and output slot.

| Length | Successful proof properties | Proof time | Peak proof RSS | Covered outcomes | Coverage time | Assumption goals | Assumption time |
|---:|---:|---:|---:|---|---:|---:|---:|
| 132 | 736/736 | 68.745 s | 466.17 MiB | Call, return, truncated (3/4) | 66.213 s | 10/10 | 1.664 s |
| 133 | 736/736 | 67.470 s | 467.96 MiB | Call, return, success (3/4) | 63.798 s | 10/10 | 1.592 s |

Each proof includes 734 static properties and the two dynamic properties
`reference_sequence.unwind.0` and `tlv_parse2.unwind.4`. Successful rows
include the exact status, input preservation and all applicable output-field
assertions. The ordinary and ASan/UBSan native regressions each passed 871
fixtures and sequence prefixes.

The run used clean project revision `25092d61972fd5cdacde0e48c682a18ed12e7e6b`,
upstream revision `73fed749b1e0ccb8f55226adab0f023561e51ed3`, CBMC 6.11.0,
and a Linux ARM64 container with 4 GiB RAM and zero additional swap. Image
ID `sha256:5037ed852a198d9750585b04b33e6cb2e5c9019ad1faf148b83ed8663425d726`.
The six jobs ran serially while a separate arbitrary-input experiment shared
the host. All 238 source and header hashes matched across jobs. The cgroup
reported zero OOM kills. Raw outputs, property manifests, command lines and
measurements are retained locally under
`results/tvlv128-boundary/20261125T234813-f098b965f7/`.

## Reproduction

Run these commands from the project root on a Docker host.

```sh
make image
mkdir -p build results
image=ece1724-cbmc:6.11.0-arm64
docker run --rm --platform linux/arm64 --memory=4g --memory-swap=4g \
  --mount "type=bind,source=$PWD,target=/workspace,readonly" \
  --mount "type=bind,source=$PWD/build,target=/workspace/build" \
  --mount "type=bind,source=$PWD/results,target=/workspace/results" \
  -w /workspace -e CC=gcc -e PYTHONDONTWRITEBYTECODE=1 \
  -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0=/workspace \
  -e CBMC_IMAGE_ID="$(docker image inspect --format '{{.Id}}' "$image")" \
  "$image" sh -ec 'make upstream && python3 scripts/tvlv128_boundary.py'
```

An existing Linux ARM64 project container can run the two commands directly from `/workspace`.

```sh
make upstream
python3 scripts/tvlv128_boundary.py
```

The runner executes proof, coverage and assumption checks for both lengths.
Each CBMC process and its proof property manifest share a 600-second budget.
The global unwind bound is 134. The parser and reference record loops each
use three steps for at most two records and the terminating test. The proof
enables unwinding assertions, input bounds, pointer validity and arithmetic
checks. It compares the solver's successful property IDs to the static
manifest plus the dynamic unwind IDs observed in the symbolic execution
trace. Each leaf must produce a complete coverage inventory and must reach
the expected result for its wire size. During the run, the single-job
coverage verdict reads `failed` for each length because one outcome is
unreachable there. The suite checks which outcome was reached at each
length and reports the aggregate verdict in `summary.json`. [Experiment runner](../scripts/tvlv128_boundary.py)
