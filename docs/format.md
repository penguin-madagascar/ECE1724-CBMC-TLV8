# TLV8 format and parser contract

This document defines the project's own TLV8 baseline format. It is the normative reference for the self-authored C parser and its verification obligations; it does not claim DHCP, GSM, or another external standard's conformance. The primary existing-parser study is specified in [upstream-contract.md](upstream-contract.md). The baseline function is now named `baseline_tlv_parse_one` to coexist with the upstream API; its behavior is unchanged.

## Wire format

A record is `type:u8 | length:u8 | payload[length]`. Each field before the payload occupies one byte; the unsigned length counts payload bytes only. All 256 type values, including 0 and 255, are legal. A zero-length payload is legal. Payload bytes have no imposed interpretation. Records have no nesting, padding, or terminator. Duplicate types remain separate records in their original order, with no concatenation or replacement.

A whole sequence is zero or more consecutive complete records. The empty sequence is valid. A record occupies between 2 and 257 bytes inclusive; 257 is the two-byte header plus the maximum payload length of 255. A trailing partial header or payload makes a whole sequence invalid.

For example, `00 00 FF 01 AB 00 00` is three ordered records: type 0 with empty payload, type 255 with payload `AB`, and a second type 0 with empty payload.

## Week 1 API

```c
enum tlv_status { TLV_OK, TLV_TRUNCATED_HEADER, TLV_TRUNCATED_VALUE };

struct tlv_record {
    uint8_t type;
    uint8_t length;
    size_t value_offset;
};

struct tlv_result {
    enum tlv_status status;
    struct tlv_record record;
    size_t consumed;
};

struct tlv_result baseline_tlv_parse_one(const uint8_t *input, size_t input_len);
```

`uint8_t` and `size_t` are provided by `<stdint.h>` and `<stddef.h>`. This is a single-record API; a complete first record may have an arbitrary suffix.

Preconditions: if `input_len > 0`, `input` points to at least `input_len` readable bytes of a live object. If `input_len == 0`, `input` may be NULL or a valid non-NULL pointer. Invalid pointer calls are outside the contract; the parser need not diagnose them.

| Condition, in precedence order | Status | Returned fields |
|---|---|---|
| `input_len < 2` | `TLV_TRUNCATED_HEADER` | All named record fields and `consumed` are zero |
| Header present, payload length exceeds `input_len - 2` | `TLV_TRUNCATED_VALUE` | All named record fields and `consumed` are zero |
| Complete first record | `TLV_OK` | `type = input[0]`, `length = input[1]`, `value_offset = 2`, `consumed = 2 + length` |

The failure guarantee concerns named fields, not struct padding. Success implies `2 <= consumed <= input_len`. The payload view is the half-open interval `[value_offset, value_offset + length)` relative to the supplied `input` pointer. For length zero this is `[2, 2)`, an empty interval: it requires no payload dereference and its boundary may be one past the input object.

The parser allocates no heap memory, copies no payload, and does not mutate the input. The caller keeps the original input alive and its contents suitable for interpreting the view. An offset returned for a suffix pointer is relative to that suffix; a sequence caller adds its current position to obtain an offset in the original buffer.

There is no output-capacity argument because the function returns one result by value. A future sequence layer that stores a bounded array of records must define and enforce its own output-capacity contract.

A whole-sequence caller begins at position zero, calls only while bytes remain, advances only after `TLV_OK` with positive `consumed`, and stops at the first error. Reaching the input length means successful completion. This accepts an empty sequence without calling the function; calling `baseline_tlv_parse_one` on empty input still returns `TLV_TRUNCATED_HEADER`.

## Independent reference relation

Let `b` be an immutable byte sequence of length `n`. All quantities below use mathematical integers, not wrapping C arithmetic. A valid whole sequence has some integer `k >= 0` and boundaries `p_0, ..., p_k` such that:

- `p_0 = 0` and `p_k = n`.
- For every `0 <= i < k`, `p_i + 2 <= n`, `L_i = b[p_i + 1]`, and `p_{i+1} = p_i + 2 + L_i <= n`.
- Record `i` has type `b[p_i]`, length `L_i`, absolute value offset `p_i + 2`, and payload `b[p_i + 2 : p_{i+1}]`.

For `n = 0`, choose `k = 0`. Positive record sizes make boundaries strictly increase and give at most `floor(n / 2)` records. This relation preserves duplicates and order by construction.

For a single-record call, the independent reference says HEADER iff `n < 2`; otherwise VALUE iff `2 + b[1] > n`; otherwise success with type `b[0]`, length `b[1]`, offset 2, and consumed `2 + b[1]`. Success checks only the first boundary, not whether the suffix satisfies the whole-sequence relation. Every failure has the zero-field result above.

Reference checks must derive expected boundaries and decoded fields directly from these definitions. They must not call the parser, reuse its helpers, or use its returned `consumed` as the expected boundary.

## Choice and feasibility

The table records the Week 1 baseline decision. The primary existing-parser
study now uses Osmocom, as specified in [upstream-contract.md](upstream-contract.md).

| Candidate | Relevant behavior | Decision |
|---|---|---|
| Self-defined TLV8 and self-authored C | Uniform two-byte header, ordered duplicates, offset views, no external dependency | Selected: a small explicit contract keeps Week 1 implementation and CBMC modeling manageable |
| DHCP options | RFC 2132 sections 3.1–3.2 give PAD (0) and END (255) single-byte encodings; RFC 3396 requires repeated option contents to be concatenated before processing | A useful real protocol comparison, but would add special encodings and semantic obligations |
| Osmocom `tlv_parse_one` | Configurable formats and pointer views; source includes Osmocom core/GSM headers. Its sequence API stores entries by tag; `tlv_parse2` uses bounded per-tag occurrence slots and drops excess occurrences | Reuse is feasible for a broader protocol study, but adapting its build/configuration and output semantics exceeds the selected minimal scope |

The comparison is based on [RFC 2132](https://www.rfc-editor.org/rfc/rfc2132), [RFC 3396](https://www.rfc-editor.org/rfc/rfc3396), and the upstream [Osmocom parser source](https://github.com/osmocom/libosmocore/blob/master/src/gsm/tlv_parser.c) and [API documentation](https://downloads.osmocom.org/api/latest/libosmocore/gsm/html/group__tlv.html), inspected on 2026-11-04. These differences are scope tradeoffs, not claims of discovered defects in those implementations. Later fault experiments will identify deliberately seeded project faults as such.

## Verification scope

Week 1 establishes native edge cases and a bounded CBMC smoke harness. Proposed input bounds are 8 and 16 bytes, including length zero, with every present byte unconstrained over 0–255. A bound on input length must not silently restrict header type, declared length, or payload byte values.

The harness must use an input object of exactly the logical nonzero input length, or an equivalently explicit logical-read check. A larger backing array alone permits reads beyond `input_len` to evade object-bounds checks. Zero-length cases must cover NULL and a valid non-NULL pointer without dereferencing either.

Obligations include memory safety, error precedence and zeroed failure fields, exact success fields and consumption, payload interval bounds, and input preservation. Native tests for a 255-byte payload exercise the maximum record size but do not constitute a CBMC proof for 257-byte inputs. Report each verified bound explicitly.

Safety assertions and unwinding assertions belong in the proof run; coverage/reachability goals belong in a separate cover run. A successful cover run does not prove safety, and passing safety assertions with insufficient unwinding does not establish the claimed bounded result. Record the tool version, flags, bounds, runtime, and outcome in the measured Week 1 report. Basic reference checks may begin now; broader single-record proofs are Week 2 work, and sequence conformance is Week 3 work.
