# 更新记录

[English below](#changes)

## 10.0.0（2026-12-23）

QuantumVista 10.0.0，QShield 3.0.0。仓库改叫“矛与盾”，只留下讲得清、核对得了的部分，围着一件事重写：旧密码里藏着一条直线，ML-KEM 怎样让这样的线消失。

**新的**

- 一个网页：转动私钥看底片，用尺子读出私钥，把每个点推歪，当场验算 2,051 道官方考题，改掉签名里的一个比特。计算都在浏览器里完成。
- 19,862 道官方考题（NIST ACVP、Wycheproof、比特币提案），固定版本，核对 SHA-256，CI 每次全部重跑。结果写进 `docs/VERIFICATION.md`，数字对不上就不通过。
- QShield 补齐了 FIPS 203、204、205：私钥检查、上下文、预哈希、外部 μ、SLH-DSA 的全部十二个参数集、SHA-2，以及长度不是整字节的消息。
- BIP-360 的 P2MR 地址和花费检查，按现行草案实现。
- QuantumVista 重写了 Shor 引擎：只输入公钥，精确算出每种读数的概率，同时报告两种成功率。`quantumvista shor` 在终端里画出底片。
- 留下来的每个模拟器引擎都和独立的工具（Qiskit、Stim、PyMatching、ldpc、NumPy）或公式（Grover 搜索）对过数，17 项比较都在允许的差异之内，表在 `docs/VERIFICATION.md` 末尾。
- C++ 代码能用 MSVC、GCC、Clang 编译，也能编译成 WebAssembly。`pip install` 时自动编译，发布页另有现成的 wheel。

**改正的**

- 9.x 说 BIP-360 是带抗量子签名的 P2QRH。现行草案叫 P2MR，不含任何抗量子签名。施诺尔加 ML-DSA 的双重签名是本项目自己的实验，现在就这样写。
- 找不到 C++ 库时，9.x 会悄悄用假的密码运算顶替。现在一律报错。
- 含噪模拟器把受控门和三比特门算错了：没有噪声时，Toffoli 门的保真度只有 0.56。
- 误差缓解“10.88 倍”的说法不成立：外推方法是看着正确答案挑的。现在方法事先定好，结果是多少就写多少。
- MPS 引擎的纠缠熵最多错一个比特，Lanczos 引擎会把没收敛的结果当成答案。两处都已重写。
- ECDSA 签名转换成 DER 格式时可能写出缓冲区之外，已修复。

**拿掉的**

- 编造的或会误导人的结果：氢化锂引擎（积分是编的）、XZZX 码“7.08 倍”、ZX 化简“−71 %”、反绝热退火“783 倍”、马约拉纳“4.25e8 倍”、比特币资源估算、所谓“线路级”的纠错模型、合规评分、量子威胁表、TLS 对比表、比特币“资产组合”。
- 从来没有和任何独立的东西核对过的引擎：玻色采样、Hubbard 模型、时间晶体、里德堡原子、晶格手术、QKD、脉冲模拟、HHL、QSVT、金融和物流求解器、OpenQASM 3 等。
- 两个 React 控制台、Docker 文件、启动脚本，提交在仓库里的 DLL。
- 旧代码和旧文档都还在 [v9.0.0](https://github.com/Johnson-Durui/QuantumVista-QShield/tree/v9.0.0)。

**核对时的两个发现**

- 多轮测量的表面码，PyMatching 把平行的边合并起来定权重，译得比我们好：码距 3 时逻辑错误率 0.0709，我们是 0.0852。
- 几种纠正方案一样轻时，两个译码器会挑不同的那个。4,000 次里，码距 3 有 181 次、码距 5 有 94 次结果因此不同，错误率一致。

**改名的**

- `01-quantum-cloud-platform/` 改成 `quantumvista/`，`02-pqc-security-platform/` 改成 `qshield/`。

## 9.0.0（2026-12-09）和更早

见 [v9.0.0 的更新记录](https://github.com/Johnson-Durui/QuantumVista-QShield/blob/v9.0.0/CHANGELOG.md)。里面有些说法不成立，改正的部分写在上面。

---

# Changes

## 10.0.0 (2026-12-23)

QuantumVista 10.0.0 and QShield 3.0.0. The repository is now called Spear and Shield. It keeps what can be explained and checked, rewritten around one thing: old locks hide a straight line, and ML-KEM makes such a line disappear.

**New**

- A web page: turn the secret key and watch the plate, read the key with a ruler, nudge every point, work through 2,051 official test cases on the spot, change one bit of a signature. All computing happens in the browser.
- 19,862 official test cases (NIST ACVP, Wycheproof, the Bitcoin proposals) at fixed versions with their SHA-256 checked, all run again by CI on every commit. The result is written to `docs/VERIFICATION.md`, and a number that differs is a failure.
- QShield completes FIPS 203, 204 and 205: checks of private keys, contexts, pre-hashing, external μ, all twelve SLH-DSA parameter sets, SHA-2, and messages whose length is not a whole number of bytes.
- P2MR addresses and spending checks after the current draft of BIP-360.
- QuantumVista has a new Shor engine: it is given the public key only, computes the exact probability of every reading, and reports two success rates. `quantumvista shor` draws the plate in the terminal.
- Every simulator engine that stayed was checked against an independent tool (Qiskit, Stim, PyMatching, ldpc, NumPy) or a known formula (Grover search). All 17 comparisons are within their limits; the table is at the end of `docs/VERIFICATION.md`.
- The C++ code builds with MSVC, GCC and Clang, and to WebAssembly. `pip install` compiles it; the release page also has ready-made wheels.

**Corrected**

- 9.x described BIP-360 as P2QRH with post-quantum signatures. The current draft is called P2MR and contains no post-quantum signature. The double signature of Schnorr plus ML-DSA is this project's own experiment and is now described as such.
- Without the C++ library, 9.x silently used fake cryptography in its place. Now that is an error.
- The noisy simulator applied controlled gates and three-qubit gates wrongly: without any noise, a Toffoli gate had a fidelity of 0.56.
- The "10.88x" error mitigation did not hold: the extrapolation was chosen by looking at the right answer. The method is now fixed beforehand and the result reported whatever it is.
- Entanglement entropies of the MPS engine were off by up to one bit, and the Lanczos engine returned results that had not converged. Both were rewritten.
- Converting an ECDSA signature to DER could write past the end of a buffer. Fixed.

**Removed**

- Results that were invented or misleading: the lithium hydride engine (its integrals were made up), "7.08x" for the XZZX code, "-71 %" for ZX simplification, "783x" for counterdiabatic annealing, "4.25e8x" for Majorana qubits, the Bitcoin resource estimate, the "circuit-level" error-correction model, the compliance score, the quantum threat table, the TLS comparison and the Bitcoin "portfolio".
- Engines that were never checked against anything independent: boson sampling, the Hubbard model, time crystals, Rydberg atoms, lattice surgery, QKD, pulse simulation, HHL, QSVT, the finance and logistics solvers, OpenQASM 3 and others.
- Both React consoles, the Docker files, the start scripts, and the DLLs that were committed to the repository.
- The old code and documents are still at [v9.0.0](https://github.com/Johnson-Durui/QuantumVista-QShield/tree/v9.0.0).

**Two findings from the comparison**

- For the surface code with repeated measurements, PyMatching with weights that merge parallel edges decodes better than we do: a logical error rate of 0.0709 against our 0.0852 at distance 3.
- When several corrections are equally light, two decoders pick different ones. Of 4,000 shots, 181 at distance 3 and 94 at distance 5 come out differently for that reason, while the error rates agree.

**Renamed**

- `01-quantum-cloud-platform/` is now `quantumvista/`, and `02-pqc-security-platform/` is now `qshield/`.

## 9.0.0 (2026-12-09) and earlier

See the [changelog of v9.0.0](https://github.com/Johnson-Durui/QuantumVista-QShield/blob/v9.0.0/CHANGELOG.md). Some of its claims do not hold; the corrections are listed above.
