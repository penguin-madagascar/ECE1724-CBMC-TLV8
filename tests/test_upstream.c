#include "study.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned cases;

static void check(int condition, const char *name)
{
    if (!condition) {
        fprintf(stderr, "FAIL: %s\n", name);
        exit(EXIT_FAILURE);
    }
}

#ifndef REFERENCE_ONLY
static void check_tlv_parse(enum study_profile profile,
                            const uint8_t *input, size_t size, const char *name)
{
    struct tlv_parsed parsed;
    int result = tlv_parse(&parsed, study_definition(profile), input,
                           (int)size, 0, 0);
    for (unsigned tag = 0; tag < 256; ++tag) {
        struct reference_sequence expected = reference_sequence(
            profile, input, size, (uint8_t)tag, 0);
        check(result == expected.result, name);
        if (result < 0)
            return;
        const uint8_t *value = expected.present
            ? input + expected.value_offset : NULL;
        check(parsed.lv[tag].val == value, name);
        check(parsed.lv[tag].len == expected.length, name);
    }
}
#endif

static void fixture(const char *name, enum study_profile profile,
                    const uint8_t *data, size_t size, int status,
                    uint16_t length, size_t offset)
{
    struct reference_record expected = reference_one(profile, data, size);
    check(expected.result == status, name);
    if (status >= 0) {
        check(expected.length == length, name);
        check(expected.value_offset == offset, name);
        check(expected.tag == data[0], name);
    }
#ifndef REFERENCE_ONLY
    uint8_t *input = data == NULL ? NULL : malloc(size);
    check(data == NULL || input != NULL, "fixture allocation");
    if (size)
        memcpy(input, data, size);
    check(study_matches_one(profile, input, size), name);
    check(study_matches_sequence(profile, input, size, 1), name);
    check_tlv_parse(profile, input, size, name);
    check(study_matches_sequence(profile, input, size, 2), name);
    check(!size || memcmp(input, data, size) == 0, "input preserved");
    free(input);
#endif
    ++cases;
}

int main(void)
{
    uint8_t empty[1] = {0};
    uint8_t short_header[] = {42};
    uint8_t zero[] = {255, 0};
    uint8_t opaque[] = {42, 3, 0, 255, 7};
    uint8_t suffix[] = {1, 1, 99, 2, 0};
    uint8_t maximum[257] = {128, 255};
    uint8_t short127[129] = {0, 255};
    uint8_t long128[133] = {6, 0, 128};
    uint8_t long_zero[] = {0, 0, 0};
    uint8_t long_small[] = {1, 0, 1, 77};
    uint8_t fixed2[] = {7, 21, 22};
    uint8_t fixed5[] = {11, 1, 2, 3, 4, 5};
    uint8_t tv[] = {10, 255};
    uint8_t unknown[] = {12};
    uint8_t duplicates[] = {42, 1, 11, 42, 1, 22, 42, 1, 33};

    fixture("NULL empty", STUDY_TLV8, NULL, 0, -1, 0, 0);
    fixture("non-NULL empty", STUDY_TLV8, empty, 0, -1, 0, 0);
    fixture("NS NULL empty", STUDY_NS_IPV4, NULL, 0, -1, 0, 0);
    fixture("NS non-NULL empty", STUDY_NS_IPV4, empty, 0, -1, 0, 0);
    fixture("TLV short header", STUDY_TLV8, short_header, 1, -1, 0, 0);
    fixture("TLV zero", STUDY_TLV8, zero, 2, 2, 0, 2);
    fixture("TLV opaque", STUDY_TLV8, opaque, 5, 5, 3, 2);
    fixture("TLV missing payload", STUDY_TLV8, opaque, 4, -2, 0, 0);
    fixture("TLV suffix", STUDY_TLV8, suffix, 5, 3, 1, 2);
    fixture("TLV255 complete", STUDY_TLV8, maximum, 257, 257, 255, 2);
    fixture("TLV255 truncated", STUDY_TLV8, maximum, 256, -2, 0, 0);
    fixture("TvLV127 complete", STUDY_NS_IPV4, short127, 129, 129, 127, 2);
    fixture("TvLV127 truncated", STUDY_NS_IPV4, short127, 128, -2, 0, 0);
    fixture("TvLV128 complete", STUDY_NS_IPV4, long128, 131, 131, 128, 3);
    fixture("TvLV128 truncated", STUDY_NS_IPV4, long128, 130, -2, 0, 0);
    fixture("TvLV long header", STUDY_NS_IPV4, long128, 2, -1, 0, 0);
    fixture("TvLV long zero permitted", STUDY_NS_IPV4, long_zero, 3, 3, 0, 3);
    fixture("TvLV long small permitted", STUDY_NS_IPV4, long_small, 4, 4, 1, 3);
    fixture("NS fixed2", STUDY_NS_IPV4, fixed2, 3, 3, 2, 1);
    fixture("NS fixed2 short", STUDY_NS_IPV4, fixed2, 2, -2, 0, 0);
    fixture("NS fixed5", STUDY_NS_IPV4, fixed5, 6, 6, 5, 1);
    fixture("NS TV", STUDY_NS_IPV4, tv, 2, 2, 1, 1);
    fixture("NS unknown", STUDY_NS_IPV4, unknown, 1, -3, 0, 0);
    for (unsigned tag = 0; tag < 256; ++tag) {
        uint8_t record[] = {(uint8_t)tag, 0};
        fixture("all TLV tags", STUDY_TLV8, record, 2, 2, 0, 2);
    }
    for (unsigned tag = 8; tag <= 9; ++tag) {
        fixed2[0] = (uint8_t)tag;
        fixture("other NS fixed2 tags", STUDY_NS_IPV4, fixed2, 3, 3, 2, 1);
    }
    for (unsigned tag = 12; tag < 256; ++tag) {
        unknown[0] = (uint8_t)tag;
        fixture("all unknown NS tags", STUDY_NS_IPV4, unknown, 1, -3, 0, 0);
    }
    for (unsigned capacity = 1; capacity <= 2; ++capacity) {
        for (unsigned slot = 0; slot < capacity; ++slot) {
            struct reference_sequence sequence = reference_sequence(
                STUDY_TLV8, duplicates, sizeof duplicates, 42, slot);
            check(sequence.result == 3, "duplicates counted including dropped");
            check(sequence.completed_records == 3 && sequence.encoding_mask == 1,
                  "complete TLV sequence classification");
            check(sequence.present && sequence.length == 1,
                  "duplicate length/presence");
            check(sequence.value_offset == 2 + slot * 3, "first K retained");
        }
#ifndef REFERENCE_ONLY
        check(study_matches_sequence(STUDY_TLV8, duplicates, sizeof duplicates,
                                     capacity), "native duplicate table");
        long128[131] = 10;
        long128[132] = 85;
        check(study_matches_sequence(STUDY_NS_IPV4, long128, 133, capacity),
              "long TvLV followed by TV");
        uint8_t *truncated = malloc(132);
        check(truncated != NULL, "truncated sequence allocation");
        memcpy(truncated, long128, 132);
        check(study_matches_sequence(STUDY_NS_IPV4, truncated, 132, capacity),
              "long TvLV followed by truncated TV");
        check(memcmp(truncated, long128, 132) == 0, "truncated input preserved");
        free(truncated);
        if (capacity == 1)
            check_tlv_parse(STUDY_TLV8, duplicates, sizeof duplicates,
                            "tlv_parse retains first duplicate");
#endif
    }
    uint8_t prefix_error[] = {42, 0, 42};
    struct reference_sequence prefix = reference_sequence(STUDY_TLV8,
        prefix_error, sizeof prefix_error, 42, 0);
    check(prefix.result == -1 && prefix.completed_records == 1,
          "valid prefix then header error classification");
    uint8_t mixed[] = {0, 128, 10, 9};
    struct reference_sequence mixed_sequence = reference_sequence(STUDY_NS_IPV4,
        mixed, sizeof mixed, 10, 0);
    check(mixed_sequence.result == 2 && mixed_sequence.encoding_mask == 18,
          "mixed short TvLV and TV classification");
    printf("PASS: %u upstream/reference fixtures plus duplicate checks\n", cases);
    return EXIT_SUCCESS;
}
