#include "tlv.h"

#include <stdbool.h>
#include <stdlib.h>

#ifndef MAX_INPUT
#define MAX_INPUT 16
#endif

extern size_t nondet_size_t(void);
extern uint8_t nondet_uint8_t(void);
extern bool nondet_bool(void);

#ifdef ENABLE_COVERAGE
#define COVER(condition) __CPROVER_cover(condition)
#else
#define COVER(condition) ((void)0)
#endif

void harness(void)
{
    size_t len = nondet_size_t();
    __CPROVER_assume(len <= MAX_INPUT);

    uint8_t *input = NULL;
    if (len != 0 || nondet_bool()) {
        input = malloc(len);
        __CPROVER_assume(input != NULL);
    }

    uint8_t original[MAX_INPUT > 0 ? MAX_INPUT : 1];
    for (size_t i = 0; i < len; ++i) {
        original[i] = nondet_uint8_t();
        input[i] = original[i];
    }

    /* The oracle describes the complete encoded record's required size. */
    bool has_header = len >= 2;
    size_t encoded_size = has_header ? 2 + (size_t)original[1] : 0;
    bool complete_record = has_header && encoded_size <= len;
    bool truncated_value = has_header && encoded_size > len;

cover_parser_call:
    COVER(1 == 1);
    struct tlv_result result = baseline_tlv_parse_one(input, len);
cover_normal_return:
    COVER(1 == 1);

    __CPROVER_assert((result.status == TLV_TRUNCATED_HEADER) == !has_header,
        "header truncation iff fewer than two input bytes");
    __CPROVER_assert((result.status == TLV_TRUNCATED_VALUE) == truncated_value,
        "value truncation iff declared record exceeds available bytes");
    __CPROVER_assert((result.status == TLV_OK) == complete_record,
        "success iff the complete declared record is available");

    if (complete_record) {
        __CPROVER_assert(result.record.type == original[0],
            "success preserves the encoded type");
        __CPROVER_assert(result.record.length == original[1],
            "success preserves the encoded payload length");
        __CPROVER_assert(result.record.value_offset == 2,
            "success value begins immediately after the header");
        __CPROVER_assert(result.consumed == encoded_size,
            "success consumes exactly one encoded record");
        __CPROVER_assert(result.record.value_offset <= len,
            "half-open value interval starts within the input");
        __CPROVER_assert(result.record.value_offset
                + (size_t)result.record.length <= len,
            "half-open value interval ends within the input");
        __CPROVER_assert((size_t)result.record.length <= len - 2,
            "success payload fits after the header");
    } else {
        __CPROVER_assert(result.record.type == 0,
            "failure clears the type");
        __CPROVER_assert(result.record.length == 0,
            "failure clears the payload length");
        __CPROVER_assert(result.record.value_offset == 0,
            "failure clears the value offset");
        __CPROVER_assert(result.consumed == 0,
            "failure consumes no bytes");
    }

    for (size_t i = 0; i < len; ++i) {
        __CPROVER_assert(input[i] == original[i],
            "parser leaves every input byte unchanged");
    }

    /* Labels give each reachability goal a stable, readable source name. */
cover_empty_null:
    COVER(len == 0 && input == NULL);
cover_empty_nonnull:
    COVER(len == 0 && input != NULL);
cover_truncated_header:
    COVER(len == 1 && result.status == TLV_TRUNCATED_HEADER);
cover_truncated_value:
    COVER(truncated_value && result.status == TLV_TRUNCATED_VALUE);
cover_success_zero_length:
    COVER(complete_record && original[1] == 0
        && result.status == TLV_OK);
cover_success_nonzero_length:
    COVER(complete_record && original[1] != 0
        && result.status == TLV_OK);
cover_success_trailing_data:
    COVER(complete_record && encoded_size < len
        && result.status == TLV_OK);

    free(input);
}
