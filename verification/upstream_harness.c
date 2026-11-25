#include "study.h"

#include <stdlib.h>

#ifndef STUDY_PROFILE
#define STUDY_PROFILE 0
#endif
#ifndef MAX_INPUT
#define MAX_INPUT 16
#endif
#ifndef CAPACITY
#define CAPACITY 1
#endif
#ifndef BOUNDARY_CASE
#define BOUNDARY_CASE 0
#endif

_Static_assert(STUDY_PROFILE == 0 || STUDY_PROFILE == 1, "known profile");
_Static_assert(CAPACITY == 1 || CAPACITY == 2, "capacity one or two");
_Static_assert(BOUNDARY_CASE >= 0 && BOUNDARY_CASE <= 5, "known boundary");

#ifdef EXACT_LENGTH
_Static_assert(EXACT_LENGTH >= 0 && EXACT_LENGTH <= MAX_INPUT, "length within bound");
#if BOUNDARY_CASE == 1
_Static_assert(STUDY_PROFILE == 0 && CAPACITY == 1 && MAX_INPUT == 257,
               "single-record TLV255 partition requires TLV8, capacity 1 and bound 257");
_Static_assert(EXACT_LENGTH == 256 || EXACT_LENGTH == 257, "TLV255 partition length");
#if defined(QUERY_SLOT) || defined(EMPTY_NULL)
#error Single-record TLV255 partitions split by length only
#endif
#elif BOUNDARY_CASE == 4
_Static_assert(STUDY_PROFILE == 1 && CAPACITY == 1 && MAX_INPUT == 133,
               "TvLV128 + TV partition requires NS IPv4, capacity 1 and bound 133");
_Static_assert(EXACT_LENGTH == 132 || EXACT_LENGTH == 133, "TvLV128 + TV partition length");
#if defined(QUERY_SLOT) || defined(EMPTY_NULL)
#error TvLV128 + TV partitions split by length only
#endif
#else
_Static_assert(BOUNDARY_CASE == 0, "other partitions require arbitrary inputs");
#endif
#endif
#ifdef QUERY_SLOT
#ifndef EXACT_LENGTH
#error QUERY_SLOT requires EXACT_LENGTH
#endif
_Static_assert(QUERY_SLOT >= 0 && QUERY_SLOT < CAPACITY, "query slot within capacity");
#endif
#ifdef EMPTY_NULL
#ifndef EXACT_LENGTH
#error EMPTY_NULL requires EXACT_LENGTH
#endif
_Static_assert(EXACT_LENGTH == 0, "null partition requires empty input");
_Static_assert(EMPTY_NULL == 0 || EMPTY_NULL == 1, "known null partition");
#endif

extern size_t nondet_size_t(void);
extern uint8_t nondet_uint8_t(void);
extern unsigned nondet_unsigned(void);
extern bool nondet_bool(void);

#ifdef ENABLE_COVERAGE
#define COVER(condition) __CPROVER_cover(condition)
#else
#define COVER(condition) ((void)0)
#endif

static uint8_t *make_input(size_t *length, uint8_t *original)
{
#ifdef EXACT_LENGTH
    size_t len = EXACT_LENGTH;
#else
    size_t len = nondet_size_t();
    __CPROVER_assume(len <= MAX_INPUT);
#endif
#if BOUNDARY_CASE == 1
    __CPROVER_assume(len == 256 || len == 257);
#elif BOUNDARY_CASE == 2
    __CPROVER_assume(len == 128 || len == 129);
#elif BOUNDARY_CASE == 3
    __CPROVER_assume(len == 130 || len == 131);
#elif BOUNDARY_CASE == 4
    __CPROVER_assume(len == 132 || len == 133);
#elif BOUNDARY_CASE == 5
    __CPROVER_assume(len >= 4 && len <= 8);
#endif
    uint8_t *input = NULL;
#if !defined(EMPTY_NULL) || EMPTY_NULL == 0
#ifdef EMPTY_NULL
    {
#else
    if (len != 0 || nondet_bool()) {
#endif
        input = malloc(len);
        __CPROVER_assume(input != NULL);
    }
#endif
    for (size_t i = 0; i < len; ++i) {
        input[i] = nondet_uint8_t();
        original[i] = input[i];
    }
#if BOUNDARY_CASE == 1
    __CPROVER_assume(input[1] == 255);
#elif BOUNDARY_CASE == 2
    __CPROVER_assume(input[0] <= 6 && input[1] == 255);
#elif BOUNDARY_CASE == 3 || BOUNDARY_CASE == 4
    __CPROVER_assume(input[0] <= 6 && input[1] == 0 && input[2] == 128);
#if BOUNDARY_CASE == 4
    __CPROVER_assume(input[131] == 10);
#endif
#elif BOUNDARY_CASE == 5
    __CPROVER_assume(input[0] == 42);
    __CPROVER_assume(input[1] <= 2);
    size_t second = 2 + (size_t)input[1];
    __CPROVER_assume(second + 2 <= len);
    __CPROVER_assume(input[second] == input[0]);
    __CPROVER_assume(input[second + 1] <= 2);
    __CPROVER_assume(second + 2 + (size_t)input[second + 1] == len);
#endif
    __CPROVER_input("case_len", len);
    __CPROVER_input("case_null", input == NULL);
    __CPROVER_input("case_capacity", (unsigned)CAPACITY);
    for (size_t i = 0; i < len; ++i)
        __CPROVER_input("case_byte", i, input[i]);
    *length = len;
    return input;
}

static void check_input(const uint8_t *input, const uint8_t *original, size_t len)
{
    for (size_t i = 0; i < len; ++i)
        __CPROVER_assert(input[i] == original[i], "input bytes are preserved");
}

void harness_one(void)
{
    uint8_t original[MAX_INPUT > 0 ? MAX_INPUT : 1];
    size_t len;
    uint8_t *input = make_input(&len, original);
    struct reference_record expected = reference_one(STUDY_PROFILE, original, len);
    uint8_t tag;
    uint16_t value_length;
    const uint8_t *value;

cover_one_call:
    COVER(true);
    int result = tlv_parse_one(&tag, &value_length, &value,
                               study_definition(STUDY_PROFILE), input, (int)len);
cover_one_return:
    COVER(true);
    __CPROVER_assert(result == expected.result, "one: exact status and consumption");
    if (result >= 0) {
        __CPROVER_assert(tag == expected.tag, "one: encoded tag");
        __CPROVER_assert(value_length == expected.length, "one: payload length");
        __CPROVER_assert(value == input + expected.value_offset,
                         "one: payload starts at exact wire offset");
    }
    check_input(input, original, len);
cover_one_success:
    COVER(result >= 0);
#if BOUNDARY_CASE == 0
cover_one_header:
    COVER(result == -1);
#endif
cover_one_value:
    COVER(result == -2);
#if STUDY_PROFILE == 1 && BOUNDARY_CASE == 0
cover_one_unknown:
    COVER(result == -3);
#endif
#if BOUNDARY_CASE == 0
cover_one_empty_null:
    COVER(len == 0 && input == NULL);
cover_one_empty_nonnull:
    COVER(len == 0 && input != NULL);
cover_one_zero:
    COVER(result >= 0 && value_length == 0);
cover_one_nonzero:
    COVER(result >= 0 && value_length > 0);
cover_one_suffix:
    COVER(result >= 0 && (size_t)result < len);
#if STUDY_PROFILE == 1
cover_one_long_header:
    COVER(len == 2 && original[0] <= 6 && original[1] < 128 && result == -1);
cover_one_short_tvlv:
    COVER(result >= 0 && tag <= 6 && original[1] >= 128);
cover_one_long_tvlv:
    COVER(result >= 0 && tag <= 6 && original[1] < 128);
cover_one_fixed:
    COVER(result >= 0 && tag >= 7 && tag <= 9);
cover_one_tv:
    COVER(result >= 0 && tag == 10);
cover_one_ipv4:
    COVER(result >= 0 && tag == 11);
#endif
#endif
    free(input);
}

#if !defined(EXACT_LENGTH) || BOUNDARY_CASE != 1
void harness_sequence(void)
{
    uint8_t original[MAX_INPUT > 0 ? MAX_INPUT : 1];
    size_t len;
    uint8_t *input = make_input(&len, original);
#if BOUNDARY_CASE == 5
    /* Directed duplicate smoke checks tag42; arbitrary cases quantify all tags. */
    uint8_t query_tag = 42;
#else
    uint8_t query_tag = nondet_uint8_t();
#endif
#ifdef QUERY_SLOT
    unsigned query_slot = QUERY_SLOT;
#else
    unsigned query_slot = nondet_unsigned();
    __CPROVER_assume(query_slot < CAPACITY);
#endif
    struct reference_sequence expected = reference_sequence(
        STUDY_PROFILE, original, len, query_tag, query_slot);
    struct tlv_parsed parsed[CAPACITY];

cover_sequence_call:
    COVER(true);
    int result = tlv_parse2(parsed, CAPACITY, study_definition(STUDY_PROFILE),
                            input, (int)len, 0, 0);
cover_sequence_return:
    COVER(true);
    __CPROVER_assert(result == expected.result,
                     "sequence: exact status and count including dropped records");
    if (result >= 0) {
        const struct tlv_p_entry *entry = &parsed[query_slot].lv[query_tag];
        const uint8_t *expected_value = expected.present
            ? input + expected.value_offset : NULL;
        __CPROVER_assert(entry->val == expected_value,
                         "sequence: first K occurrence offsets and absent slots");
        __CPROVER_assert(entry->len == expected.length,
                         "sequence: first K occurrence lengths and absent slots");
    }
    check_input(input, original, len);
cover_sequence_success:
    COVER(result >= 0);
#if BOUNDARY_CASE == 0
cover_sequence_header:
    COVER(result == -1);
cover_sequence_value:
    COVER(result == -2);
#if STUDY_PROFILE == 1
cover_sequence_unknown:
    COVER(result == -3);
#endif
cover_sequence_empty_null:
    COVER(len == 0 && input == NULL);
cover_sequence_empty_nonnull:
    COVER(len == 0 && input != NULL);
cover_sequence_one:
    COVER(result == 1);
cover_sequence_first_error:
    COVER(result < 0 && expected.completed_records == 0);
cover_sequence_prefix_error:
    COVER(result < 0 && expected.completed_records > 0);
cover_sequence_multiple:
    COVER(result >= 2);
#if STUDY_PROFILE == 1
cover_sequence_mixed:
    COVER(result >= 2 && expected.encoding_mask != 0 &&
          (expected.encoding_mask & (expected.encoding_mask - 1)) != 0);
#endif
#endif
#if BOUNDARY_CASE == 0 || BOUNDARY_CASE == 5
cover_sequence_duplicate:
    COVER(result >= 0 && expected.occurrences >= 2);
#if BOUNDARY_CASE == 0 || CAPACITY == 1
cover_sequence_dropped:
    COVER(result >= 0 && expected.occurrences > CAPACITY);
#endif
#if CAPACITY == 2
cover_sequence_second_slot:
    COVER(result >= 0 && query_slot == 1 && expected.present);
#endif
#endif
#if BOUNDARY_CASE >= 1 && BOUNDARY_CASE <= 4
cover_sequence_truncated:
    COVER(result == -2);
#endif
    free(input);
}
#endif
