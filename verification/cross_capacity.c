#include "study.h"

#include <string.h>

#ifndef TAG_PATTERN
#error Select a tag equality pattern from 0 through 4
#endif
_Static_assert(TAG_PATTERN >= 0 && TAG_PATTERN <= 4, "known tag equality pattern");

extern uint8_t nondet_uint8_t(void);

#ifdef ENABLE_COVERAGE
#define COVER(condition) __CPROVER_cover(condition)
#else
#define COVER(condition) ((void)0)
#endif

void harness_cross_capacity(void)
{
    uint8_t tag0 = nondet_uint8_t();
#if TAG_PATTERN == 0  /* ABC */
    uint8_t tag1 = nondet_uint8_t();
    uint8_t tag2 = nondet_uint8_t();
    __CPROVER_assume(tag0 != tag1 && tag0 != tag2 && tag1 != tag2);
#elif TAG_PATTERN == 1  /* AAB */
    uint8_t tag1 = tag0;
    uint8_t tag2 = nondet_uint8_t();
    __CPROVER_assume(tag0 != tag2);
#elif TAG_PATTERN == 4  /* AAA */
    uint8_t tag1 = tag0;
    uint8_t tag2 = tag0;
#else  /* ABA or ABB */
    uint8_t tag1 = nondet_uint8_t();
    __CPROVER_assume(tag0 != tag1);
#if TAG_PATTERN == 2  /* ABA */
    uint8_t tag2 = tag0;
#else  /* ABB */
    uint8_t tag2 = tag1;
#endif
#endif
    uint8_t query_tag = nondet_uint8_t();
    const uint8_t original[] = {
        tag0, 1, nondet_uint8_t(),
        tag1, 1, nondet_uint8_t(),
        tag2, 2, nondet_uint8_t(), nondet_uint8_t(),
    };
    uint8_t wire[sizeof original];
    memcpy(wire, original, sizeof wire);

    /* Read the expected entries directly from the declared record layout. */
    const struct tlv_p_entry first_record = {.val = wire + 2, .len = 1};
    const struct tlv_p_entry middle_record = {.val = wire + 5, .len = 1};
    const struct tlv_p_entry last_record = {.val = wire + 8, .len = 2};
    struct tlv_p_entry first = {0};
    struct tlv_p_entry second = {0};
    if (query_tag == tag0) {
        first = first_record;
        if (query_tag == tag1)
            second = middle_record;
        else if (query_tag == tag2)
            second = last_record;
    } else if (query_tag == tag1) {
        first = middle_record;
        if (query_tag == tag2)
            second = last_record;
    } else if (query_tag == tag2) {
        first = last_record;
    }

    const struct tlv_definition *definition = study_definition(STUDY_TLV8);
    struct tlv_parsed k1[1];
    struct tlv_parsed k2[2];
    int count1 = tlv_parse2(k1, 1, definition, wire, sizeof wire, 0, 0);
    __CPROVER_assert(memcmp(wire, original, sizeof wire) == 0, "capacity: K1 preserves input");
    int count2 = tlv_parse2(k2, 2, definition, wire, sizeof wire, 0, 0);
    __CPROVER_assert(memcmp(wire, original, sizeof wire) == 0, "capacity: K2 preserves input");
    __CPROVER_assert(count1 == 3 && count2 == 3, "capacity: both calls count three records");

    const struct tlv_p_entry one = k1[0].lv[query_tag];
    const struct tlv_p_entry two_first = k2[0].lv[query_tag];
    const struct tlv_p_entry two_second = k2[1].lv[query_tag];
    __CPROVER_assert(one.val == first.val && one.len == first.len,
                     "capacity: K1 gives the first occurrence or absence");
    __CPROVER_assert(two_first.val == one.val && two_first.len == one.len,
                     "capacity: first slots agree in pointer and length");
    __CPROVER_assert(two_second.val == second.val && two_second.len == second.len,
                     "capacity: K2 gives the second occurrence or absence");

cover_query_first:
    COVER(query_tag == tag0);
cover_query_absent:
    COVER(query_tag != tag0 && query_tag != tag1 && query_tag != tag2);
cover_complete:
    COVER(count1 == 3 && count2 == 3);
#if TAG_PATTERN != 0
cover_query_second_retained:
    COVER(second.val != NULL && two_second.val == second.val && two_second.len == second.len);
#endif
}
