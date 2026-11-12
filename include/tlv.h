#ifndef TLV_H
#define TLV_H

#include <stddef.h>
#include <stdint.h>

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

/* input_len > 0 requires input_len readable bytes; NULL is allowed at zero. */
struct tlv_result baseline_tlv_parse_one(const uint8_t *input, size_t input_len);

#endif
