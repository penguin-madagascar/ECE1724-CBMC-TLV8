# Retaining one or two occurrences in a three-record TLV8 sequence

What changes when the caller provides a second output slot per tag?
We gave the unmodified `tlv_parse2` the same ten bytes twice, first with
one slot and then with two. The three TLV8 records have payload lengths
1, 1 and 2. Their payloads begin at byte offsets 2, 5 and 8. All three
tag bytes and all four payload bytes range over 0–255. Both initial
length-value prefixes are disabled.

An independent check derives the expected first and second occurrences from
these three positions. The harness requires each call to return three and
preserve the input. For any queried tag, both first slots must identify the
same first payload. The second slot at capacity two must identify the second
payload, when present. Missing occurrences must have a null pointer and zero
length. The check compares each retained pointer and length, so two distinct
payloads that happen to contain the same bytes are still distinguished.
[Harness](../verification/cross_capacity.c)

## Measured results

The letters below describe which tags are equal. Different letters denote
distinct, arbitrary tag values. The five rows exhaust the possible equality
patterns. At capacity one the first occurrence is always retained. With three
equal tags, increasing the capacity to two retains the first two and the third
still counts toward the return value.

| Tag order | Expected payload offsets for the repeated tag at K=2 | Proof checks passed | Coverage goals reached | Assumption goals reached | Proof seconds | Peak proof RSS (MiB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| ABC | Each tag has only its first slot | 547/547 | 3/3 | 2/2 | 5.104 | 593.69 |
| AAB | A at 2 and 5 | 547/547 | 4/4 | 2/2 | 5.086 | 597.59 |
| ABA | A at 2 and 8 | 547/547 | 4/4 | 2/2 | 4.994 | 601.64 |
| ABB | B at 5 and 8 | 547/547 | 4/4 | 2/2 | 4.949 | 596.59 |
| AAA | A at 2 and 5 | 547/547 | 4/4 | 0/0 | 4.846 | 598.24 |

Each proof matched its 546-entry static inventory plus the record-loop
unwinding assertion. Each partition reached a completed pair of calls, a
query for the first tag and a query for an absent tag. Each repeated-tag
partition also reached a correctly retained second occurrence. The four
partitions with distinct letters each reached the point before their
inequality assumption and the point after it. The all-equal partition constructs all three tags from
one symbolic byte and needs no assumption. The conclusion applies to the
specified three-record layout. Inputs with other length fields require a
separate verification.

The measurement used project revision `76958de5b611f0dff0de3afcaeefeebc86d042d4`,
libosmocore 1.14.2, CBMC 6.11.0 and GCC 13.3.0 in a Linux ARM64 container
with a 6 GiB memory limit and zero additional swap. Two workers shared the
container. Each invocation had a 600-second limit. The table gives wall time
and peak resident memory for the proof process alone. The separate property
census, coverage and assumption measurements are in the archive.
[Original reports and measurements](../evidence/cross-capacity.zip)

## Reproduction

Run the measured configuration from the project root on a Docker host.

```sh
make verify-cross-capacity MEMORY=6g CROSS_JOBS=2 CROSS_TIMEOUT=600
```

The runner writes a new directory under `results/cross-capacity/`. The
archive includes all 20 original CBMC JSON reports, their standard error
streams and a summary with commands, tool versions, input hashes and resource
measurements. The following commands check the published results offline with Python 3.10+.

```sh
python3 -m zipfile -e evidence/cross-capacity.zip results/archived
python3 scripts/check_cross_capacity.py --check results/archived/cross-capacity
```
