/* Guard-page probe for the pinned parser's read bounds.
 *
 * The input ends at the start of an inaccessible page. The fixed pattern
 * exercises both profiles at lengths 0..16. Complete records end at the
 * same boundary and must decode successfully through both parser APIs.
 */
#include "study.h"
#include "../tlv_wire_fixtures.h"

#include <stdio.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <sys/mman.h>
#include <unistd.h>
#endif

static unsigned char *make_guarded_pages(size_t *page_size)
{
#ifdef _WIN32
	SYSTEM_INFO info;
	DWORD old_protect;
	unsigned char *base;

	GetSystemInfo(&info);
	*page_size = info.dwPageSize;
	base = VirtualAlloc(NULL, info.dwPageSize * 2,
			    MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
	if (base == NULL)
		return NULL;
	if (!VirtualProtect(base + info.dwPageSize, info.dwPageSize,
			    PAGE_NOACCESS, &old_protect)) {
		VirtualFree(base, 0, MEM_RELEASE);
		return NULL;
	}
#else
	long size = sysconf(_SC_PAGESIZE);
	unsigned char *base;

	if (size <= 0)
		return NULL;
	*page_size = (size_t)size;
	base = mmap(NULL, *page_size * 2, PROT_READ | PROT_WRITE,
		    MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
	if (base == MAP_FAILED)
		return NULL;
	if (mprotect(base + *page_size, *page_size, PROT_NONE) != 0) {
		munmap(base, *page_size * 2);
		return NULL;
	}
#endif
	return base;
}

struct complete_record {
	const char *name;
	enum study_profile profile;
	const uint8_t *wire;
	size_t size;
	size_t header_size;
};

static const struct complete_record complete_records[] = {
	{"tlv8", STUDY_TLV8, tlv8_opaque, sizeof tlv8_opaque, 2},
	{"tvlv-short", STUDY_NS_IPV4, tvlv_short127, sizeof tvlv_short127, 2},
	{"tvlv-long", STUDY_NS_IPV4, tvlv_long128, sizeof tvlv_long128, 3},
};

static bool check_complete_record(const struct complete_record *record,
				  unsigned char *base, size_t page_size)
{
	const struct tlv_definition *def = study_definition(record->profile);
	uint8_t tag = (uint8_t)~record->wire[0];
	uint16_t length = 0;
	const uint8_t *value = NULL;
	if (record->size > page_size)
		return false;
	uint8_t *input = base + page_size - record->size;
	const uint8_t *expected_value = input + record->header_size;
	size_t expected_length = record->size - record->header_size;
	memcpy(input, record->wire, record->size);

	int result = tlv_parse_one(&tag, &length, &value, def, input, (int)record->size);
	if (result != (int)record->size || tag != record->wire[0] ||
	    length != expected_length || value != expected_value ||
	    memcmp(input, record->wire, record->size) != 0)
		return false;
	printf("CASE guard %s one PASS\n", record->name);

	for (int k = 1; k <= 2; ++k) {
		struct tlv_parsed parsed[2] = {0};
		result = tlv_parse2(parsed, k, def, input, (int)record->size, 0, 0);
		if (result != 1 || parsed[0].lv[tag].val != expected_value ||
		    parsed[0].lv[tag].len != expected_length ||
		    memcmp(input, record->wire, record->size) != 0)
			return false;
		printf("CASE guard %s k%d PASS\n", record->name, k);
	}
	return true;
}

int main(void)
{
	unsigned char pattern[16];
	size_t page_size;
	unsigned char *base = make_guarded_pages(&page_size);
	unsigned cases = 0;

	if (base == NULL) {
		fprintf(stderr, "guard allocation failed\n");
		return 2;
	}
	for (unsigned i = 0; i < sizeof(pattern); ++i)
		pattern[i] = (unsigned char)(i * 37u + 11u);

	for (int profile = 0; profile <= 1; ++profile) {
		for (size_t size = 0; size <= sizeof(pattern); ++size) {
			unsigned char *input = base + page_size - size;
			struct tlv_parsed parsed[2];
			uint8_t tag = 0;
			uint16_t length = 0;
			const uint8_t *value = NULL;

			if (size)
				memcpy(input, pattern, size);
			(void)tlv_parse_one(&tag, &length, &value,
					    study_definition((enum study_profile)profile),
					    input, (int)size);
			(void)tlv_parse2(parsed, 1,
					 study_definition((enum study_profile)profile),
					 input, (int)size, 0, 0);
			(void)tlv_parse2(parsed, 2,
					 study_definition((enum study_profile)profile),
					 input, (int)size, 0, 0);
			printf("CASE guard profile=%d size=%u PASS\n", profile, (unsigned)size);
			++cases;
		}
	}
	bool passed = true;
	for (size_t i = 0; i < sizeof complete_records / sizeof complete_records[0]; ++i) {
		if (!check_complete_record(&complete_records[i], base, page_size)) {
			fprintf(stderr, "FAIL: guard-page %s record\n", complete_records[i].name);
			passed = false;
			break;
		}
		++cases;
	}
#ifdef _WIN32
	if (!VirtualFree(base, 0, MEM_RELEASE))
		return 1;
#else
	if (munmap(base, page_size * 2) != 0)
		return 1;
#endif
	if (!passed)
		return 1;
	printf("PASS guard-page parser reads: %u calls\n", cases * 3);
	return 0;
}
