#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#ifdef NDEBUG
#error This test requires assertions to be enabled.
#endif

void check_tvlv_pair(uint8_t tag, uint8_t length, const uint8_t *payload,
                     bool with_tv, uint8_t tv_value, uint8_t query_tag);

int main(void)
{
    uint8_t payload[127];
    unsigned pairs[2] = {0};

    for (unsigned tag = 0; tag <= 6; ++tag) {
        for (unsigned length = 0; length <= sizeof(payload); ++length) {
            for (unsigned pattern = 0; pattern < 3; ++pattern) {
                if (pattern < 2) {
                    memset(payload, pattern == 0 ? 0 : 0xff, length);
                } else {
                    for (unsigned i = 0; i < length; ++i)
                        payload[i] = (uint8_t)(i * 17 + length + tag);
                }
                uint8_t suffix = (uint8_t)(tag + length + pattern);
                for (unsigned with_tv = 0; with_tv <= 1; ++with_tv) {
                    check_tvlv_pair(tag, length, payload, with_tv, suffix, 0xff);
                    ++pairs[with_tv];
                }
            }
        }
    }
    const unsigned expected = 7 * 128 * 3;
    bool complete = pairs[0] == expected && pairs[1] == expected;
    printf("%s: %u single-record pairs and %u pairs with a TV suffix\n",
           complete ? "PASS" : "FAIL", pairs[0], pairs[1]);
    return complete ? 0 : 1;
}
