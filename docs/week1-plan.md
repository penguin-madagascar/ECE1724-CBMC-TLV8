# Approved Week 1 plan

Week 1 runs November 2–8, 2026. Deliver a runnable self-authored C11 TLV8 single-record parser, native tests, a basic CBMC harness, and a measured progress summary. The selected format and API are normative in [format.md](format.md).

## Decisions

- Use self-defined TLV8 with unsigned one-byte type and length, ordered duplicates, and zero-copy offset views.
- Implement only `tlv_parse_one` in Week 1. Empty whole sequences are valid; empty single-record input is a truncated header.
- Use C11, Clang, Make, and CBMC. Keep dependencies minimal and commands reproducible.
- Work on `main` by default and commit each complete slice atomically. Preserve unrelated work; generated logs and temporary results need not be tracked.
- Separate assertion/unwinding proof runs from cover runs, and report bounded results with their exact assumptions.

## Deliverables and acceptance

- [x] Select the format and implementation after comparing custom TLV8, DHCP options, and Osmocom.
- [x] Specify wire semantics, pointer preconditions, error precedence, offset/lifetime rules, and independent mathematical reference boundaries.
- [x] Implement the parser with deterministic failure fields, no input mutation, no payload copy, and no heap allocation.
- [x] Add native tests for empty and one-byte inputs, truncated values, zero-length records, arbitrary types, suffix acceptance, and the 255-byte payload boundary.
- [x] Add a basic CBMC harness for small bounds (initially 8 and 16), unconstrained bytes, exact logical input sizes, success/error contracts, and input preservation.
- [x] Run native checks and separate CBMC proof/cover checks; inspect unwinding assertions and record reproducible commands and tool versions.
- [x] Write `docs/week1-summary.md` with measured bounds, outcomes, runtimes, limitations, and next steps. Mark acceptance items complete only after their evidence exists.

## Execution order

1. Freeze the contract and feasibility comparison.
2. Implement the parser and native edge cases as one reviewable slice.
3. Add and execute the bounded smoke harness, correcting any mismatch against the independent reference.
4. Review code and docs together, collect measurements, and commit each completed slice on `main`.

## Remaining project schedule

| Week | Dates | Planned scope |
|---|---|---|
| 1 | Nov 2–8 | Format/implementation choice, contracts, parser, native tests, basic harness and measurements |
| 2 | Nov 9–15 | Expand single-record properties and bounds; strengthen independent reference checks |
| 3 | Nov 16–22 | Multi-record parser, sequence conformance, and explicitly seeded faults |
| 4 | Nov 23–Dec 2 | Experiments, reproduction, repairs, final report, and demo preparation |

The project presentation is December 3, 2026.

Week 1 smoke reference checks may overlap Week 2 preparation. They do not establish full byte-range-length verification or multi-record correctness. A native maximum-length test remains distinct from a CBMC proof at that input size.
