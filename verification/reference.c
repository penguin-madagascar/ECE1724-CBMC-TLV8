#include "reference.h"

/* Independent wire-format model: no upstream headers, tables or helpers. */
struct reference_record reference_one(enum study_profile profile,
                                      const uint8_t *input, size_t length)
{
    struct reference_record record = {.result = -1};
    size_t header_size;
    size_t payload_size;

    if (length == 0)
        return record;
    record.tag = input[0];
    if (profile == STUDY_TLV8) {
        if (length < 2)
            return record;
        header_size = 2;
        payload_size = input[1];
    } else if (record.tag <= 6) {
        if (length < 2)
            return record;
        if (input[1] >= 128) {
            header_size = 2;
            payload_size = input[1] - 128;
        } else {
            if (length < 3)
                return record;
            header_size = 3;
            payload_size = (size_t)input[1] * 256 + input[2];
        }
    } else if (record.tag <= 9) {
        header_size = 1;
        payload_size = 2;
    } else if (record.tag == 10) {
        header_size = 1;
        payload_size = 1;
    } else if (record.tag == 11) {
        header_size = 1;
        payload_size = 5;
    } else {
        record.result = -3;
        return record;
    }
    if (payload_size > length - header_size) {
        record.result = -2;
        return record;
    }
    record.result = (int)(header_size + payload_size);
    record.length = (uint16_t)payload_size;
    record.value_offset = header_size;
    return record;
}

struct reference_sequence reference_sequence(enum study_profile profile,
    const uint8_t *input, size_t length, uint8_t query_tag, unsigned query_slot)
{
    struct reference_sequence sequence = {0};
    size_t offset = 0;
    while (offset < length) {
        struct reference_record record = reference_one(profile, input + offset,
                                                        length - offset);
        if (record.result < 0) {
            sequence.result = record.result;
            return sequence;
        }
        if (record.tag == query_tag) {
            if (sequence.occurrences == query_slot) {
                sequence.present = true;
                sequence.length = record.length;
                sequence.value_offset = offset + record.value_offset;
            }
            ++sequence.occurrences;
        }
        if (profile == STUDY_TLV8)
            sequence.encoding_mask |= 1;
        else if (record.tag <= 6)
            sequence.encoding_mask |= input[offset + 1] >= 128 ? 2 : 4;
        else
            sequence.encoding_mask |= record.tag == 10 ? 16 : 8;
        ++sequence.completed_records;
        offset += (size_t)record.result;
        ++sequence.result;
    }
    return sequence;
}
