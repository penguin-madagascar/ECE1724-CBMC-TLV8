/* Include the complete upstream TU to expose its original static IPv4 table.
 * Native builds discard unrelated sections; CBMC removes unreachable functions.
 * STUDY_NS_SOURCE permits a full, isolated source copy for mutation experiments.
 */
#ifndef STUDY_NS_SOURCE
#define STUDY_NS_SOURCE "../build/upstream/source/src/gb/gprs_ns2.c"
#endif
#include STUDY_NS_SOURCE

#include "study.h"

static struct tlv_definition study_tlv8_definition;

/* An explicit loop has matching native and CBMC semantics for all 256 entries;
 * CBMC 6.11 does not reliably model a GNU range initializer of nested structs.
 */
static __attribute__((constructor)) void on_dso_load_study_tlv8(void)
{
    for (unsigned tag = 0; tag < 256; ++tag)
        study_tlv8_definition.def[tag].type = TLV_TYPE_TLV;
}

const struct tlv_definition *study_definition(enum study_profile profile)
{
    return profile == STUDY_TLV8 ? &study_tlv8_definition : &ns_att_tlvdef1;
}
