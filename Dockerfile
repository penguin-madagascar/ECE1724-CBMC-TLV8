FROM --platform=linux/arm64 ubuntu:24.04@sha256:c92376659a7f14cc1f51615d73c9f4b7d8e18d59f370e02b4ed683ab4485c66c

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential autoconf automake libtool pkg-config libtalloc-dev python3 \
    ca-certificates curl bzip2 xz-utils linux-libc-dev git clang \
    && rm -rf /var/lib/apt/lists/*
COPY config/upstream.lock.json /opt/study/upstream.lock.json
RUN python3 -c 'import json; d=json.load(open("/opt/study/upstream.lock.json")); print(d["cbmc"]["url"]); print(d["cbmc"]["sha256"])' > /tmp/cbmc-download \
    && curl --fail --location --retry 3 "$(sed -n '1p' /tmp/cbmc-download)" -o /tmp/cbmc.deb \
    && printf '%s  /tmp/cbmc.deb\n' "$(sed -n '2p' /tmp/cbmc-download)" | sha256sum --check - \
    && apt-get update && apt-get install -y --no-install-recommends /tmp/cbmc.deb \
    && cbmc --version \
    && rm -rf /var/lib/apt/lists/* /tmp/cbmc.deb /tmp/cbmc-download
WORKDIR /workspace
