ifeq ($(origin CC),default)
CC = clang
endif
PYTHON ?= python3
CBMC ?= cbmc
TIMEOUT ?= 60
CFLAGS = -std=c11 -Wall -Wextra -Werror -pedantic -Iinclude
SOURCES = src/tlv.c tests/test_tlv.c
HEADERS = include/tlv.h

.PHONY: test test-runner verify-smoke cover-smoke check-assumptions check clean

build:
	mkdir -p build

build/test_tlv: $(SOURCES) $(HEADERS) | build
	$(CC) $(CFLAGS) $(SOURCES) -o $@

build/test_tlv_sanitized: $(SOURCES) $(HEADERS) | build
	$(CC) $(CFLAGS) -fsanitize=address,undefined -fno-omit-frame-pointer $(SOURCES) -o $@

test: build/test_tlv build/test_tlv_sanitized
	./build/test_tlv
	./build/test_tlv_sanitized

test-runner:
	$(PYTHON) -m unittest discover -s tests -p test_runner.py

verify-smoke:
	CC="$(CC)" $(PYTHON) scripts/run_cbmc.py verify --cbmc "$(CBMC)" --timeout "$(TIMEOUT)"

cover-smoke:
	CC="$(CC)" $(PYTHON) scripts/run_cbmc.py cover --cbmc "$(CBMC)" --timeout "$(TIMEOUT)"

check-assumptions:
	CC="$(CC)" $(PYTHON) scripts/run_cbmc.py assumptions --cbmc "$(CBMC)" --timeout "$(TIMEOUT)"

check: test test-runner verify-smoke cover-smoke check-assumptions

clean:
	rm -rf build
