/* Native test shim for the pinned libosmocore 1.14.2 parser.
 *
 * The original tlv_parser.c is compiled unchanged.  This unit only replaces the
 * study adapter that the project normally builds by including gprs_ns2.c: the
 * TLV8 table and the static NS IPv4 table are reproduced explicitly here.
 * The wire-format rules and table contents come from the pinned upstream files.
 */
#include "study.h"

static struct tlv_definition study_tlv8_definition;

/* ns_att_tlvdef1 from gprs_ns2.c at 73fed749.  Tags 0x00-0x06 are TvLV,
 * 0x07-0x09 are fixed length 2, 0x0a is TV and 0x0b is fixed length 5. */
static const struct tlv_definition study_ns_ipv4_definition = {
	.def = {
		[0x00] = { TLV_TYPE_TvLV, 0 },
		[0x01] = { TLV_TYPE_TvLV, 0 },
		[0x02] = { TLV_TYPE_TvLV, 0 },
		[0x03] = { TLV_TYPE_TvLV, 0 },
		[0x04] = { TLV_TYPE_TvLV, 0 },
		[0x05] = { TLV_TYPE_TvLV, 0 },
		[0x06] = { TLV_TYPE_TvLV, 0 },
		[0x07] = { TLV_TYPE_FIXED, 2 },
		[0x08] = { TLV_TYPE_FIXED, 2 },
		[0x09] = { TLV_TYPE_FIXED, 2 },
		[0x0a] = { TLV_TYPE_TV, 0 },
		[0x0b] = { TLV_TYPE_FIXED, 5 },
	},
};

const struct tlv_definition *study_definition(enum study_profile profile)
{
	static int initialized;

	if (!initialized) {
		for (unsigned tag = 0; tag < 256; ++tag)
			study_tlv8_definition.def[tag].type = TLV_TYPE_TLV;
		initialized = 1;
	}

	return profile == STUDY_TLV8 ? &study_tlv8_definition
				     : &study_ns_ipv4_definition;
}

/* Referenced by the unused protocol-name helper in tlv_parser.c.  TCC links
 * every function of the translation unit, so provide the symbol locally. */
const char *get_value_string(const struct value_string *vs, unsigned int val)
{
	(void)vs;
	(void)val;
	abort();
}
