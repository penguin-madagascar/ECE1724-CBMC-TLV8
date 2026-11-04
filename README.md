# TLV8 Parser Verification with CBMC

ECE1724H final project: **Memory Safety and Format Conformance: A CBMC
Study of Multi-Record Binary Parsing**.

The project studies a small C11 parser for a project-defined, flat TLV8
format: one type byte, one payload-length byte, then that many payload
bytes. Decoded records refer to the input by offset without copying values.

## Week 1: November 2–8, 2026

Establish the format and API contracts, implement a minimal single-record
baseline, and build a reproducible basic CBMC harness. Later milestones
expand single-record verification, study record sequences and seeded faults,
and prepare the evaluation and final presentation.

Source, specifications, tests, and build configuration are tracked in Git.
Generated executables and raw experimental logs are ignored.
