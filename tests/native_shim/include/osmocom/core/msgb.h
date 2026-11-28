#ifndef OSMOCORE_MSGB_SHIM_H
#define OSMOCORE_MSGB_SHIM_H

#include <stdint.h>
#include <string.h>

#include <osmocom/core/talloc.h>
#include <osmocom/core/utils.h>

/* Enough of msgb to compile tlv.h. The native suite only uses decoders. */
struct msgb {
	uint8_t *tail;
	uint8_t *data;
	unsigned int len;
};

static inline uint8_t *msgb_put(struct msgb *msg, unsigned int len)
{
	(void)msg;
	(void)len;
	abort();
}

static inline uint8_t *msgb_push(struct msgb *msg, unsigned int len)
{
	(void)msg;
	(void)len;
	abort();
}

static inline unsigned int msgb_tailroom(const struct msgb *msg)
{
	(void)msg;
	abort();
}

#endif
