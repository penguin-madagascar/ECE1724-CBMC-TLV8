#include "study.h"
#include <string.h>

#ifndef MAX_PAYLOAD
#define MAX_PAYLOAD 127
#endif

_Static_assert(MAX_PAYLOAD > 0 && MAX_PAYLOAD <= 127, "short-form payload range");
enum { TV_TAG = 0x0a };

#ifdef TVLV_NATIVE
#include <assert.h>
#define CHECK(test, message) assert(test)
#define ALLOCATED(test) assert(test)
#else
extern uint8_t nondet_uint8_t(void);
#define CHECK(test, message) __CPROVER_assert(test, message)
#define ALLOCATED(test) __CPROVER_assume(test)
#endif

/* Each decoding is checked against the original bytes shared by the pair. */
static int check_form(uint8_t tag, uint8_t length, const uint8_t *payload,
                      bool long_form, bool with_tv, uint8_t tv_value,
                      uint8_t query_tag, uint8_t byte_index)
{
    const size_t header = long_form ? 3u : 2u;
    const size_t consumed = header + length;
    const size_t size = consumed + (with_tv ? 2u : 0u);
    uint8_t *wire = malloc(size);
    ALLOCATED(wire != NULL);
    wire[0] = tag;
    if (long_form) {
        wire[1] = 0;
        wire[2] = length;
    } else {
        wire[1] = (uint8_t)(0x80u | length);
    }
    if (length != 0)
        memcpy(wire + header, payload, length);
    if (with_tv) {
        wire[consumed] = TV_TAG;
        wire[consumed + 1] = tv_value;
    }

    const struct tlv_definition *definition = study_definition(STUDY_NS_IPV4);
    const uint8_t *value = NULL;
    uint16_t value_length = 0;
    int result;
    if (with_tv) {
        struct tlv_parsed parsed;
        result = tlv_parse2(&parsed, 1, definition, wire, (int)size, 0, 0);
        CHECK(result == 2, "pair: sequence retains two distinct records and counts both");
        if (result >= 0) {
            value = parsed.lv[tag].val;
            value_length = parsed.lv[tag].len;
            const struct tlv_p_entry tail = parsed.lv[TV_TAG];
            CHECK(tail.val == wire + consumed + 1 && tail.len == 1,
                  "pair: following TV has its expected offset and length");
            CHECK(tail.val[0] == tv_value, "pair: following TV value is preserved");
            if (query_tag != tag && query_tag != TV_TAG) {
                CHECK(parsed.lv[query_tag].val == NULL && parsed.lv[query_tag].len == 0,
                      "pair: every other tag is absent");
            }
        }
    } else {
        uint8_t decoded_tag = 0xff;
        result = tlv_parse_one(&decoded_tag, &value_length, &value, definition, wire, (int)size);
        CHECK(result == (int)consumed, "pair: single record consumes its complete wire size");
        if (result >= 0)
            CHECK(decoded_tag == tag, "pair: decoded tag matches the shared tag");
    }
    if (result >= 0) {
        CHECK(value_length == length, "pair: decoded length matches the shared length");
        CHECK(value == wire + header, "pair: payload starts at this form's header boundary");
#ifdef TVLV_NATIVE
        (void)byte_index;
        if (length != 0)
            CHECK(memcmp(value, payload, length) == 0, "pair: decoded bytes match the common payload");
#else
        if (byte_index < length)
            CHECK(value[byte_index] == payload[byte_index], "pair: decoded bytes match the common payload");
#endif
    }
    free(wire);
    return result;
}

void check_tvlv_pair(uint8_t tag, uint8_t length, const uint8_t *payload,
                     bool with_tv, uint8_t tv_value, uint8_t query_tag)
{
#ifdef TVLV_NATIVE
    const uint8_t byte_index = 0;  /* The native build compares the complete payload. */
#else
    const uint8_t byte_index = nondet_uint8_t();
#endif
    int short_result = check_form(tag, length, payload, false, with_tv, tv_value, query_tag, byte_index);
    int long_result = check_form(tag, length, payload, true, with_tv, tv_value, query_tag, byte_index);
    if (with_tv) {
        CHECK(short_result == long_result, "pair: sequence counts agree");
    } else {
        CHECK((long long)long_result - short_result == 1,
              "pair: long form consumes one additional byte");
    }
#ifdef ENABLE_COVERAGE
    bool decoded = short_result >= 0 && long_result >= 0;
cover_pair_empty:
    __CPROVER_cover(decoded && length == 0);
cover_pair_maximum:
    __CPROVER_cover(decoded && length == MAX_PAYLOAD);
cover_pair_last_byte:
    __CPROVER_cover(decoded && length == MAX_PAYLOAD && byte_index == MAX_PAYLOAD - 1);
cover_pair_first_tag:
    __CPROVER_cover(decoded && tag == 0);
cover_pair_last_tag:
    __CPROVER_cover(decoded && tag == 6);
#endif
}

#ifndef TVLV_NATIVE
static void symbolic_pair(bool with_tv)
{
    uint8_t tag = nondet_uint8_t();
    __CPROVER_assume(tag <= 6);
    uint8_t length = nondet_uint8_t();
    __CPROVER_assume(length <= MAX_PAYLOAD);
    uint8_t payload[MAX_PAYLOAD];
    __CPROVER_havoc_object(payload);
    check_tvlv_pair(tag, length, payload, with_tv, nondet_uint8_t(), nondet_uint8_t());
}

void harness_tvlv_one(void)
{
    symbolic_pair(false);
}

void harness_tvlv_sequence(void)
{
    symbolic_pair(true);
}
#endif
