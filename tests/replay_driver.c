#include "study.h"

#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int usage(void)
{
    fputs("usage: replay --target one|sequence --profile tlv8|ns-ipv4 "
          "--capacity 1|2 --input PATH --null-empty 0|1\n", stderr);
    return 1;
}

int main(int argc, char **argv)
{
    const char *target = NULL;
    const char *path = NULL;
    enum study_profile profile = STUDY_TLV8;
    unsigned capacity = 0;
    int null_empty = -1;
    bool have_profile = false;

    if (argc != 11)
        return usage();
    for (int i = 1; i < argc; i += 2) {
        const char *value = argv[i + 1];
        if (strcmp(argv[i], "--target") == 0) {
            if (target || (strcmp(value, "one") && strcmp(value, "sequence")))
                return usage();
            target = value;
        } else if (strcmp(argv[i], "--profile") == 0) {
            if (have_profile || (strcmp(value, "tlv8") && strcmp(value, "ns-ipv4")))
                return usage();
            profile = strcmp(value, "tlv8") == 0 ? STUDY_TLV8 : STUDY_NS_IPV4;
            have_profile = true;
        } else if (strcmp(argv[i], "--capacity") == 0) {
            if (capacity || (strcmp(value, "1") && strcmp(value, "2")))
                return usage();
            capacity = (unsigned)(value[0] - '0');
        } else if (strcmp(argv[i], "--input") == 0) {
            if (path)
                return usage();
            path = value;
        } else if (strcmp(argv[i], "--null-empty") == 0) {
            if (null_empty >= 0 || (strcmp(value, "0") && strcmp(value, "1")))
                return usage();
            null_empty = value[0] - '0';
        } else {
            return usage();
        }
    }
    if (!target || !path || !have_profile || !capacity || null_empty < 0)
        return usage();
    FILE *file = fopen(path, "rb");
    if (!file || fseek(file, 0, SEEK_END) != 0)
        return 1;
    long size = ftell(file);
    if (size < 0 || size > INT_MAX || fseek(file, 0, SEEK_SET) != 0 ||
        (size > 0 && null_empty)) {
        fclose(file);
        return 1;
    }
    uint8_t *input = size == 0 && null_empty ? NULL : malloc((size_t)size);
    uint8_t *original = malloc((size_t)size);
    if ((!input && !null_empty) || !original) {
        fclose(file);
        free(input);
        free(original);
        return 1;
    }
    if (size > 0 && fread(input, 1, (size_t)size, file) != (size_t)size) {
        fclose(file);
        free(input);
        free(original);
        return 1;
    }
    fclose(file);
    if (size > 0)
        memcpy(original, input, (size_t)size);
    const char *mismatch = strcmp(target, "one") == 0
        ? study_mismatch_one(profile, input, (size_t)size)
        : study_mismatch_sequence(profile, input, (size_t)size, capacity);
    if (size > 0 && memcmp(original, input, (size_t)size) != 0)
        mismatch = "input-preservation";
    free(original);
    free(input);
    if (mismatch)
        printf("CONTRACT MISMATCH: %s\n", mismatch);
    else
        puts("MATCH");
    return mismatch ? 2 : 0;
}
