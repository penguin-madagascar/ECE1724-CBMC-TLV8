#ifndef STUDY_REFERENCE_H
#define STUDY_REFERENCE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum study_profile {
    STUDY_TLV8 = 0,
    STUDY_NS_IPV4 = 1
};

struct reference_record {
    int result; /* consumed bytes on success; -1 header, -2 value, -3 unknown */
    uint8_t tag;
    uint16_t length;
    size_t value_offset;
};

struct reference_sequence {
    int result; /* all records counted, including dropped duplicate occurrences */
    bool present;
    uint16_t length;
    size_t value_offset;
    size_t occurrences; /* occurrences of the queried tag */
    size_t completed_records; /* preserves successful-prefix count on failure */
    unsigned encoding_mask; /* TLV=1, short TvLV=2, long TvLV=4, fixed=8, TV=16 */
};

struct reference_record reference_one(enum study_profile profile,
                                      const uint8_t *input, size_t length);
struct reference_sequence reference_sequence(enum study_profile profile,
    const uint8_t *input, size_t length, uint8_t query_tag, unsigned query_slot);

#endif
