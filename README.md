[English](README.en.md)

<a href="https://johnson-durui.github.io/QuantumVista-QShield/"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero.zh.dark.webp">
  <img src="docs/images/hero.zh.light.webp" width="1200" alt="矛与盾。旧锁里藏着一条直线，量子计算机一眼就能看见；新锁 ML-KEM 把每个点推歪一点，线就找不回来了。图是一张底片：左边的亮点排成一行行直线，尺子搭在一个亮点上，读出右 3、上 5，钥匙是 12；越往右，点被推得越歪，直线散成了雪花。">
</picture></a>

**[打开网页](https://johnson-durui.github.io/QuantumVista-QShield/)** · [装到自己的电脑](#装到自己的电脑) · [验证记录](docs/VERIFICATION.md) · [它做不到什么](#它做不到什么)

比特币的私钥是一个数：从起点出发，在一条曲线上跳了多少步。别人只看得见落点，普通计算机很难倒推回去；量子计算机却能把落点变成一张底片，亮点排成直线，用尺子量一量斜率，就读出了私钥。

新的抗量子密码里，ML-KEM 和 ML-DSA 给每一步都加一点误差。直线散了，尺子没有地方搭。第三种，SLH-DSA，只靠哈希函数，里面本来就没有直线。

这里有一个网页和两个程序，讲的就是这件事，而且都真的在算：上图的每一粒，都是模拟器按精确概率抽出的一次读数。图的右边是示意：同一条小曲线，人为加了误差，不是在攻击 ML-KEM。

<a href="https://johnson-durui.github.io/QuantumVista-QShield/"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film.zh.dark.webp">
  <img src="docs/images/film.zh.light.webp" width="720" alt="网页录像。转动私钥，底片上的直线跟着转，尺子量出新的私钥；再把误差加上去，亮点一个个消失，尺子读不出东西了。">
</picture></a>

网页打开就能用，手机也行，所有计算都在你的浏览器里：

- 转动私钥，看底片跟着转；或者让网页藏一个，你用尺子把它读出来。
- 把每个点推歪一点，看直线什么时候消失。
- 按一下按钮，让浏览器当场算完 2,051 道官方考题，也就是 NIST 等机构公布的输入和标准答案。
- 写一句话，签上名，再改掉签名里的一个比特，看它作废。

## 装到自己的电脑

```bash
git clone https://github.com/Johnson-Durui/QuantumVista-QShield.git
cd QuantumVista-QShield
pip install ./qshield ./quantumvista
qshield conformance
quantumvista shor
```

`qshield conformance` 跑随仓库附带的官方考题，要一两分钟；`quantumvista shor` 在终端里画出底片并读出私钥。

需要 Python 3.10 以上和一个 C++20 编译器：Windows 装 Visual Studio 2022 生成工具，Ubuntu 装 `build-essential`，macOS 装 Xcode 命令行工具。Ubuntu 和 Homebrew 的 Python 不让直接 `pip install`，先运行 `python3 -m venv .venv && . .venv/bin/activate`。

不想装编译器，就到 [Releases](../../releases) 下载现成的 wheel，有 Windows（x64）、Linux（x86-64）和 macOS（苹果芯片）的。

## 两个程序

### QuantumVista

量子线路模拟器，矛就是它的 Shor 引擎。下面是它在终端里画的底片：每一格是一步，圆点是读数堆起来的地方，实心的几个正好在尺子上。

```console
$ quantumvista shor
The curve y² = x³ + 7 (mod 43) has 31 points.
Start G = (2, 12), public key Q = (37, 36).
From G and Q alone, 19 simulated qubits give 16384 readings.
They pile up here:

  · · · · · · · · · · · · · · · · · · · · · ● · · · · · · · · ·
  · · · · · · · · ○ · · · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · · · · · · · ○ · · · ·
  · · · · · · · · · · · · · ○ · · · · · · · · · · · · · · · · ·
  ○ · · · · · · · · · · · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · ● · · · · · · · · · · · ·
  · · · · · ○ · · · · · · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · · · · ○ · · · · · · ·
  · · · · · · · · · · ○ · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · · · · · · · · · ○ · ·
  · · · · · · · · · · · · · · · + · · · · · · · · · · · · · · ·
  · · ○ · · · · · · · · · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · ○ · · · · · · · · · ·
  · · · · · · · ○ · · · · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · · · · · · ○ · · · · ·
  · · · · · · · · · · · · ● · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · ○
  · · · · · · · · · · · · · · · · · ○ · · · · · · · · · · · · ·
  · · · · ○ · · · · · · · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · · · ○ · · · · · · · ·
  · · · · · · · · · ● · · · · · · · · · · · · · · · · · · · · ·

Measure  3 right of the centre, 5 up
Divide   3 × 12 = 36 = 31 + 5
Check    12 hops from G land on Q: the secret key is 12

One reading gives the key with probability 87.0%,
or 91.9% if up to 9 nearby readings are checked against Q.
```

它还能模拟含噪线路、张量网络、自旋链和量子纠错码。每个引擎算什么、精确不精确、和哪个独立的工具或公式比过、差了多少，[一张表](quantumvista/README.md)写清楚。

### QShield

从零手写的抗量子密码库，不依赖任何别的密码库。给文件签名，改一个词，签名就作废：

```console
$ qshield keygen --label me
Passphrase:
Repeat it:
ML-DSA-65 key "me", id 55213efee08110b5
public key 1952 bytes, fingerprint 050f6467a7e2f7455be070946a217884
$ qshield sign note.txt --key me
Passphrase:
wrote note.txt.sig (3309 bytes)
$ qshield verify note.txt --key me --signature note.txt.sig
valid
# now change one word in note.txt
$ qshield verify note.txt --key me --signature note.txt.sig
INVALID
```

它也能加密文件，在源代码里找出量子计算机能破解的算法，看一个比特币地址暴露了什么。用法见 [qshield/README.md](qshield/README.md)。

## 可以自己核对的几件事

- **密码算法用官方考题验过。** NIST、Wycheproof 和比特币提案公布的 19,862 道题，通过 18,885 道，不通过 0 道，跳过 977 道。为什么跳过，写在 [docs/VERIFICATION.md](docs/VERIFICATION.md#why-cases-are-skipped)。
- **没有后备方案。** 找不到 C++ 库、输入长度不对，一律报错，不会悄悄换成别的库或编一个答案。测试会把库藏起来再试一遍：[test_no_library.py](qshield/tests/test_no_library.py)。
- **矛只拿到公钥。** 模拟器的输入里没有私钥。它算出的全部 16,384 个概率，和另一份独立写的 NumPy 程序一致。
- **比特币的部分只说提案里写了的。** BIP-360 的 P2MR 地址按现行草案实现，官方向量全部通过。这份草案不含任何抗量子签名。

## 它怎么工作

```mermaid
flowchart LR
  T["NumPy · Qiskit · Stim<br>PyMatching · ldpc"] -. 对数 .-> A
  V["NIST · Wycheproof · BIP<br>官方考题"] -. 考 .-> B
  A["QuantumVista<br>量子线路模拟器，C++"] --> W["WebAssembly"]
  B["QShield<br>抗量子密码库，C++"] --> W
  W --> P["网页"]
  A --> C["命令行 quantumvista"]
  B --> D["命令行 qshield"]
```

网页和命令行用的是同一份 C++ 源代码。改了源代码，两边一起变，两边都要重新通过考题。

### 矛

曲线是 y² = x³ + 7，和比特币用的是同一个式子，只是数字小得多：x 和 y 只取 0 到 42，一共 31 个点。模拟器用 19 个量子比特精确算出 Shor 算法每种读数的概率。亮点满足 x × d = y（数到 31 从 0 重数），所以量出 x 和 y 就能算出私钥 d。

### 盾

最上面那张图的右边是示意：还是那条小曲线，每一步人为加了随机误差，用来说明道理。真的 ML-KEM 规模大得多：ML-KEM-768 的公钥是一组有 768 个未知数的方程，每个结果都被推歪了 −2 到 2。没有误差，中学学过的消元法几秒钟就能把它解出来；有了误差，消元法只会算出错数，已知最好的攻击所需的时间也随未知数的个数指数增长。

## 验算结果

[![CI](https://github.com/Johnson-Durui/QuantumVista-QShield/actions/workflows/ci.yml/badge.svg)](https://github.com/Johnson-Durui/QuantumVista-QShield/actions/workflows/ci.yml)

<!-- evidence:start (written by scripts/verification.py, do not edit) -->
| 算法 | 考题出自 | 考题 | 通过 | 不通过 | 跳过 |
|---|---|---:|---:|---:|---:|
| ML-KEM (FIPS 203) | NIST ACVP, Wycheproof | 2,226 | 2,226 | 0 | 0 |
| ML-DSA (FIPS 204) | NIST ACVP, Wycheproof | 2,473 | 2,473 | 0 | 0 |
| SLH-DSA (FIPS 205) | NIST ACVP | 3,090 | 2,496 | 0 | 594 |
| SHA-2, SHA-3, HMAC | NIST ACVP, Wycheproof | 10,396 | 10,356 | 0 | 40 |
| AES-256-GCM | NIST ACVP, Wycheproof | 376 | 105 | 0 | 271 |
| X25519 | Wycheproof | 518 | 518 | 0 | 0 |
| secp256k1, Schnorr, Taproot, P2MR | Wycheproof, bitcoin/bips | 783 | 711 | 0 | 72 |
| **合计** | | **19,862** | **18,885** | **0** | **977** |

模拟器不是密码，没有官方考题，所以和独立的工具比：Qiskit、Stim、PyMatching、ldpc 和 NumPy。17 项比较里有 17 项在允许的差异之内，表在 [docs/VERIFICATION.md](docs/VERIFICATION.md) 的末尾。
<!-- evidence:end -->

重跑一遍：

```bash
python scripts/fetch_vectors.py
python scripts/verification.py --check
```

第一条命令从固定的版本下载考题，并核对每个文件的 SHA-256；第二条全部重算，和上面的表有一个数对不上就报错。CI 每次提交都这样做。

## 它做不到什么

- 曲线很小。真的比特币曲线约有 1.16 × 10⁷⁷ 个点，这样大的线路模拟不了，能破解它的量子计算机也还没有造出来。
- 代码没有经过安全审计，没有防范侧信道攻击。不要用它保护真实的东西。
- 通过考题说明实现和标准一致，不等于 NIST 的认证。
- “抗量子”指的是目前没有已知的有效攻击，不是数学上的证明。
- 施诺尔签名加 ML-DSA 的双重签名是本项目自己的实验，不是比特币的提案。

## 开发

```bash
pip install -e "./qshield[dev]" -e "./quantumvista[dev]" ziglang==0.17.1
pytest qshield/tests
pytest quantumvista/tests
python scripts/build_wasm.py
node scripts/test_site.mjs
```

编译 WebAssembly 用的是 Zig，不需要 Emscripten。目录、规矩和怎样加一组新考题写在 [CONTRIBUTING.md](CONTRIBUTING.md)，改动记录在 [CHANGELOG.md](CHANGELOG.md)，安全问题请看 [SECURITY.md](SECURITY.md)。

## 许可证

代码用 [MIT 许可证](LICENSE)。官方考题属于各自的发布者，来源和版本写在 [docs/VERIFICATION.md](docs/VERIFICATION.md)。
