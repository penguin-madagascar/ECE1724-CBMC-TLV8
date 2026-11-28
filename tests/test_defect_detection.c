/* Native sensitivity checks for the TLV8 contract. Negative cases change an
 * observation only after the unmodified parser passes on the same bytes. */
#include "study.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum parser_api { PARSE_ONE, PARSE_SEQUENCE, PARSE_WRAPPER };
struct fixture {
    const char *name;
    const uint8_t *data;
    size_t size;
    enum parser_api api;
    unsigned capacity;
};

static const uint8_t truncated[] = {42};
static const uint8_t two_records[] = {42, 1, 11, 43, 1, 22};
static const uint8_t two_duplicates[] = {42, 1, 11, 42, 1, 22};
static const uint8_t empty_value[] = {42, 0, 43, 1, 7};
static const uint8_t three_duplicates[] = {42, 1, 11, 42, 1, 22, 42, 1, 33};

enum fixture_id {
    TRUNCATED, FIRST_RECORD, BOTH_RECORDS, DUPLICATE_K1, DUPLICATE_WRAPPER,
    EMPTY_VS_MISSING, DUPLICATE_K2
};
static const struct fixture fixtures[] = {
    [TRUNCATED] = {"truncated_header", truncated, sizeof truncated, PARSE_ONE, 0},
    [FIRST_RECORD] = {"consumption_first_record", two_records, sizeof two_records, PARSE_ONE, 0},
    [BOTH_RECORDS] = {"consumption_two_records", two_records, sizeof two_records, PARSE_SEQUENCE, 1},
    [DUPLICATE_K1] = {"duplicate_k1", two_duplicates, sizeof two_duplicates, PARSE_SEQUENCE, 1},
    [DUPLICATE_WRAPPER] = {"duplicate_k1_parse_api", two_duplicates, sizeof two_duplicates, PARSE_WRAPPER, 1},
    [EMPTY_VS_MISSING] = {"empty_vs_missing", empty_value, sizeof empty_value, PARSE_SEQUENCE, 1},
    [DUPLICATE_K2] = {"duplicate_k2", three_duplicates, sizeof three_duplicates, PARSE_SEQUENCE, 2},
};

struct observation {
    int result;
    uint8_t tag;
    uint16_t length;
    const uint8_t *value;
    struct tlv_parsed parsed[2];
};

static void observe(const struct fixture *f, const uint8_t *wire, struct observation *out)
{
    const struct tlv_definition *definition = study_definition(STUDY_TLV8);
    if (f->api == PARSE_ONE) {
        out->tag = (uint8_t)~wire[0];
        out->length = UINT16_MAX;
        out->value = wire;
        out->result = tlv_parse_one(&out->tag, &out->length, &out->value,
                                    definition, wire, (int)f->size);
        return;
    }
    /* Distinct, valid sentinels expose a parser that forgets to clear a slot. */
    for (unsigned slot = 0; slot < f->capacity; ++slot) {
        for (unsigned tag = 0; tag < 256; ++tag) {
            out->parsed[slot].lv[tag].val = wire;
            out->parsed[slot].lv[tag].len = UINT16_MAX;
        }
    }
    if (f->api == PARSE_WRAPPER)
        out->result = tlv_parse(out->parsed, definition, wire, (int)f->size, 0, 0);
    else
        out->result = tlv_parse2(out->parsed, (int)f->capacity, definition, wire,
                                 (int)f->size, 0, 0);
}

/* IDs match the individual assertions in verification/upstream_harness.c. */
static const char one_status[] = "harness_one.assertion.1";
static const char sequence_status[] = "harness_sequence.assertion.1";
static const char sequence_offset[] = "harness_sequence.assertion.2";
static const char sequence_length[] = "harness_sequence.assertion.3";

static const char *mismatch(const struct fixture *f, const uint8_t *wire,
                            const struct observation *out)
{
    if (memcmp(wire, f->data, f->size) != 0)
        return "check_input.assertion.1";
    if (f->api == PARSE_ONE) {
        struct reference_record expected = reference_one(STUDY_TLV8, f->data, f->size);
        if (out->result != expected.result)
            return one_status;
        if (out->result < 0)
            return NULL;
        if (out->tag != expected.tag)
            return "harness_one.assertion.2";
        if (out->length != expected.length)
            return "harness_one.assertion.3";
        if (out->value != wire + expected.value_offset)
            return "harness_one.assertion.4";
        return NULL;
    }
    for (unsigned slot = 0; slot < f->capacity; ++slot) {
        for (unsigned tag = 0; tag < 256; ++tag) {
            struct reference_sequence expected = reference_sequence(
                STUDY_TLV8, f->data, f->size, (uint8_t)tag, slot);
            if (out->result != expected.result)
                return sequence_status;
            if (out->result < 0)
                return NULL;
            const struct tlv_p_entry *entry = &out->parsed[slot].lv[tag];
            const uint8_t *value = expected.present ? wire + expected.value_offset : NULL;
            if (entry->val != value)
                return sequence_offset;
            if (entry->len != expected.length)
                return sequence_length;
        }
    }
    return NULL;
}

enum change { SET_RESULT, SET_OFFSET, SET_LENGTH, SWAP_SLOTS };
struct negative_case {
    const char *name;
    enum fixture_id fixture;
    const char *property;
    enum change change;
    int replacement; /* SET_OFFSET uses -1 for an absent value. */
    unsigned slot;
    uint8_t tag;
};

static const struct negative_case negatives[] = {
    {"truncated_header_failure_as_success", TRUNCATED, one_status, SET_RESULT, 0, 0, 0},
    {"consumption_one_plus1", FIRST_RECORD, one_status, SET_RESULT, 4, 0, 0},
    {"consumption_one_minus1", FIRST_RECORD, one_status, SET_RESULT, 2, 0, 0},
    {"consumption_second_start_plus1", BOTH_RECORDS, sequence_offset, SET_OFFSET, 6, 0, 43},
    {"consumption_second_start_minus1", BOTH_RECORDS, sequence_offset, SET_OFFSET, 4, 0, 43},
    {"duplicate_k1_second_value_retained", DUPLICATE_K1, sequence_offset, SET_OFFSET, 5, 0, 42},
    {"duplicate_k1_count_one", DUPLICATE_K1, sequence_status, SET_RESULT, 1, 0, 0},
    {"empty_value_reported_absent", EMPTY_VS_MISSING, sequence_offset, SET_OFFSET, -1, 0, 42},
    {"missing_tag_reported_empty", EMPTY_VS_MISSING, sequence_offset, SET_OFFSET, 5, 0, 44},
    {"empty_value_length_one", EMPTY_VS_MISSING, sequence_length, SET_LENGTH, 1, 0, 42},
    {"missing_tag_length_one", EMPTY_VS_MISSING, sequence_length, SET_LENGTH, 1, 0, 44},
    {"duplicate_k2_third_overwrites_slot1", DUPLICATE_K2, sequence_offset, SET_OFFSET, 8, 1, 42},
    {"duplicate_k2_third_overwrites_slot0", DUPLICATE_K2, sequence_offset, SET_OFFSET, 8, 0, 42},
    {"duplicate_k2_slots_swapped", DUPLICATE_K2, sequence_offset, SWAP_SLOTS, 0, 0, 42},
    {"duplicate_k2_count_two", DUPLICATE_K2, sequence_status, SET_RESULT, 2, 0, 0},
};

static void change_observation(const struct negative_case *test, const uint8_t *wire,
                               struct observation *out)
{
    switch (test->change) {
    case SET_RESULT:
        out->result = test->replacement;
        break;
    case SET_OFFSET:
        if (test->replacement < -1 ||
            (test->replacement >= 0 && (size_t)test->replacement > fixtures[test->fixture].size))
            abort();
        out->parsed[test->slot].lv[test->tag].val =
            test->replacement == -1 ? NULL : wire + test->replacement;
        break;
    case SET_LENGTH:
        out->parsed[test->slot].lv[test->tag].len = (uint16_t)test->replacement;
        break;
    case SWAP_SLOTS: {
        struct tlv_p_entry first = out->parsed[0].lv[test->tag];
        out->parsed[0].lv[test->tag] = out->parsed[1].lv[test->tag];
        out->parsed[1].lv[test->tag] = first;
        break;
    }
    }
}

static bool run_case(const struct fixture *f, const struct negative_case *negative)
{
    uint8_t *wire = malloc(f->size);
    if (wire == NULL)
        abort();
    memcpy(wire, f->data, f->size);
    struct observation actual;
    observe(f, wire, &actual);
    const char *property = mismatch(f, wire, &actual);
    bool passed = property == NULL;
    if (negative == NULL) {
        if (passed)
            printf("CASE %s CONTROL PASS\n", f->name);
        else
            printf("CASE %s CONTROL FAIL %s\n", f->name, property);
    } else if (!passed) {
        printf("CASE %s NEGATIVE MISSED expected=%s observed=baseline:%s\n",
               negative->name, negative->property, property);
    } else {
        change_observation(negative, wire, &actual);
        property = mismatch(f, wire, &actual);
        passed = property != NULL && strcmp(property, negative->property) == 0;
        if (passed)
            printf("CASE %s NEGATIVE DETECTED %s expected=%s\n",
                   negative->name, property, negative->property);
        else
            printf("CASE %s NEGATIVE MISSED expected=%s observed=%s\n",
                   negative->name, negative->property, property ? property : "none");
    }
    free(wire);
    return passed;
}

int main(int argc, char **argv)
{
    size_t controls = 0, negative_count = 0, failures = 0;
    if (argc == 2 && strcmp(argv[1], "control") == 0) {
        controls = sizeof fixtures / sizeof fixtures[0];
        for (size_t i = 0; i < controls; ++i)
            failures += !run_case(&fixtures[i], NULL);
    } else if (argc == 2 && strcmp(argv[1], "negative") == 0) {
        negative_count = sizeof negatives / sizeof negatives[0];
        for (size_t i = 0; i < negative_count; ++i)
            failures += !run_case(&fixtures[negatives[i].fixture], &negatives[i]);
    } else {
        fprintf(stderr, "usage: %s control|negative\n", argv[0]);
        return 2;
    }
    printf("SUMMARY control=%zu negative=%zu failures=%zu\n", controls, negative_count, failures);
    return failures ? EXIT_FAILURE : EXIT_SUCCESS;
}
