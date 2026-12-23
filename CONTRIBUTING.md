# 参与开发

[English below](#contributing)

## 目录

| 目录 | 内容 |
|---|---|
| `site/` | 网页。原生 JavaScript，没有框架，也没有打包步骤 |
| `qshield/cpp_core/`、`qshield/qshield/` | 密码库的 C++ 源代码和 Python 包 |
| `quantumvista/cpp_core/`、`quantumvista/quantumvista/` | 模拟器的 C++ 源代码和 Python 包 |
| `scripts/` | 下载考题、编译 WebAssembly、检查网页、生成验证记录 |
| `docs/VERIFICATION.md` | 由 `scripts/verification.py` 生成，不要手改 |

## 规矩

1. 不编造。算不出来就报错，不换成别的库，也不返回一个看起来像样的答案。
2. 写在网页和 README 里的数字，都要能用一条命令重新算出来；能写成测试的就写成测试。
3. 改了 C++ 源代码，要重新跑 `qshield conformance`、`python scripts/build_wasm.py` 和 `node scripts/check_wasm.mjs`。
4. 编译警告当作错误：`python qshield/cpp_core/build_native.py --strict`。
5. 改了网页，运行 `node scripts/test_site.mjs`，再运行 `npm ci --prefix scripts` 和 `node scripts/test_page.mjs`。后一个在 Chrome 里把网页点一遍。

自己写的小程序不要放在仓库的根目录里运行。根目录下就有名叫 `qshield` 和 `quantumvista` 的文件夹，Python 会先找到它们，而不是装好的包。

## 加一组官方考题

1. 在 `scripts/fetch_vectors.py` 里写上文件和固定的提交号，运行 `python scripts/fetch_vectors.py --update-lock`，SHA-256 会记进 `scripts/vectors.lock.json`。
2. 在 `scripts/vector_packs.py` 里把它转成统一的格式，运行 `python scripts/fetch_vectors.py --pack`。
3. 如果是新的运算，在 `qshield/qshield/conformance/runner.py` 里接上；网页也要用的话，再改 `site/js/cases.mjs`。
4. 运行 `python scripts/verification.py`，把重新生成的表一起提交。跳过的题必须写明原因。

---

# Contributing

## Folders

| Folder | Content |
|---|---|
| `site/` | The page. Plain JavaScript, no framework, no bundling step |
| `qshield/cpp_core/`, `qshield/qshield/` | C++ source and Python package of the cryptography |
| `quantumvista/cpp_core/`, `quantumvista/quantumvista/` | C++ source and Python package of the simulator |
| `scripts/` | Download the test cases, build WebAssembly, check the page, write the verification record |
| `docs/VERIFICATION.md` | Written by `scripts/verification.py`; do not edit it by hand |

## Rules

1. Nothing is made up. What cannot be computed is an error; no other library steps in and no plausible answer is returned.
2. Every number on the page and in the READMEs can be computed again with a command. Where a test can hold it, write the test.
3. After a change to the C++ source, run `qshield conformance`, `python scripts/build_wasm.py` and `node scripts/check_wasm.mjs`.
4. Compiler warnings are errors: `python qshield/cpp_core/build_native.py --strict`.
5. After a change to the page, run `node scripts/test_site.mjs`, then `npm ci --prefix scripts` and `node scripts/test_page.mjs`, which clicks through the page in Chrome.

Do not run programs of your own from the root of the repository. The folders `qshield` and `quantumvista` lie there, and Python finds them before the installed packages.

## Adding a set of official test cases

1. Name the files and the fixed commit in `scripts/fetch_vectors.py` and run `python scripts/fetch_vectors.py --update-lock`; the SHA-256 of each file goes into `scripts/vectors.lock.json`.
2. Turn them into the common format in `scripts/vector_packs.py` and run `python scripts/fetch_vectors.py --pack`.
3. For a new operation, connect it in `qshield/qshield/conformance/runner.py`; if the page should use it too, in `site/js/cases.mjs`.
4. Run `python scripts/verification.py` and commit the tables it writes. Every skipped case needs a reason.
