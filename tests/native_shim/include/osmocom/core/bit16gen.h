#ifndef OSMOCORE_BIT16GEN_SHIM_H
#define OSMOCORE_BIT16GEN_SHIM_H

#include <stdint.h>

static inline uint16_t osmo_load16be(const uint8_t *p)
{
	return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static inline void osmo_store16be(uint16_t v, uint8_t *p)
{
	p[0] = (uint8_t)(v >> 8);
	p[1] = (uint8_t)v;
}

#endif
