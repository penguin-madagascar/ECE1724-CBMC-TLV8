// Compact demonstration snapshot, reviewed against docs/osmocom-results.md on 2026-11-12.
// Sources: the three report-linked summary.json files below; no CBMC rerun or probe data.
// Raw evidence remains ignored; this small, interpreted snapshot is intended for version control.
globalThis.TlvEvidence = {
  "title": "Osmocom TLV 验证：实验快照",
  "measuredRevision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
  "upstreamRevision": "73fed749b1e0ccb8f55226adab0f023561e51ed3",
  "environment": {
    "os": "Ubuntu 24.04 Linux (Docker on Apple Silicon)",
    "architecture": "ARM64",
    "cbmc": "6.11.0",
    "compiler": "GCC 13.3.0",
    "python": "3.12.3",
    "timeoutSeconds": 120.0,
    "memoryLimitBytes": 4294967296,
    "additionalSwapBytes": 0,
    "imageId": "sha256:39a8833da50427d396e3a6af6969058045415371634c0c685d3ab83c226147e3"
  },
  "date": "2026-11-12",
  "directedScopes": {
    "duplicate-smoke": "4≤N≤8，恰好两条 Tag 42 记录，每条载荷 0–2 字节",
    "tlv255": "N=256/257",
    "tvlv127": "N=128/129",
    "tvlv128": "N=130/131"
  },
  "scopeNote": "精选自 docs/osmocom-results.md 的完整矩阵（63 项配置：25 项通过、0 项失败、38 项未解决）。单记录任意字节案例仅证明有限输入边界内输出的属性。大长度和重复记录案例保留明确约束；重复案例固定 Tag 与查询 Tag 为 42。证明、命名目标覆盖与假设可达性分别测量。超时或 SIGKILL 均为未解决，不能据此认定证明通过或发现上游缺陷。耗时和峰值 RSS 包含整个验证设置，不代表解析器运行成本。",
  "runs": [
    {
      "id": "verify-osmo-one-tlv8-8-1-arbitrary",
      "label": "TLV8 单记录，N ≤ 8",
      "target": "osmo-one",
      "profile": "tlv8",
      "bound": 8,
      "capacity": 1,
      "case": "arbitrary",
      "mode": "verify",
      "verdict": "passed",
      "statusCounts": {
        "SUCCESS": 502
      },
      "wallSeconds": 1.7306982912123203,
      "peakRssBytes": 158728192,
      "revision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
      "source": "results/cbmc-verify/20261112T071526-de22c487b7/summary.json",
      "note": "每个输入字节均不受约束；输出的全部 502 项安全、契约和循环展开属性通过。"
    },
    {
      "id": "verify-osmo-one-ns-ipv4-8-1-arbitrary",
      "label": "NS IPv4 单记录，N ≤ 8",
      "target": "osmo-one",
      "profile": "ns-ipv4",
      "bound": 8,
      "capacity": 1,
      "case": "arbitrary",
      "mode": "verify",
      "verdict": "passed",
      "statusCounts": {
        "SUCCESS": 502
      },
      "wallSeconds": 1.958818709012121,
      "peakRssBytes": 159141888,
      "revision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
      "source": "results/cbmc-verify/20261112T071526-de22c487b7/summary.json",
      "note": "采用真实 NS IPv4 编码表，每个输入字节均不受约束；输出的全部 502 项属性通过。"
    },
    {
      "id": "verify-osmo-one-tlv8-16-1-arbitrary",
      "label": "TLV8 单记录，N ≤ 16",
      "target": "osmo-one",
      "profile": "tlv8",
      "bound": 16,
      "capacity": 1,
      "case": "arbitrary",
      "mode": "verify",
      "verdict": "passed",
      "statusCounts": {
        "SUCCESS": 502
      },
      "wallSeconds": 1.922916250769049,
      "peakRssBytes": 167677952,
      "revision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
      "source": "results/cbmc-verify/20261112T071526-de22c487b7/summary.json",
      "note": "每个输入字节均不受约束；输出的全部 502 项安全、契约和循环展开属性通过。"
    },
    {
      "id": "verify-osmo-one-ns-ipv4-16-1-arbitrary",
      "label": "NS IPv4 单记录，N ≤ 16",
      "target": "osmo-one",
      "profile": "ns-ipv4",
      "bound": 16,
      "capacity": 1,
      "case": "arbitrary",
      "mode": "verify",
      "verdict": "passed",
      "statusCounts": {
        "SUCCESS": 502
      },
      "wallSeconds": 1.9708539168350399,
      "peakRssBytes": 167485440,
      "revision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
      "source": "results/cbmc-verify/20261112T071526-de22c487b7/summary.json",
      "note": "采用真实 NS IPv4 编码表，每个输入字节均不受约束；输出的全部 502 项属性通过。"
    },
    {
      "id": "verify-osmo-sequence-tlv8-8-1-arbitrary",
      "label": "TLV8 任意字节序列，K = 1",
      "target": "osmo-sequence",
      "profile": "tlv8",
      "bound": 8,
      "capacity": 1,
      "case": "arbitrary",
      "mode": "verify",
      "verdict": "unresolved",
      "statusCounts": {},
      "wallSeconds": 120.05675888806581,
      "peakRssBytes": 1093939200,
      "revision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
      "source": "results/cbmc-verify/20261112T071526-de22c487b7/summary.json",
      "note": "本次验证达到 120 秒上限，尚未建立一般序列正确性证明。"
    },
    {
      "id": "verify-osmo-sequence-tlv8-8-1-duplicate-smoke",
      "label": "定向重复记录序列，K = 1",
      "target": "osmo-sequence",
      "profile": "tlv8",
      "bound": 8,
      "capacity": 1,
      "case": "duplicate-smoke",
      "mode": "verify",
      "verdict": "passed",
      "statusCounts": {
        "SUCCESS": 743
      },
      "wallSeconds": 69.68859011400491,
      "peakRssBytes": 1240236032,
      "revision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
      "source": "results/cbmc-verify/20261112T071526-de22c487b7/summary.json",
      "note": "编码 Tag 与查询 Tag 均固定为 42。保留首次出现的记录，继续解析并丢弃后续重复记录；输出的全部 743 项属性通过。"
    },
    {
      "id": "verify-osmo-sequence-tlv8-8-2-duplicate-smoke",
      "label": "定向重复记录序列，K = 2",
      "target": "osmo-sequence",
      "profile": "tlv8",
      "bound": 8,
      "capacity": 2,
      "case": "duplicate-smoke",
      "mode": "verify",
      "verdict": "unresolved",
      "statusCounts": {},
      "wallSeconds": 120.06298809591681,
      "peakRssBytes": 2039377920,
      "revision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
      "source": "results/cbmc-verify/20261112T071526-de22c487b7/summary.json",
      "note": "达到 120 秒上限。K = 1 的结果不能证明 K = 2 时的正确性。"
    },
    {
      "id": "verify-osmo-one-ns-ipv4-129-1-tvlv127",
      "label": "定向 TvLV 长度 127",
      "target": "osmo-one",
      "profile": "ns-ipv4",
      "bound": 129,
      "capacity": 1,
      "case": "tvlv127",
      "mode": "verify",
      "verdict": "passed",
      "statusCounts": {
        "SUCCESS": 526
      },
      "wallSeconds": 59.900914277881384,
      "peakRssBytes": 1208832000,
      "revision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
      "source": "results/cbmc-verify/20261112T071526-de22c487b7/summary.json",
      "note": "头部和输入长度（128/129 字节）受约束；该定向边界结果不能推广为 N = 129 内任意字节的证明。"
    },
    {
      "id": "verify-osmo-one-ns-ipv4-131-1-tvlv128",
      "label": "定向 TvLV 长度 128",
      "target": "osmo-one",
      "profile": "ns-ipv4",
      "bound": 131,
      "capacity": 1,
      "case": "tvlv128",
      "mode": "verify",
      "verdict": "passed",
      "statusCounts": {
        "SUCCESS": 538
      },
      "wallSeconds": 64.41517265373841,
      "peakRssBytes": 1236815872,
      "revision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
      "source": "results/cbmc-verify/20261112T071526-de22c487b7/summary.json",
      "note": "头部和输入长度（130/131 字节）受约束；该定向边界结果不能推广为 N = 131 内任意字节的证明。"
    },
    {
      "id": "verify-osmo-sequence-tlv8-257-1-tlv255",
      "label": "定向 TLV255 序列",
      "target": "osmo-sequence",
      "profile": "tlv8",
      "bound": 257,
      "capacity": 1,
      "case": "tlv255",
      "mode": "verify",
      "verdict": "unresolved",
      "statusCounts": {},
      "wallSeconds": 24.911561510991305,
      "peakRssBytes": 4285145088,
      "revision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
      "source": "results/cbmc-verify/20261112T071526-de22c487b7/summary.json",
      "note": "接近 4 GiB 上限时被 SIGKILL 终止，未超时。完整矩阵记录了容器 OOM 终止；此次未完成的运行不能证明正确性或认定解析器缺陷。"
    },
    {
      "id": "cover-osmo-one-ns-ipv4-8-1-arbitrary",
      "label": "NS IPv4 命名覆盖目标",
      "target": "osmo-one",
      "profile": "ns-ipv4",
      "bound": 8,
      "capacity": 1,
      "case": "arbitrary",
      "mode": "cover",
      "verdict": "passed",
      "statusCounts": {
        "satisfied": 17
      },
      "wallSeconds": 1.6701867920346558,
      "peakRssBytes": 158396416,
      "revision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
      "source": "results/cbmc-cover/20261112T073959-9831e29189/summary.json",
      "note": "预期的 17 个命名目标全部可达。覆盖单独测量，不构成内存安全或正确性证明。"
    },
    {
      "id": "assumptions-osmo-sequence-tlv8-8-1-arbitrary",
      "label": "序列假设可达性",
      "target": "osmo-sequence",
      "profile": "tlv8",
      "bound": 8,
      "capacity": 1,
      "case": "arbitrary",
      "mode": "assumptions",
      "verdict": "passed",
      "statusCounts": {
        "satisfied": 6
      },
      "wallSeconds": 43.74268131190911,
      "peakRssBytes": 855826432,
      "revision": "f58c5f1387a554900c8697bfe75ce1fd1fc40e3a",
      "source": "results/cbmc-assumptions/20261112T080320-bd607ba909/summary.json",
      "note": "假设前后的 6 个目标（3 对）全部可达。这仅检查假设可达性；对应的证明运行仍未解决。"
    }
  ]
};

if (typeof module !== "undefined" && module.exports) {
  module.exports = globalThis.TlvEvidence;
}
