# TLV8 format and parser contract

The project's C11 baseline implements a uniform TLV8 format with an explicit contract for every return value. Osmocom's TLV8 profile uses the same wire layout and exposes decoded values through its own API. [Osmocom API contract](upstream-contract.md)

## Wire format

A record is `type:u8 | length:u8 | payload[length]`. Each field before the payload occupies one byte; the unsigned length counts payload bytes only. All 256 type values, including 0 and 255, are legal. A zero-length payload is legal. Payload bytes have no imposed interpretation. Records have no nesting, padding, or terminator. Duplicate types remain separate records in their original order, with no concatenation or replacement.

A whole sequence is zero or more consecutive complete records. The empty sequence is valid. A record occupies between 2 and 257 bytes inclusive; 257 is the two-byte header plus the maximum payload length of 255. A trailing partial header or payload makes a whole sequence invalid.

For example, `00 00 FF 01 AB 00 00` is three ordered records: type 0 with empty payload, type 255 with payload `AB`, and a second type 0 with empty payload.

## Single-record API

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

`baseline_tlv_parse_one` returns a single record by value. Storage for records across multiple calls belongs to the caller.

A whole-sequence caller begins at position zero, calls only while bytes remain, advances only after `TLV_OK` with positive `consumed`, and stops at the first error. Reaching the input length means successful completion. This accepts an empty sequence without calling the function; calling `baseline_tlv_parse_one` on empty input still returns `TLV_TRUNCATED_HEADER`.

## Independent reference relation

Let `b` be an immutable byte sequence of length `n`. All quantities below use mathematical integers, not wrapping C arithmetic. A valid whole sequence has some integer `k >= 0` and boundaries `p_0, ..., p_k` such that:

- `p_0 = 0` and `p_k = n`.
- For every `0 <= i < k`, `p_i + 2 <= n`, `L_i = b[p_i + 1]`, and `p_{i+1} = p_i + 2 + L_i <= n`.
- Record `i` has type `b[p_i]`, length `L_i`, absolute value offset `p_i + 2`, and payload `b[p_i + 2 : p_{i+1}]`.

For `n = 0`, choose `k = 0`. Positive record sizes make boundaries strictly increase and give at most `floor(n / 2)` records. This relation preserves duplicates and order by construction.

For a single-record call, the independent reference says HEADER iff `n < 2`; otherwise VALUE iff `2 + b[1] > n`; otherwise success with type `b[0]`, length `b[1]`, offset 2, and consumed `2 + b[1]`. Success checks only the first boundary, not whether the suffix satisfies the whole-sequence relation. Every failure has the zero-field result above.

Reference checks must derive expected boundaries and decoded fields directly from these definitions. They must not call the parser, reuse its helpers, or use its returned `consumed` as the expected boundary.

## Verification scope

CBMC checked the baseline at input bounds of 8 and 16 bytes. Each bound includes length zero and leaves every present byte unconstrained over 0–255. The harness allocates exactly the declared input length so that an object-bounds check can detect a read past the last byte. Empty inputs include both NULL and non-NULL pointers. [Baseline harness](../verification/harness.c)

The proof checks memory safety, loop unwinding, error precedence, zeroed failure fields, exact decoding and consumption, payload bounds, and input preservation. Separate runs check coverage and assumption reachability. Native baseline tests also exercise the maximum 255-byte payload. The directed CBMC proof at that boundary applies to Osmocom's single-record API. [Baseline results](verification-study.md#baseline-results) · [TLV255 results](verification-study.md#tlv255-results)
