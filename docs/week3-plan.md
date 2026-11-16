# Approved Week 3 sequence-verification plan

Approved November 16, 2026. Work on `main` in small verified commits; do not
push. Preserve the submitted proposal, existing reports and interactive demo.
Artificial-defect experiments remain deferred and outside this work.

## Goal and budget

Check the unchanged complete Osmocom parser's sequence behavior for TLV8 and
NS IPv4 with per-tag capacity K=1 and K=2. Retain arbitrary byte values,
arbitrary query tags, exact input objects, the independent pre-call oracle,
all safety checks and unwinding assertions. Aim for N<=8, then N<=16; N<=6 is
the first milestone that can exercise K=2's dropped third minimum-size record.

Run experiments serially with at most 8 GiB memory, no additional swap, and
600 seconds per CBMC process. Keep the existing default check budgets intact.
Record actual resource limits and distinguish passed, failed, unresolved,
and not-attempted configurations.

## Implementation

1. Extend native ordinary/sanitized tests with hand-checked sequence layouts,
   interleaved and three-time duplicates, zero-length records, mixed NS
   encodings, every truncated prefix, and errors after valid prefixes. Compare
   all retained fields and total counts; verify input preservation. Allocate
   exactly K output objects. Failure output fields remain unspecified.
2. Add explicit runner strategies: unchanged default, formula slicing,
   slicing with array field threshold 256, and slicing without array field
   sensitivity. Test them in that order at N=8/K=2 for TLV8 and NS IPv4;
   choose the first strategy that proves both configurations. An unresolved
   first profile may skip that strategy's second pilot. A formal failure
   stops the affected configuration for investigation and ordinary replay.
3. For unresolved configurations, partition exhaustively by exact length and
   query slot, separating empty NULL/non-NULL objects. Every leaf retains
   arbitrary present bytes and query tags and all proof obligations. Use
   compile-time length L and exactly L input bytes. If no pilot strategy
   completes, use formula slicing for these partitions. Expand through
   lengths 0..4, then 6, 8 and 16, reusing identical leaves within the run;
   stop expanding a profile/capacity at its first nonpassing leaf.
4. Declare a partitioned domain proven only if every expected leaf has complete
   successful proof evidence with matching inputs, tools and model. Execute
   coverage and assumption checks for the established domain even when proof
   expansion stops. Combine coverage by union across leaves; list unreachable
   goals separately, including K=2 third-record dropping below N=6. Preserve
   complete before/after assumption evidence.
5. Add `make evaluate-week3` with the separate approved budget. Persist an
   expected manifest and incremental raw evidence in ignored `results/`.
   Write a measured Week 3 report with exact bounds, commands, proof frontier,
   coverage, resource limits and unresolved work. Do not overwrite historical
   measurements or automatically refresh the demo's evidence snapshots.

## Acceptance

Native ordinary and ASan/UBSan regressions, Python runner/suite tests and the
existing `make check` must pass. Suite tests cover missing/duplicate leaves,
inconsistent provenance, union coverage, timeout/frontier handling and formal
failure propagation. No proof-producing run may weaken safety checks, omit
unwinding assertions, substitute parser code, truncate paths, or treat missing
evidence as success. Finishing the implementation/report does not imply all
requested bounded proofs completed within the budget.
