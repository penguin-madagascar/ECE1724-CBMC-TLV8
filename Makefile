ifeq ($(origin CC),default)
CC = clang
endif
PYTHON ?= python3
CBMC ?= cbmc
DEMO_PORT ?= 8080
TIMEOUT ?= 120
CFLAGS = -std=c11 -Wall -Wextra -Werror -pedantic -Iinclude
SOURCES = src/tlv.c tests/test_tlv.c
HEADERS = include/tlv.h
BASELINE_BUILD = build/baseline-$(shell uname -s)-$(shell uname -m)

IMAGE ?= ece1724-cbmc:6.11.0-arm64
MEMORY ?= 4g
SEQUENCE_MEMORY ?= 8g
SEQUENCE_TIMEOUT ?= 600
SEQUENCE_MAX_BOUND ?= 16
BUILDX_CONFIG ?= $(abspath build/docker-buildx)
OSMO_SOURCE = $(abspath build/upstream/source)
OSMO_NORMAL = $(abspath build/upstream/normal)
OSMO_SANITIZE = $(abspath build/upstream/sanitize)
OSMO_PREFIX = $(abspath build/upstream/prefix-normal)
OSMO_SANITIZED_PREFIX = $(abspath build/upstream/prefix-sanitize)
STUDY_SOURCES = src/upstream_config.c verification/reference.c
STUDY_HEADERS = include/study.h include/reference.h
TVLV_SOURCES = src/upstream_config.c verification/tvlv_equivalence.c tests/test_tvlv_equivalence.c
STUDY_CFLAGS = -std=gnu11 -Wall -Wextra -g -O1 -fno-omit-frame-pointer \
	-ffunction-sections -fdata-sections -fvisibility=hidden -Iinclude
NORMAL_FLAGS = $(shell PKG_CONFIG_PATH="$(OSMO_PREFIX)/lib/pkgconfig" pkg-config --cflags --libs libosmogsm libosmocore 2>/dev/null)
SANITIZED_FLAGS = $(shell PKG_CONFIG_PATH="$(OSMO_SANITIZED_PREFIX)/lib/pkgconfig" pkg-config --cflags --libs libosmogsm libosmocore 2>/dev/null)
DOCKER_RUN = docker run --rm --platform linux/arm64 --memory="$(MEMORY)" --memory-swap="$(MEMORY)" \
	--mount type=bind,source="$(CURDIR)",target=/workspace,readonly \
	--mount type=bind,source="$(CURDIR)/build",target=/workspace/build \
	--mount type=bind,source="$(CURDIR)/results",target=/workspace/results \
	-w /workspace -e CC=gcc -e PYTHONDONTWRITEBYTECODE=1 \
	-e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory \
	-e GIT_CONFIG_VALUE_0=/workspace $(IMAGE)

.PHONY: demo test-demo test test-runner test-defect-detection verify-smoke cover-smoke check-assumptions \
	check-baseline image upstream test-upstream test-tvlv-equivalence test-tvlv-equivalence-container \
	verify-tvlv-equivalence verify-tvlv-equivalence-container \
	check-container check \
	evaluate-container evaluate evaluate-tlv255-container evaluate-tlv255 \
	evaluate-sequences-container evaluate-sequences reproduce-ns-sequence-container \
	reproduce-ns-sequence replay-container replay clean

build:
	mkdir -p build

demo:
	$(PYTHON) -m http.server $(DEMO_PORT) --bind 127.0.0.1 --directory demo

test-demo:
	node --test tests/test_demo.cjs

$(BASELINE_BUILD):
	mkdir -p $@

$(BASELINE_BUILD)/test_tlv: $(SOURCES) $(HEADERS) | $(BASELINE_BUILD)
	$(CC) $(CFLAGS) $(SOURCES) -o $@

$(BASELINE_BUILD)/test_tlv_sanitized: $(SOURCES) $(HEADERS) Makefile | $(BASELINE_BUILD)
	$(CC) $(CFLAGS) -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer $(SOURCES) -o $@

test: $(BASELINE_BUILD)/test_tlv $(BASELINE_BUILD)/test_tlv_sanitized
	./$(BASELINE_BUILD)/test_tlv
	./$(BASELINE_BUILD)/test_tlv_sanitized

test-runner:
	$(PYTHON) -m unittest discover -s tests -p 'test_*.py'

test-defect-detection:
	$(PYTHON) scripts/run_defect_experiments.py

.PHONY: evaluate-seeded-duplicates evaluate-seeded-duplicates-container
evaluate-seeded-duplicates: image
	mkdir -p build results
	$(DOCKER_RUN) make evaluate-seeded-duplicates-container

evaluate-seeded-duplicates-container:
	$(PYTHON) scripts/build_upstream.py normal
	$(PYTHON) scripts/run_seeded_duplicates.py

CROSS_JOBS ?= 2
CROSS_TIMEOUT ?= 600
.PHONY: verify-cross-capacity verify-cross-capacity-container
verify-cross-capacity: image
	mkdir -p build results
	$(DOCKER_RUN) make verify-cross-capacity-container CROSS_JOBS=$(CROSS_JOBS) CROSS_TIMEOUT=$(CROSS_TIMEOUT)

verify-cross-capacity-container:
	$(PYTHON) scripts/build_upstream.py normal
	$(PYTHON) scripts/check_cross_capacity.py --jobs $(CROSS_JOBS) --timeout $(CROSS_TIMEOUT)

verify-smoke:
	CC="$(CC)" $(PYTHON) scripts/run_cbmc.py verify --cbmc "$(CBMC)" --timeout "$(TIMEOUT)"

cover-smoke:
	CC="$(CC)" $(PYTHON) scripts/run_cbmc.py cover --cbmc "$(CBMC)" --timeout "$(TIMEOUT)"

check-assumptions:
	CC="$(CC)" $(PYTHON) scripts/run_cbmc.py assumptions --cbmc "$(CBMC)" --timeout "$(TIMEOUT)"

check-baseline: test test-runner verify-smoke cover-smoke check-assumptions

image: Dockerfile .dockerignore config/upstream.lock.json
	BUILDX_CONFIG="$(BUILDX_CONFIG)" docker build --platform linux/arm64 -t "$(IMAGE)" .

upstream:
	$(PYTHON) scripts/build_upstream.py all

build/test_upstream: $(STUDY_SOURCES) $(STUDY_HEADERS) tests/test_upstream.c tests/tlv_wire_fixtures.h | build upstream
	$(CC) $(STUDY_CFLAGS) -I"$(OSMO_NORMAL)/include" -I"$(OSMO_NORMAL)" \
		$(STUDY_SOURCES) tests/test_upstream.c -Wl,--gc-sections \
		$(NORMAL_FLAGS) -Wl,-rpath,"$(OSMO_PREFIX)/lib" -o $@

build/test_upstream_sanitized: $(STUDY_SOURCES) $(STUDY_HEADERS) tests/test_upstream.c tests/tlv_wire_fixtures.h | build upstream
	$(CC) $(STUDY_CFLAGS) -I"$(OSMO_SANITIZE)/include" -I"$(OSMO_SANITIZE)" \
		-fsanitize=address,undefined -fno-sanitize-recover=all \
		$(STUDY_SOURCES) tests/test_upstream.c -Wl,--gc-sections \
		$(SANITIZED_FLAGS) -Wl,-rpath,"$(OSMO_SANITIZED_PREFIX)/lib" -o $@

build/test_tvlv_equivalence: $(TVLV_SOURCES) $(STUDY_HEADERS) | build upstream
	$(CC) $(STUDY_CFLAGS) -I"$(OSMO_NORMAL)/include" -I"$(OSMO_NORMAL)" \
		-DTVLV_NATIVE -UNDEBUG $(TVLV_SOURCES) -Wl,--gc-sections \
		$(NORMAL_FLAGS) -Wl,-rpath,"$(OSMO_PREFIX)/lib" -o $@

build/test_tvlv_equivalence_sanitized: $(TVLV_SOURCES) $(STUDY_HEADERS) | build upstream
	$(CC) $(STUDY_CFLAGS) -I"$(OSMO_SANITIZE)/include" -I"$(OSMO_SANITIZE)" \
		-fsanitize=address,undefined -fno-sanitize-recover=all \
		-DTVLV_NATIVE -UNDEBUG $(TVLV_SOURCES) -Wl,--gc-sections \
		$(SANITIZED_FLAGS) -Wl,-rpath,"$(OSMO_SANITIZED_PREFIX)/lib" -o $@

test-tvlv-equivalence-container: build/test_tvlv_equivalence build/test_tvlv_equivalence_sanitized
	./build/test_tvlv_equivalence
	./build/test_tvlv_equivalence_sanitized

test-tvlv-equivalence: image
	mkdir -p build results
	$(DOCKER_RUN) make test-tvlv-equivalence-container

verify-tvlv-equivalence: MEMORY = 8g
verify-tvlv-equivalence: image
	mkdir -p build results
	$(DOCKER_RUN) env TVLV_IMAGE_ID="$$(docker image inspect --format '{{.Id}}' "$(IMAGE)")" \
		make verify-tvlv-equivalence-container

verify-tvlv-equivalence-container: upstream
	$(PYTHON) scripts/tvlv_equivalence.py

build/replay: $(STUDY_SOURCES) $(STUDY_HEADERS) tests/replay_driver.c | build upstream
	$(CC) $(STUDY_CFLAGS) -I"$(OSMO_SANITIZE)/include" -I"$(OSMO_SANITIZE)" \
		-fsanitize=address,undefined -fno-sanitize-recover=all \
		$(STUDY_SOURCES) tests/replay_driver.c -Wl,--gc-sections \
		$(SANITIZED_FLAGS) -Wl,-rpath,"$(OSMO_SANITIZED_PREFIX)/lib" -o $@

test-upstream: build/test_upstream build/test_upstream_sanitized build/replay
	./build/test_upstream
	./build/test_upstream_sanitized
	ldd build/test_upstream
	ldd build/test_upstream_sanitized
	@for case in tests/cases/*.json; do \
		$(PYTHON) scripts/replay_counterexample.py "$$case" --binary build/replay || exit $$?; \
	done

check-container: upstream test test-runner test-upstream
	$(PYTHON) scripts/run_defect_experiments.py --skip-existing
	$(PYTHON) scripts/run_cbmc.py verify --target osmo-one --profile tlv8 --bounds 8 --timeout $(TIMEOUT)
	$(PYTHON) scripts/run_cbmc.py verify --target osmo-one --profile ns-ipv4 --bounds 8 --timeout $(TIMEOUT)
	$(PYTHON) scripts/run_cbmc.py verify --target osmo-sequence --profile tlv8 --capacity 1 --bounds 8 --case duplicate-smoke --timeout $(TIMEOUT)

check: image
	mkdir -p build results
	$(DOCKER_RUN) make check-container TIMEOUT=$(TIMEOUT)

evaluate-container: upstream test-upstream
	@status=0; \
	for mode in verify cover assumptions; do \
		$(PYTHON) scripts/run_cbmc.py $$mode --matrix --timeout $(TIMEOUT) || status=1; \
	done; \
	exit $$status

evaluate: image
	mkdir -p build results
	$(DOCKER_RUN) make evaluate-container TIMEOUT=$(TIMEOUT)

evaluate-tlv255-container: upstream
	$(PYTHON) scripts/run_tlv255.py --cbmc "$(CBMC)"

evaluate-tlv255: MEMORY = 8g
evaluate-tlv255: image
	mkdir -p build results
	$(DOCKER_RUN) env TLV255_IMAGE_ID="$$(docker image inspect --format '{{.Id}}' "$(IMAGE)")" \
		make evaluate-tlv255-container CBMC="$(CBMC)"

evaluate-sequences-container: upstream test-upstream
	$(PYTHON) scripts/run_sequences.py --cbmc "$(CBMC)" --timeout "$(TIMEOUT)" --max-bound "$(SEQUENCE_MAX_BOUND)" --memory-bytes "$(SEQUENCE_MEMORY)"

evaluate-sequences: MEMORY = $(SEQUENCE_MEMORY)
evaluate-sequences: TIMEOUT = $(SEQUENCE_TIMEOUT)
evaluate-sequences: image
	mkdir -p build results
	$(DOCKER_RUN) make evaluate-sequences-container TIMEOUT=$(TIMEOUT) SEQUENCE_MAX_BOUND=$(SEQUENCE_MAX_BOUND) SEQUENCE_MEMORY="$(MEMORY)" CBMC="$(CBMC)"

reproduce-ns-sequence: MEMORY = 8g
reproduce-ns-sequence: image
	mkdir -p build results
	$(DOCKER_RUN) env NS_SEQUENCE_IMAGE_ID="$$(docker image inspect --format '{{.Id}}' "$(IMAGE)")" \
		make reproduce-ns-sequence-container CBMC="$(CBMC)"

reproduce-ns-sequence-container:
	@set -eu; \
	platform=$$(uname -sm); \
	memory=$$(cat /sys/fs/cgroup/memory.max); \
	swap=$$(cat /sys/fs/cgroup/memory.swap.max); \
	printf 'image=%s platform="%s" cpus=%s cpu.max="%s" memory.max=%s memory.swap.max=%s\n' \
		"$${NS_SEQUENCE_IMAGE_ID:?missing container image ID}" "$$platform" "$$(nproc)" \
		"$$(cat /sys/fs/cgroup/cpu.max)" "$$memory" "$$swap"; \
	if [ "$$platform" != 'Linux aarch64' ] || [ "$$memory" != '8589934592' ] || [ "$$swap" != '0' ]; then \
		echo 'NS IPv4 sequence reproduction requires Linux ARM64, 8 GiB of memory and zero swap.' >&2; \
		exit 1; \
	fi
	$(MAKE) upstream
	@status=0; \
	for mode in verify cover assumptions; do \
		$(PYTHON) scripts/run_cbmc.py $$mode --target osmo-sequence --profile ns-ipv4 \
			--capacity 1 --case arbitrary --bounds 8 --strategy slice --timeout 600 \
			--cbmc "$(CBMC)" || status=1; \
	done; \
	exit $$status

replay-container: upstream build/replay
	$(PYTHON) scripts/replay_counterexample.py "$(CASE)" --binary build/replay

replay: image
	mkdir -p build results
	$(DOCKER_RUN) make replay-container CASE="$(CASE)"

clean:
	rm -rf build
