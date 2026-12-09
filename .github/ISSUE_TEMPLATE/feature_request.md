---
name: Feature request
about: Propose a new engine, algorithm, endpoint, workspace or documentation improvement
title: "[Feature] <area>: <short summary>"
labels: ["enhancement"]
assignees: []
---

## Target product

- [ ] QuantumVista Studio (quantum simulation / QEC / compiler / cryptanalysis)
- [ ] QShield PQC Enterprise (PQC primitives / KMS / PKI / CBOM / Bitcoin PQC migration)
- [ ] Portfolio tooling / docs / CI

## Problem statement

What problem does this solve, and for whom?

## Proposed solution

Describe the API / engine / UI behaviour. For new C++20 engines include the exported C ABI signatures and validation bounds.

## Scientific / standards references

Papers, NIST FIPS / SP, IETF RFCs, BIPs that define the expected behaviour and test vectors.

## Acceptance criteria

- [ ] Compiles under MSVC `/W4 /WX /O2 /arch:AVX2 /openmp /std:c++20 /utf-8` (if C++)
- [ ] Registered in `build_native.py` **and** `CMakeLists.txt` (if C++)
- [ ] Official KAT / numerical-invariant tests + 1-bit tamper tests (if crypto)
- [ ] Pytest + docs (`docs/API_REFERENCE.md`, READMEs, `CHANGELOG.md`)
- [ ] `scripts/verify_all.ps1` remains fully green

## Alternatives considered
