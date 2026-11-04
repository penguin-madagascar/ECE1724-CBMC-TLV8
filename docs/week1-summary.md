# Week 1 results: format, contracts, and basic CBMC harness

**Completed:** November 4, 2026, within the proposal's November 2–8 milestone.
**Measured code revision:** `38a78631f38774d28641a249b4b5b643b329713a` on `main`.
The working tree was clean during all six recorded CBMC runs. Subsequent
documentation commits do not change the measured parser or harness.

## Decisions and delivered baseline

The feasibility study selected a project-defined TLV8 format and a self-authored
C11 parser. Each record has one type byte, one payload-length byte, and an opaque
payload. All types, empty values, and ordered duplicate types are legal. The
[format specification](format.md) records the alternatives, normative contract,
and independent mathematical record-boundary relation.

`tlv_parse_one` returns a type, length, offset relative to its supplied input,
and exact consumed byte count. It accepts an arbitrary suffix after a complete
first record. Header and value truncation return distinct errors with zeroed
named output fields. The parser performs no allocation, payload copy, or input
mutation. A sequence caller has a separate responsibility to consume all records.

The baseline includes the public interface, parser, native regressions, a CBMC
harness, Makefile targets, a measured experiment runner, and this report. Source,
specifications, tests, configuration, and reports are tracked in Git. Raw results
and build products are intentionally ignored.

## Environment and method

| Item | Recorded configuration |
|---|---|
| Host | Apple Silicon arm64, macOS 26.5 |
| CBMC | 6.11.0 (`cbmc-6.11.0`), installed through Homebrew |
| Compiler | Apple Clang 21.0.0 (`clang-2100.1.1.101`) |
| Python | 3.11.9; standard library only |
| C/model | C11, explicit CBMC `arm64` / `macos`, 64-bit pointers |
| Input bounds | Separate runs for `0 <= input_len <= 8` and `<= 16` |
| Loop unwinding | 17, with both loop-completion assertions checked in proof mode |
| Per-run timeout | 60 seconds; timed-out runs are unresolved and fail the check |

Every input byte is nondeterministic over its full 0–255 range. In particular,
the declared payload length is not restricted to fit the bounded input. The
harness allocates exactly the logical input size; its allocated empty-input
branch uses a zero-size object. Both NULL and non-NULL empty inputs are reachable.
Successful harness allocation is assumed; this allocation belongs to the harness,
not the allocation-free parser.

The independent oracle uses the immutable pre-call snapshot and widened
`2 + length` arithmetic. It checks status equivalence in both directions,
all decoded fields, exact consumption, payload interval boundaries, zero fields
on failure, and preservation of every input byte. It calls no production helper.
The proof also checks array bounds, pointers, pointer arithmetic, signed and
unsigned arithmetic, division, and shifts. Both emitted unwinding assertions
must succeed; cover results alone are not treated as proof.

## Measured results

`make check` exited zero. A separate clean rebuild also passed the native and
runner tests. The CBMC table records one measurement per configuration, rather
than a statistical performance comparison. Peak memory is the child process's
maximum resident set size from `os.wait4`; MiB means 1,048,576 bytes.

| Check | Maximum input bytes | Result | Wall time (s) | Peak RSS (MiB) |
|---|---:|---|---:|---:|
| Proof: safety and single-record contract | 8 | 94/94 properties pass | 0.372 | 38.28 |
| Proof: safety and single-record contract | 16 | 94/94 properties pass | 0.376 | 38.83 |
| Named path coverage | 8 | 9/9 goals reachable | 0.220 | 24.41 |
| Named path coverage | 16 | 9/9 goals reachable | 0.309 | 31.48 |
| Before/after assumption reachability | 8 | 4/4 goals reachable | 0.306 | 36.41 |
| Before/after assumption reachability | 16 | 4/4 goals reachable | 0.483 | 36.53 |

The 94 proof properties include both unwinding assertions and the library's
allocation assertions. The nine coverage goals are parser call and return,
empty NULL and non-NULL input, a one-byte header, a truncated value, successful
zero-length and nonzero-length values, and successful parsing with trailing data.
The four assumption goals check reachability before and after the input-length
bound and before and after the allocation-success assumption.

Native tests passed **267 cases**, both normally and with AddressSanitizer plus
UndefinedBehaviorSanitizer. These include all 256 type bytes, empty and truncated
inputs, opaque values, suffix/second-record calls, unchanged input, and a
255-byte payload in a complete 257-byte buffer and a truncated 256-byte buffer.
The runner's **10 regression tests** passed; they reject failed or unknown
properties, missing completion evidence, missing/unreachable cover goals, and
nonzero tool exits. A tiny-timeout integration probe returned unresolved results
and a nonzero exit as intended; it was followed by the successful baseline runs.

## Reproduction and tool details

From the repository root:

```sh
brew install cbmc
make check
```

Individual targets are `make test`, `make test-runner`, `make verify-smoke`,
`make cover-smoke`, and `make check-assumptions`. `make clean` removes executable
build products without deleting recorded evidence. Each CBMC summary under
`results/week1/` contains the actual command, exit code, input bound, unwinding,
wall and CPU times, peak RSS in bytes, tool versions, Git revision/dirty flag,
and SHA-256 hashes of the public header, parser, and harness. Raw CBMC JSON and
stderr are retained next to the summaries. Re-running a mode replaces that
mode's previous logs and summary; preserve copies before comparing runs.

Three CBMC integration details affect reproduction:

- `ENABLE_COVERAGE` enables the harness's `COVER` markers only for explicit path
  coverage. Ordinary proof and assumption runs leave these markers as no-ops;
  bare cover calls otherwise create missing-body failures in CBMC 6.11.0.
- Coverage and explicit unwinding assertions are incompatible. They run in
  separate processes; the proof requires every completion assertion to pass.
- `--cover assume` also reports unrelated built-in allocation-assertion goals
  unless `--no-built-in-assertions` is used. That flag is confined to the
  assumption run, yielding its four intended reachability goals. The proof keeps
  library assertions enabled. The runner checks goal statuses, since exit zero
  by itself does not establish that all coverage goals were reached.

## Interpretation and next milestone

The initial feasibility goal is met: the selected format and API have explicit
contracts, the parser is executable, and the independent basic harness produces
non-vacuous bounded results with manageable runtime and memory on this host.
The result establishes the stated single-record obligations only within the
recorded bounds and pointer/allocation assumptions. The maximum-length native
case is not a CBMC proof for 257-byte inputs. The specification is project-defined,
so agreement here is agreement with that specification, not external protocol
certification or an empirical finding about an existing third-party parser.

For November 9–15, expand single-record bounds and reference checks, including
the full 255-byte valid payload case. November 16–22 covers whole-sequence
behavior, caller/adapter responsibilities, any bounded output capacity, and
reachable non-equivalent seeded faults with replayed counterexamples. The
November 23–December 2 phase evaluates repairs, reproduces experiments, and
prepares the report and December 3 demonstration. Seeded defects must be
distinguished from defects found in an original implementation.
