#include "tlv.h"

struct tlv_result baseline_tlv_parse_one(const uint8_t *input, size_t input_len)
{
    struct tlv_result result = {0};

    if (input_len < 2) {
        result.status = TLV_TRUNCATED_HEADER;
        return result;
    }
    if (input_len - 2 < input[1]) {
        result.status = TLV_TRUNCATED_VALUE;
        return result;
    }

    result.status = TLV_OK;
    result.record.type = input[0];
    result.record.length = input[1];
    result.record.value_offset = 2;
    result.consumed = 2 + (size_t)input[1];
    return result;
}
