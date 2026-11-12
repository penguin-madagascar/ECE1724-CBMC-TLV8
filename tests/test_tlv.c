#include "tlv.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static size_t cases;

static void check(int condition, const char *name, const char *field)
{
    if (!condition) {
        fprintf(stderr, "FAIL: %s: %s\n", name, field);
        exit(EXIT_FAILURE);
    }
}

static void expect(const char *name, const uint8_t *input, size_t input_len,
                   enum tlv_status status, uint8_t type, uint8_t length,
                   size_t offset, size_t consumed)
{
    struct tlv_result result = baseline_tlv_parse_one(input, input_len);

    check(result.status == status, name, "status");
    check(result.record.type == type, name, "type");
    check(result.record.length == length, name, "length");
    check(result.record.value_offset == offset, name, "value_offset");
    check(result.consumed == consumed, name, "consumed");
    ++cases;
}

int main(void)
{
    uint8_t empty[] = {0};
    uint8_t short_header[] = {42};
    uint8_t zero[] = {255, 0};
    uint8_t normal[] = {42, 3, 0, 255, 7};
    uint8_t missing[] = {42, 3, 9, 8};
    uint8_t suffix[] = {1, 1, 99, 2, 0};
    uint8_t maximum[257] = {128, 255};
    uint8_t normal_before[sizeof normal];
    uint8_t missing_before[sizeof missing];

    memcpy(normal_before, normal, sizeof normal);
    memcpy(missing_before, missing, sizeof missing);
    expect("NULL empty", NULL, 0, TLV_TRUNCATED_HEADER, 0, 0, 0, 0);
    expect("non-NULL empty", empty, 0, TLV_TRUNCATED_HEADER, 0, 0, 0, 0);
    expect("one-byte header", short_header, 1, TLV_TRUNCATED_HEADER, 0, 0, 0, 0);
    expect("zero-length value", zero, sizeof zero, TLV_OK, 255, 0, 2, 2);
    expect("opaque value", normal, sizeof normal, TLV_OK, 42, 3, 2, 5);
    check(memcmp(normal, normal_before, sizeof normal) == 0,
          "opaque value", "input unchanged");
    expect("truncated value", missing, sizeof missing, TLV_TRUNCATED_VALUE,
           0, 0, 0, 0);
    check(memcmp(missing, missing_before, sizeof missing) == 0,
          "truncated value", "input unchanged");
    expect("missing entire value", normal, 2, TLV_TRUNCATED_VALUE, 0, 0, 0, 0);
    expect("maximum exact value", maximum, sizeof maximum, TLV_OK, 128, 255, 2, 257);
    expect("maximum truncated value", maximum, sizeof maximum - 1,
           TLV_TRUNCATED_VALUE, 0, 0, 0, 0);
    expect("multiple-record prefix", suffix, sizeof suffix, TLV_OK, 1, 1, 2, 3);
    expect("second record", suffix + 3, sizeof suffix - 3, TLV_OK, 2, 0, 2, 2);
    for (unsigned int type = 0; type < 256; ++type) {
        uint8_t header[] = {(uint8_t)type, 0};
        expect("all types", header, sizeof header, TLV_OK, (uint8_t)type, 0, 2, 2);
    }
    printf("PASS: %zu cases\n", cases);
    return EXIT_SUCCESS;
}
