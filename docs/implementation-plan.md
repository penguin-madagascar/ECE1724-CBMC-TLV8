# Osmocom implementation plan

Approved on November 12, 2026. Implement on `main` in small verified commits;
do not push. The submitted proposal and Week 1 historical results stay unchanged.

Scope update on November 12: the user deferred all artificial-defect experiments.
This implementation delivers original-parser builds, proofs, coverage, ordinary
regression replay, and measured reporting. Deferred drafts remain Git-ignored;
they are not executed, committed, or part of default checks or acceptance.

## Deliverables

1. Build complete libosmocore 1.14.2 in an Ubuntu 24.04 Linux ARM64 Docker
   environment with CBMC 6.11.0. Pin source and tool downloads, retain licenses,
   and build separate ordinary and ASan/UBSan library prefixes.
2. Retain the self-authored TLV8 parser as a namespaced baseline. Exercise
   upstream single-record and sequence APIs with uniform TLV8 and the original
   NS IPv4 definition table. Keep all upstream parser source and types intact.
3. Add an independent encoding model, native regressions, and direct CBMC
   harnesses. Fix initial LV tags to zero and per-tag occurrence capacity to
   one or two. Check exact successful fields, consumption or record count,
   retained occurrences, input preservation, and memory/arithmetic safety.
4. Extend measured proof, cover, and assumption checks. Run full-byte-domain
   input bounds 8 and 16, plus directed TLV255 and TvLV127/128 boundaries.
   Default to 120 seconds per configuration; report timeouts as unresolved.
5. Extract explicit CBMC input markers into replayable cases for naturally
   observed original-parser counterexamples and ordinary regression fixtures.
   Artificial-defect experiments from the initial plan are deferred.

## Acceptance

`make check` covers native/sanitized regressions, Python tooling, and bounded
smoke checks. `make evaluate` runs the complete original-parser measured matrix.
Store raw evidence under ignored `results/` with unique run identifiers;
track reviewed regression fixtures and a source-backed measured report.

Native tests link the actual built libraries. CBMC reads complete original
translation units and generated headers, retains constructors, and checks all
unwinding assertions. It may remove unreachable functions, but cannot substitute
parser stubs or a source slice. Keep Linux and historical macOS measurements
separate. Check tracked text for LF line endings and final newlines before each
commit. No push is authorized in this implementation turn.
