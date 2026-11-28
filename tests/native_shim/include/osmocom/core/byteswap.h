#ifndef OSMOCORE_BYTESWAP_SHIM_H
#define OSMOCORE_BYTESWAP_SHIM_H

#include <osmocom/core/bit16gen.h>
#include <osmocom/core/bit32gen.h>

static inline uint16_t osmo_htons(uint16_t v)
{
	uint16_t net;
	osmo_store16be(v, (uint8_t *)&net);
	return net;
}

static inline uint16_t osmo_ntohs(uint16_t v)
{
	return osmo_load16be((const uint8_t *)&v);
}

static inline uint32_t osmo_htonl(uint32_t v)
{
	uint32_t net;
	osmo_store32be(v, (uint8_t *)&net);
	return net;
}

static inline uint32_t osmo_ntohl(uint32_t v)
{
	return osmo_load32be((const uint8_t *)&v);
}

#endif
