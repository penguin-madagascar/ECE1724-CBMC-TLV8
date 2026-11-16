# Upstream TLV encoding and verification contract

## Subject and trusted boundary

The subject is libosmocore 1.14.2, commit
`73fed749b1e0ccb8f55226adab0f023561e51ed3`. Native prefixes build the complete
configured library set, including Gb and VTY, from the verified full archive.
Ordinary and ASan/UBSan builds use separate prefixes. Native regressions link
the actual parser library; CBMC parses complete original `tlv_parser.c`,
complete upstream headers, and generated build headers.

The configuration unit includes complete original `gprs_ns2.c` to access its
static `ns_att_tlvdef1` through a read-only getter. Native linkage discards unused
sections; CBMC removes unreachable functions after parsing. Original parser
functions, 256-tag data structures, and constructors remain unchanged. The claim
covers selected record-decoding paths, not every library function or the whole
NS receive flow.

The independent reference has no upstream headers or production helper calls.
It encodes the rules below separately and computes expected boundaries from
immutable pre-call bytes, without using the implementation's returned count.

## Encoding profiles

The `tlv8` profile assigns every byte tag to ordinary TLV:
`tag:u8 | length:u8 | value[length]`. Empty values and all 256 tags are legal.
A successful single-record call accepts an arbitrary suffix.

The `ns-ipv4` profile uses the original NS table 1:

| Tags | Encoding | Header size H | Payload length L |
|---|---|---:|---|
| 0x00-0x06 | TvLV | 2 or 3 | Variable-length rule below |
| 0x07-0x09 | Fixed | 1 | 2 |
| 0x0a | TV | 1 | 1 |
| 0x0b | Fixed IPv4 form | 1 | 5 |
| Other tags | Unknown | - | Rejected |

For TvLV, if the first length byte is at least 128, H=2 and L is that byte
minus 128. Otherwise H=3 and L is 256 times the first length byte plus the
second length byte. The API accepts long-form small lengths; the reference
does not impose shortest encoding. Short-encoded length 127 requires 129 bytes
total, and long-encoded length 128 requires 131. Payloads are opaque bytes.

These rules describe the selected parser configuration. They do not enforce
mandatory protocol fields, message-specific IE validity, or a complete external
protocol specification. NS IPv6 retry, initial LV prefixes, SINGLE_TV, GAN,
nested data, networking, and state-machine behavior are excluded.

## API and caller responsibilities

Positive input lengths require that many readable bytes in a live object.
Harness allocation size equals logical input length, so extra backing storage
cannot hide logical overreads. Definition and output objects are valid,
sufficiently sized, and separate from input. Lengths passed to `int` fit in it.

Empty NULL and non-NULL buffers are checked as implementation behavior of these
selected paths. Upstream comments do not promise a general NULL contract;
NULL with positive length is outside the study's call domain.

`tlv_parse_one` returns consumed bytes H+L on success and negative errors on
failure: -1 for unavailable header, -2 for unavailable payload, and -3 for an
unknown configured type. An unknown NS tag is rejected once its tag byte is
available. Successful outputs preserve tag and payload length and point to the
exact value offset. Lengths use at least 16 bits. An empty value interval may
end one past the input object and must not be dereferenced.

`tlv_parse2` uses both initial LV tags zero and K equal to one or two. It accepts
exactly complete record sequences, including empty sequences. Success returns
the total record count, including occurrences dropped when their tag's K slots
are full; it does not return consumed bytes. For tag t, slot j retains occurrence
j for j<K. Output is indexed by tag and does not preserve global record order.
Unused slots are absent. `tlv_parse` is checked against K=1.

Errors are checked for correct return and safe execution, without requiring all
outputs to be cleared. Input bytes remain unchanged on every path.

## Bounded proof method

Small experiments vary length over 0..8 and 0..16 and leave every present byte
unconstrained over 0..255. Declared lengths need not fit. Sequence proofs vary
K over one and two. An independent arbitrary query tag and slot check the
corresponding retained occurrence or absence; unrestricted queries cover all
slots without a 256-entry assertion loop. Native tests compare the entire table.

Directed cases cover TLV255 with 256/257 bytes, TvLV127 with 128/129 bytes,
TvLV128 with 130/131 bytes, and TvLV128 followed by TV with 132/133 bytes.
A two-record duplicate smoke case fixes the encoded and queried tag to 42 and
checks occurrence retention for that tag. Arbitrary cases retain unrestricted
query tags and slots. These assumptions
are separate from small full-domain results and do not establish full-domain
proofs for the larger buffer sizes.

Byte loops require N+1 termination checks. Both original constructor loops
require 257, and sequence/model bounds account for a minimum two-byte record.
Actual loop IDs and unwind settings are recorded. Proof mode enables unwinding
assertions; coverage and assumption reachability use separate processes because
CBMC does not combine coverage with those assertions.

The Week 3 sequence extension may partition an arbitrary domain by every exact
length L in 0..N and every queried slot j<K. Input allocation is exactly L bytes;
all present bytes and the query tag remain arbitrary. L=0 includes separate
NULL and non-NULL objects. The union is the original domain only when every
required partition has complete successful proof evidence with consistent
source, tool and model inputs. A partial prefix is reported with its own bound.
The same assertions and complete original parser structures remain in each leaf.

Coverage is combined by union across partitions: a fixed-length leaf need not
reach every general goal. Goals beyond a reported bound are listed separately;
for example, three minimum-size records require N>=6 to exercise K=2 dropping
the third occurrence. Assumption checks inspect the complete before/after
census. A leaf containing no assumptions has an explicit zero-goal census,
not missing evidence. Proofs retain unwinding assertions even when static
termination removes the need to emit a particular loop's assertion.

Week 3 experiments use their separate approved budget of 8 GiB, no additional
swap, and 600 seconds per CBMC process. Verification-setting comparisons and
partitioned results do not replace the historical 4 GiB/120-second measurements.

Each configuration defaults to 120 seconds. Timeout, missing evidence, or
incomplete unwinding cannot establish a successful proof. Generic replay supports
empty inputs and reports typed contract differences. It is used for naturally
observed counterexamples and ordinary regression fixtures. Artificial-defect
experiments and defect-detection-rate claims are deferred in this iteration.
The default container memory budget is 4 GiB with no additional swap; run
metadata records the actual cgroup limit. Resource-limited termination does not
establish a proof or a parser defect.

## Sources

- [Pinned parser and API comments](https://github.com/osmocom/libosmocore/blob/73fed749b1e0ccb8f55226adab0f023561e51ed3/src/gsm/tlv_parser.c)
- [Public types and signatures](https://github.com/osmocom/libosmocore/blob/73fed749b1e0ccb8f55226adab0f023561e51ed3/include/osmocom/gsm/tlv.h)
- [Original NS tables and retry](https://github.com/osmocom/libosmocore/blob/73fed749b1e0ccb8f55226adab0f023561e51ed3/src/gb/gprs_ns2.c)
- [NS tags](https://github.com/osmocom/libosmocore/blob/73fed749b1e0ccb8f55226adab0f023561e51ed3/include/osmocom/gprs/protocol/gsm_08_16.h)
- [CBMC loop unwinding](https://model-checking.github.io/cbmc-training/faq/loop-unwinding.html)
