#ifndef STUDY_TLV_WIRE_FIXTURES_H
#define STUDY_TLV_WIRE_FIXTURES_H

#include <stdint.h>

/* Complete single records used by the native contract and guard-page tests. */
static const uint8_t tlv8_opaque[] = {42, 3, 0, 255, 7};
static const uint8_t tvlv_short127[2 + 127] = {0, 255};
static const uint8_t tvlv_long128[3 + 128] = {6, 0, 128};

#endif
