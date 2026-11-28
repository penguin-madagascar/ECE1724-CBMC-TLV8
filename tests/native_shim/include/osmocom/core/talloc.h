#ifndef OSMOCORE_TALLOC_SHIM_H
#define OSMOCORE_TALLOC_SHIM_H

#include <stdlib.h>

/* The copy/merge helpers require real talloc ownership semantics. */
static inline void *shim_talloc_zero_size(const void *ctx, size_t size)
{
	(void)ctx;
	(void)size;
	abort();
}

#define talloc_zero(ctx, type) ((type *)shim_talloc_zero_size(ctx, sizeof(type)))
#define talloc_zero_size(ctx, size) shim_talloc_zero_size(ctx, size)
#define talloc_free(ptr) ((void)(ptr), abort())

#endif
