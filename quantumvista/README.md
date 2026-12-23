# QuantumVista

**中文** · [English](#english) · [回到矛与盾](../README.md)

用 C++20 写的量子线路模拟器，Python 调用。每个引擎都和独立的工具或公式对过数：NumPy、Qiskit、Stim、PyMatching、ldpc，Grover 搜索用的是解析式。下表的数字来自 `tests/reference/run_reference.py`，可以自己重跑。这里没有量子硬件；编译器用的三台“设备”是虚构的，名字后面都标着 simulated。

| 引擎 | 计算什么 | 精确还是近似 | 对照 | 最大差异 |
|---|---|---|---|---|
| 态矢量 | 最多 24 比特线路的振幅 | 精确 | Qiskit 2.6.3 | 1.4e-15 |
| 密度矩阵 | 最多 10 比特的含噪线路：去极化、T1、退相位、读出误差 | 对噪声模型精确 | NumPy，逐个写出 Kraus 算符 | 1.0e-15 |
| 稳定子 | 最多 2048 比特的 Clifford 线路，按次采样 | 精确采样 | Stim 1.16.0 | 20 条线路的可能结果集合全部相同 |
| MPS | 一维线路，最多 256 比特：每个比特的 ⟨Z⟩ 和每条键的纠缠熵 | 不截断时精确；截断的权重会报告 | NumPy，完整态矢 | 5.6e-15 |
| 含噪 MPO | 一维含噪线路，最多 128 比特 | 不截断时精确 | NumPy，Kraus 算符 | 1.3e-14 |
| TEBD | 自旋链的时间演化，最多 64 个自旋 | 近似：Trotter 误差随步长平方下降 | NumPy，exp(-iHt) | 5.3e-5（64 步的 Trotter 误差） |
| Lanczos | 泡利算符和的最低能级，3 到 16 比特，附残差和是否收敛 | 迭代，收敛到 1e-9 | NumPy，完全对角化 | 4.9e-9 |
| VQE | 分层拟设的能量和参数平移梯度，最多 14 比特 | 精确 | NumPy 和有限差分 | 5.9e-11 |
| 表面码（完美测量） | 逻辑错误率，精确最小权匹配和 Union-Find | 蒙特卡洛 | PyMatching 2.4.0，逐次比较匹配权重 | 2400 次中 0 次不同 |
| 表面码（多轮含错测量） | 唯象噪声模型的逻辑错误率 | 蒙特卡洛 | Stim 1.16.0 采样，PyMatching 比较权重 | d = 3 时 0.0852 对 0.0826，权重 0 差异 |
| BP+OSD | 双变量自行车码（[[72,12,6]]、[[144,12,12]]）的逻辑错误率 | 蒙特卡洛 | ldpc 2.4.1，相同设置 | p = 0.03 时 0.0393 对 0.0393 |
| Grover | 最多 16 比特的搜索；标记项来自一个玩具哈希，不是 SHA-256 | 精确 | 解析式 sin²((2k+1)θ) | 1.8e-13 |
| Shor（椭圆曲线） | p ≤ 1021 的小曲线上的离散对数，给出两种成功率：一次取整，以及最多九个候选逐个用 Q 验证 | 精确 | NumPy，二维 FFT | 7.8e-16 |

PyMatching 如果用 Stim 错误模型给出的权重（合并平行边），在多轮测量的模型上比我们的均匀权重更好：d = 3 时 0.0709 对 0.0852。

另外在 Python 里：OpenQASM 2 读写、SABRE 路由的编译器（测试里每条编译后的线路都和原线路比较）、零噪声外推（外推方法事先固定）、STO-3G 下的 H2（和 PySCF、OpenFermion 的数值相差不到 1e-7 Ha）和 HeH+（和 Szabo、Ostlund 教科书的 −2.860662 Ha 相差 3.3e-6 Ha，书中只给到六位小数）。

```
pip install "./quantumvista[server]"   # 安装时编译 C++ 库，需要 C++20 编译器
quantumvista doctor                    # 用已知结果检查库
quantumvista shor                      # 在终端里画出 Shor 算法的底片，读出私钥
quantumvista run circuit.qasm          # 模拟一条 OpenQASM 2 线路
quantumvista serve                     # 本地 JSON 接口，只监听 127.0.0.1，启动时打印令牌
```

测试：`pip install "./quantumvista[dev]"`，然后在 `quantumvista/` 里运行 `python -m pytest`。

<a id="english"></a>
## English

A quantum circuit simulator written in C++20 and driven from Python. Every engine is checked against an independent tool or a known formula: NumPy, Qiskit, Stim, PyMatching, ldpc, and for Grover search the closed form. The numbers below come from `tests/reference/run_reference.py`; run it yourself to reproduce them. There is no quantum hardware here; the three devices the compiler targets are made up and carry "simulated" in their names.

| Engine | What it computes | Exact or approximate | Compared with | Largest difference |
|---|---|---|---|---|
| State vector | amplitudes of circuits with up to 24 qubits | exact | Qiskit 2.6.3 | 1.4e-15 |
| Density matrix | noisy circuits with up to 10 qubits: depolarizing, T1, dephasing, readout error | exact for the noise model | NumPy, explicit Kraus operators | 1.0e-15 |
| Stabilizer | Clifford circuits with up to 2048 qubits, sampled shot by shot | exact sampling | Stim 1.16.0 | same set of possible outcomes in 20 of 20 circuits |
| MPS | one-dimensional circuits with up to 256 qubits: ⟨Z⟩ of each qubit, entanglement of each bond | exact without truncation; dropped weight is reported | NumPy, full state vector | 5.6e-15 |
| Noisy MPO | noisy one-dimensional circuits with up to 128 qubits | exact without truncation | NumPy, Kraus operators | 1.3e-14 |
| TEBD | time evolution of spin chains with up to 64 spins | approximate: the Trotter error falls with the square of the step | NumPy, exp(-iHt) | 5.3e-5 (Trotter error, 64 steps) |
| Lanczos | lowest levels of sums of Pauli operators, 3 to 16 qubits, with residuals and a convergence flag | iterative, converged to 1e-9 | NumPy, full diagonalisation | 4.9e-9 |
| VQE | energy and parameter-shift gradient of a layered ansatz, up to 14 qubits | exact | NumPy and finite differences | 5.9e-11 |
| Surface code, perfect measurement | logical error rate with exact minimum-weight matching and Union-Find | Monte Carlo | PyMatching 2.4.0, matching weights shot by shot | 0 of 2400 differ |
| Surface code, repeated noisy measurement | logical error rate in the phenomenological noise model | Monte Carlo | Stim 1.16.0 sampling, PyMatching weights | 0.0852 against 0.0826 at d = 3; weights identical |
| BP+OSD | logical error rate of bivariate bicycle codes ([[72,12,6]], [[144,12,12]]) | Monte Carlo | ldpc 2.4.1, same settings | 0.0393 against 0.0393 at p = 0.03 |
| Grover | search on up to 16 qubits; the marked items come from a toy hash, not SHA-256 | exact | closed form sin²((2k+1)θ) | 1.8e-13 |
| Shor, elliptic curves | discrete logarithms on small curves (p ≤ 1021), with two success rates: one rounding, and up to nine candidates each checked against Q | exact | NumPy, 2D FFT | 7.8e-16 |

PyMatching with weights from Stim's error model (parallel edges merged) decodes the repeated-measurement model better than our uniform weights: 0.0709 against 0.0852 at d = 3.

Also in Python: OpenQASM 2 input and output, a compiler with SABRE routing (the tests compare every compiled circuit with the original), zero-noise extrapolation (the extrapolation is fixed before the run), and STO-3G calculations for H2 (within 1e-7 Ha of PySCF and OpenFermion) and HeH+ (3.3e-6 Ha from the −2.860662 Ha in Szabo and Ostlund's textbook, which gives six decimals).

```
pip install "./quantumvista[server]"   # compiles the C++ library during installation (needs a C++20 compiler)
quantumvista doctor                    # checks the library against known results
quantumvista shor                      # draws the plate of Shor's algorithm and reads the secret key off it
quantumvista run circuit.qasm          # simulates an OpenQASM 2 circuit
quantumvista serve                     # local JSON API on 127.0.0.1 only; prints a token at start-up
```

Tests: `pip install "./quantumvista[dev]"`, then `python -m pytest` inside `quantumvista/`.
