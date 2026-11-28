/* Guard-page probe for the pinned parser's read bounds.
 *
 * The input ends at the start of an inaccessible page. The fixed pattern
 * exercises both profiles at lengths 0..16 for tlv_parse_one and tlv_parse2.
 */
#include "study.h"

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
			printf("CASE guard profile=%d size=%u begin\n",
			       profile, (unsigned)size);
			fflush(stdout);
			(void)tlv_parse_one(&tag, &length, &value,
					    study_definition((enum study_profile)profile),
					    input, (int)size);
			(void)tlv_parse2(parsed, 1,
					 study_definition((enum study_profile)profile),
					 input, (int)size, 0, 0);
			(void)tlv_parse2(parsed, 2,
					 study_definition((enum study_profile)profile),
					 input, (int)size, 0, 0);
			++cases;
		}
	}
#ifdef _WIN32
	if (!VirtualFree(base, 0, MEM_RELEASE))
		return 1;
#else
	if (munmap(base, page_size * 2) != 0)
		return 1;
#endif
	printf("PASS guard-page parser reads: %u calls\n", cases * 3);
	return 0;
}
