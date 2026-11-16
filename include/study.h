#ifndef OSMOCOM_STUDY_H
#define OSMOCOM_STUDY_H

#include "reference.h"

#ifndef REFERENCE_ONLY
#include <osmocom/gsm/tlv.h>
#include <stdlib.h>

const struct tlv_definition *study_definition(enum study_profile profile);

/* Stable replay categories; failure output fields remain unspecified. */
static inline const char *study_mismatch_one(enum study_profile profile,
                                            const uint8_t *input, size_t length)
{
    struct reference_record expected = reference_one(profile, input, length);
    uint8_t tag = 0;
    uint16_t value_length = 0;
    const uint8_t *value = NULL;
    int result = tlv_parse_one(&tag, &value_length, &value,
                              study_definition(profile), input, (int)length);
    if (result != expected.result)
        return "status-consumption";
    if (result < 0)
        return NULL;
    if (tag != expected.tag)
        return "tag";
    if (value_length != expected.length)
        return "length";
    if (value != input + expected.value_offset)
        return "value-offset";
    return NULL;
}

/* Native replay checks every retained slot with one production parse call. */
static inline const char *study_mismatch_sequence(enum study_profile profile,
    const uint8_t *input, size_t length, unsigned capacity)
{
    if (capacity < 1 || capacity > 2)
        abort();
    struct tlv_parsed *parsed = malloc(capacity * sizeof *parsed);
    if (parsed == NULL)
        abort();
    const char *mismatch = NULL;
    int result = tlv_parse2(parsed, (int)capacity, study_definition(profile),
                            input, (int)length, 0, 0);
    for (unsigned slot = 0; slot < capacity; ++slot) {
        for (unsigned tag = 0; tag < 256; ++tag) {
            struct reference_sequence expected = reference_sequence(
                profile, input, length, (uint8_t)tag, slot);
            if (result != expected.result) {
                mismatch = "status-count";
                goto cleanup;
            }
            if (result < 0)
                goto cleanup;
            const struct tlv_p_entry *entry = &parsed[slot].lv[tag];
            const uint8_t *value = expected.present
                ? input + expected.value_offset : NULL;
            if (entry->val != value) {
                mismatch = "retained-offset";
                goto cleanup;
            }
            if (entry->len != expected.length) {
                mismatch = "retained-length";
                goto cleanup;
            }
        }
    }
cleanup:
    free(parsed);
    return mismatch;
}

static inline bool study_matches_one(enum study_profile profile,
                                     const uint8_t *input, size_t length)
{
    return study_mismatch_one(profile, input, length) == NULL;
}

static inline bool study_matches_sequence(enum study_profile profile,
    const uint8_t *input, size_t length, unsigned capacity)
{
    return study_mismatch_sequence(profile, input, length, capacity) == NULL;
}
#endif

#endif
