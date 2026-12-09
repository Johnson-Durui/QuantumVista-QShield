# Contributing Guide / 贡献指南

Thank you for helping improve **QuantumVista Studio `v9.0.0`** and **QShield PQC Enterprise `v2.0.0`**. This monorepo ships **33 native C++20 AVX2/OpenMP engines** (26 + 7), two FastAPI back ends and two React 18 / TypeScript consoles. Every pull request must keep all of them green.

> Security issues: **do not** open a public issue — follow [`SECURITY.md`](SECURITY.md).

---

## 1. Repository Layout

| Path | Product | Stack |
| :--- | :--- | :--- |
| `01-quantum-cloud-platform/` | QuantumVista Studio `v9.0.0` (`:8765`) | 26 C++20 engines · Python 3.11 `quantumvista/` · React 18 `frontend/` |
| `02-pqc-security-platform/` | QShield PQC Enterprise `v2.0.0` (`:8788`) | 7 zero-dependency C++20 engines · Python 3.11 `qshield/` · React 18 `frontend/` |
| `docs/` | Portfolio architecture, API, benchmark, whitepaper, SVG figures | Markdown + SVG |
| `scripts/` | Verification, strict audit, chart generation, GitHub pre-flight | Python + PowerShell |

## 2. Development Environment

- Windows 10/11 with **MSVC 2022** (BuildTools/Community/Professional/Enterprise) — or Linux with GCC ≥ 11 / Clang ≥ 14.
- **Python 3.11**, **Node.js 20+**.
- Keep virtual environments and `node_modules` **inside each sub-repo** (`01-*/.venv`, `02-*/.venv`, `*/frontend/node_modules`) — they are git-ignored.

```powershell
cd 01-quantum-cloud-platform
python -m venv .venv ; .\.venv\Scripts\pip install -e ".[cloud,dev]"
cd ..\02-pqc-security-platform
python -m venv .venv ; .\.venv\Scripts\pip install -e ".[enterprise,dev]"
```

## 3. C++20 Engine Standard (33 engines, zero warnings)

Every `cpp_core/*.cpp` file must compile under:

```
cl /nologo /utf-8 /W4 /WX /O2 /arch:AVX2 /openmp /std:c++20 /EHsc /c <engine>.cpp
```

Rules:

1. **Zero warnings** — `/W4 /WX` is a hard gate (`scripts/audit_portfolio_strict.py`).
2. **Registration parity** — each new `.cpp` must be listed in **both** `cpp_core/build_native.py` and `cpp_core/CMakeLists.txt` (`scripts/verify_portfolio_links_and_versions.py` enforces 1-to-1 parity: `26` + `7` = `33`).
3. **C ABI** — export with `extern "C" __declspec(dllexport)` (POSIX: visibility default), plain POD arguments, caller-owned output buffers, explicit length parameters, integer status codes (`0` = OK, negative = error). Never throw across the ABI.
4. **Determinism** — seeded PRNGs (`SplitMix64` / per-trial seeding) so OpenMP runs are bit-reproducible.
5. **Bounds** — validate every size argument (qubit counts, register bits, buffer lengths) before allocation; reject instead of clamp silently.
6. **No hidden shortcuts** — simulators must evolve real amplitudes (e.g. the Shor ECDLP engine must derive `d` from 2D inverse-QFT peaks, never echo the input secret).

## 4. Zero-OpenSSL PQC & KAT Standard (QShield)

1. **No external crypto libraries** (no OpenSSL, libsodium, libsecp256k1, liboqs) in `02-pqc-security-platform/cpp_core/`.
2. Every primitive needs **official Known-Answer Tests**: NIST FIPS 180-4 / 202 / 203 / 204 / 205, SP 800-38D, RFC 7748, RFC 6979, BIP-340 vectors, Bitcoin Core `HASH160` / Bech32 / Bech32m vectors.
3. Every signature / AEAD / hybrid witness needs **1-bit tamper rejection tests** (message, signature, public key, sighash, tag, nonce, AAD as applicable).
4. Secret comparisons must be **constant-time**; secret buffers must be **zeroized** on failure paths.
5. KATs are exposed via the native self-test (`qshield doctor`) and pytest (`tests/test_native_core_kats.py`, `tests/test_bitcoin_secp256k1_pqc.py`).

## 5. Python Back-End Rules

- Python 3.11, type hints, `from __future__ import annotations`.
- **0 Python AST security findings**: no bare `except:`, no `eval`/`exec`, no `os.system`, no mutable default arguments.
- Every new endpoint → Pydantic v2 request model with explicit bounds, an in-process ASGI pytest, and an entry in `docs/API_REFERENCE.md` + the sub-repo `docs/API_REFERENCE.md`.
- Run pytest with an out-of-tree cache: `python -m pytest -q -o cache_dir=<outside-repo>/pytest-cache`.

## 6. Frontend Rules (Vite + React 18 + TypeScript)

- `npx tsc --noEmit` → **0 errors**; `npm run build` → **0 chunk-size warnings** (lazy `React.lazy` workspaces).
- Both **dark and light** themes must render every new workspace.
- **Forbidden UI strings** (enforced by the portfolio verifier): `通俗白话`, `求职赛道`, `面试解说`, `PlainVsPhysicsBanner`, `IntuitionLabPage`, `INTERVIEW_GUIDES`.
- Typed API clients only (`apiClient.ts` / `api/client.ts`) aligned with back-end schemas.

## 7. One-Click Pre-PR Checklist

```powershell
# 1. Full end-to-end pipeline (portfolio audit + both back ends + examples + both front ends + GitHub pre-flight)
powershell -ExecutionPolicy Bypass -File scripts/verify_all.ps1 -StopOnFailure

# 2. Strict 33-engine MSVC /W4 /WX + Python AST audit (writes docs/AUDIT_REPORT_33_ENGINES.json)
python scripts/audit_portfolio_strict.py

# 3. GitHub pre-flight: secrets, tracked caches, OSS files, AST, Markdown links
python scripts/github_preflight_audit.py

# 4. Regenerate SVG figures if benchmarks changed
python scripts/generate_benchmark_charts.py
```

- [ ] `scripts/verify_all.ps1` — all stages **PASS**
- [ ] `scripts/audit_portfolio_strict.py` — `33/33` engines, `0` AST findings
- [ ] `scripts/github_preflight_audit.py` — exit `0`
- [ ] Docs updated (README / README_EN / API / CHANGELOG)
- [ ] No `.venv`, `node_modules`, `__pycache__`, `.pytest_cache`, `*.db` committed

## 8. Commit & PR Conventions

- [Conventional Commits](https://www.conventionalcommits.org/): `feat(qshield-bitcoin): ...`, `fix(cpp-core): ...`, `docs: ...`, `ci: ...`.
- One logical change per PR; fill in [`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md).
- Benchmarks claimed in docs must be reproducible by a script in this repo — no estimated or fabricated numbers.

---

## 中文速览

1. **C++20**：33 个引擎必须通过 `/W4 /WX /O2 /arch:AVX2 /openmp /std:c++20 /utf-8` 零告警编译，并同时登记到 `build_native.py` 与 `CMakeLists.txt`。
2. **抗量子密码**：零 OpenSSL / 零外部密码库；所有原语需官方 KAT + 1-bit 篡改拒绝测试；秘密比较恒定时间、失败路径清零。
3. **Python**：`0` 项 AST 安全告警；新端点需 Pydantic 边界校验、进程内 ASGI 测试与 API 文档。
4. **前端**：`tsc --noEmit` 0 错误、Vite 无超限分包警告、深浅双主题、禁止出现约定禁用词。
5. **提交前一键验收**：`powershell -ExecutionPolicy Bypass -File scripts/verify_all.ps1 -StopOnFailure`。
