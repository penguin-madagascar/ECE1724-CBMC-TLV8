#ifndef OSMOCORE_LOGGING_SHIM_H
#define OSMOCORE_LOGGING_SHIM_H

#include <stdlib.h>

/* Logging is used only by higher-level protocol helpers outside the suite. */
#define LOGP(subsys, level, fmt, ...) abort()

#endif
