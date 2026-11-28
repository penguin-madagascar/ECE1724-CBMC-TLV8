#ifndef OSMOCORE_UTILS_SHIM_H
#define OSMOCORE_UTILS_SHIM_H

#include <stddef.h>
#include <stdint.h>

#ifndef ARRAY_SIZE
#define ARRAY_SIZE(arr) (sizeof(arr) / sizeof((arr)[0]))
#endif

struct value_string {
	unsigned int value;
	const char *str;
};

const char *get_value_string(const struct value_string *vs, unsigned int val);

#endif
