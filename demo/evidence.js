// Compact demonstration snapshot, reviewed against docs/osmocom-results.md on 2026-11-12.
// Sources: the three report-linked summary.json files below; no CBMC rerun or probe data.
// Raw evidence remains ignored; this small, interpreted snapshot is intended for version control.
globalThis.TlvEvidence = {
  "title": "Osmocom TLV verification results",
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
    "duplicate-smoke": "4 ≤ N ≤ 8 bytes, exactly two records with tag 42, each with a 0–2 byte payload",
    "tlv255": "N=256/257",
    "tvlv127": "N=128/129",
    "tvlv128": "N=130/131"
  },
  "scopeNote": "Of the 63 configurations in docs/osmocom-results.md, 25 passed, 0 failed and 38 remained unresolved. The single-record proofs cover arbitrary bytes up to the stated input bound. The long-payload and duplicate-tag cases constrain the inputs. In the duplicate case both the encoded and queried tags are fixed at 42. Proof, named-goal coverage and assumption reachability were measured separately. A timeout or SIGKILL leaves the result unresolved and supplies no evidence of an upstream defect. Wall time and peak RSS measure the complete verification job.",
  "runs": [
    {
      "id": "verify-osmo-one-tlv8-8-1-arbitrary",
      "label": "TLV8 single record, N ≤ 8",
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
      "note": "Every input byte was unconstrained. All 502 safety, contract and loop-unwinding properties passed."
    },
    {
      "id": "verify-osmo-one-ns-ipv4-8-1-arbitrary",
      "label": "NS IPv4 single record, N ≤ 8",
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
      "note": "The proof used the upstream NS IPv4 tag table and left every input byte unconstrained. All 502 properties passed."
    },
    {
      "id": "verify-osmo-one-tlv8-16-1-arbitrary",
      "label": "TLV8 single record, N ≤ 16",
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
      "note": "Every input byte was unconstrained. All 502 safety, contract and loop-unwinding properties passed."
    },
    {
      "id": "verify-osmo-one-ns-ipv4-16-1-arbitrary",
      "label": "NS IPv4 single record, N ≤ 16",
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
      "note": "The proof used the upstream NS IPv4 tag table and left every input byte unconstrained. All 502 properties passed."
    },
    {
      "id": "verify-osmo-sequence-tlv8-8-1-arbitrary",
      "label": "Arbitrary TLV8 sequence, K = 1",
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
      "note": "The proof reached its 120-second limit. Correctness for arbitrary sequences within this bound remained unresolved in this run."
    },
    {
      "id": "verify-osmo-sequence-tlv8-8-1-duplicate-smoke",
      "label": "Duplicate-tag sequence, K = 1",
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
      "note": "Both records and the query use tag 42. The parser retains the first record and counts the second without storing it. All 743 properties passed."
    },
    {
      "id": "verify-osmo-sequence-tlv8-8-2-duplicate-smoke",
      "label": "Duplicate-tag sequence, K = 2",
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
      "note": "The proof for K = 2 reached its 120-second limit. The completed proof applies only to K = 1."
    },
    {
      "id": "verify-osmo-one-ns-ipv4-129-1-tvlv127",
      "label": "TvLV with a 127-byte payload",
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
      "note": "The proof constrains the tag and length field and checks input lengths of 128 and 129 bytes. These results apply only to those boundary cases."
    },
    {
      "id": "verify-osmo-one-ns-ipv4-131-1-tvlv128",
      "label": "TvLV with a 128-byte payload",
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
      "note": "The proof constrains the tag and length field and checks input lengths of 130 and 131 bytes. These results apply only to those boundary cases."
    },
    {
      "id": "verify-osmo-sequence-tlv8-257-1-tlv255",
      "label": "TLV255 sequence boundary",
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
      "note": "SIGKILL ended this run near the 4 GiB memory limit before the timeout. The container recorded out-of-memory kills across the full matrix. This run ended without a proof or a finding of a parser defect."
    },
    {
      "id": "cover-osmo-one-ns-ipv4-8-1-arbitrary",
      "label": "NS IPv4 coverage goals",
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
      "note": "All 17 named coverage goals were reached. Memory safety and correctness are checked in a separate proof run."
    },
    {
      "id": "assumptions-osmo-sequence-tlv8-8-1-arbitrary",
      "label": "Sequence assumption reachability",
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
      "note": "All 6 goals were reached, one before and one after each assumption (3 pairs). The corresponding proof run remained unresolved."
    }
  ]
};

if (typeof module !== "undefined" && module.exports) {
  module.exports = globalThis.TlvEvidence;
}
