---
name: Bug report
about: Report a reproducible defect in QuantumVista Studio or QShield PQC Enterprise
title: "[Bug] <component>: <short summary>"
labels: ["bug", "triage"]
assignees: []
---

<!-- SECURITY VULNERABILITIES: do NOT file here. Use private reporting, see SECURITY.md. -->

## Affected product

- [ ] QuantumVista Studio `v9.0.x` (`01-quantum-cloud-platform/`, `:8765`)
- [ ] QShield PQC Enterprise `v2.0.x` (`02-pqc-security-platform/`, `:8788`)
- [ ] Portfolio tooling (`scripts/`, `docs/`, CI)

**Component** (e.g. `cpp_core/shor_ecdlp_grover_engine.cpp`, `qshield/bitcoin/`, `POST /api/v1/bitcoin/hybrid-migrate`, `frontend/src/...`):

## Description

A clear and concise description of the bug.

## Steps to reproduce

```powershell
# exact commands / request payloads
```

## Expected behaviour

## Actual behaviour (logs, stack trace, HTTP status, screenshot)

```text
```

## Environment

| Item | Value |
| :--- | :--- |
| OS | Windows 11 / Ubuntu 24.04 / macOS ... |
| Compiler | MSVC 2022 17.x / GCC / Clang |
| Python | 3.11.x |
| Node.js | 20.x |
| `python -m quantumvista doctor` / `python -m qshield doctor` | `26/26` / `7/7` ? |

## Checklist

- [ ] I ran `powershell -ExecutionPolicy Bypass -File scripts/verify_all.ps1` and noted the failing stage
- [ ] I searched existing issues
- [ ] No private keys, tokens or production data are included in this report
