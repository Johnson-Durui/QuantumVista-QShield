# 比特币量子密码分析与后量子迁移技术白皮书

**Bitcoin Quantum Cryptanalysis and Post-Quantum Migration: Shor-ECDLP over secp256k1, Grover on SHA256d, and BIP-360 Hybrid Witnesses**

| 项目 | 内容 |
|---|---|
| 文档版本 | 1.0（对应 QuantumVista Studio v9.0.0 / QShield PQC Enterprise v2.0.0） |
| 适用范围 | 本仓库 33 个 C++20 引擎中的密码分析引擎与比特币 PQC 引擎的理论伴随文档 |
| 性质 | 防御性、教育性技术研究；所有量子攻击仅在玩具曲线上做精确态矢量仿真 |
| 相关文档 | [项目总览](../README.md) · [基准报告](BENCHMARK_REPORT.md) · [架构与 ADR](ARCHITECTURE_AND_ADR.md) · [API 参考](API_REFERENCE.md) · [QuantumVista](../01-quantum-cloud-platform/README.md) · [QShield](../02-pqc-security-platform/README.md) |

![Bitcoin quantum threat and PQC migration dashboard](figures/bitcoin_quantum_pqc_dashboard.svg)

---

## Abstract

Bitcoin authorizes spending with ECDSA and BIP-340 Schnorr signatures over the elliptic curve secp256k1, and secures block production with double SHA-256 proof-of-work. A cryptographically relevant fault-tolerant quantum computer (CRQC) running Shor's algorithm would solve the elliptic-curve discrete logarithm problem (ECDLP) in polynomial time, recovering the private key of any output whose public key is visible on-chain or in the mempool. Grover's algorithm, in contrast, offers only a quadratic speed-up against SHA256d mining and HASH160 preimages, and parallelizes poorly.

This whitepaper is the theory companion of two products in this repository: **QuantumVista Studio v9.0.0** (26 C++20 engines, including the new `shor_ecdlp_grover_engine.cpp`) and **QShield PQC Enterprise v2.0.0** (7 zero-dependency C++20 engines, including the new `bitcoin_secp256k1_pqc_engine.cpp`), 33 C++20 engines in total. We (i) derive Shor's ECDLP algorithm on $E(\mathbb{F}_p)$, including the two-dimensional inverse QFT, the dual-lattice "ridge" relation and the non-power-of-two rounding analysis, and work a fully verified toy instance on $y^2 = x^3 + 7 \bmod 11$; (ii) survey peer-reviewed logical and physical resource estimates for 256-bit ECDLP and RSA-2048; (iii) classify Bitcoin's exposure tiers (P2PK, Taproot P2TR, address reuse, mempool front-running) with a Poisson race model; (iv) quantify why Grover against PoW is not the primary threat; and (v) analyze BIP-360/P2QRH hybrid Schnorr + ML-DSA / SLH-DSA witnesses, their SegWit weight, block throughput, commit-reveal protection and migration timelines aligned with NIST IR 8547 and CNSA 2.0. Every number is labeled as a literature citation, a reproducible computation in this document, or a model output of this repository's engines. All attack code is restricted to toy curves for education and defense.

**Keywords:** Shor's algorithm, ECDLP, secp256k1, Grover search, fault-tolerant resource estimation, surface code, qLDPC, BIP-340, BIP-360, P2QRH, ML-DSA, SLH-DSA, SegWit weight, post-quantum migration.

---

## 1. 引言与数据标注约定 / Introduction and Labeling Convention

比特币的安全性建立在两个相互独立的密码学假设之上：

1. **授权（Authorization）**：secp256k1 上的 ECDLP 困难性。私钥 $d \in [1, n-1]$，公钥 $Q = dG$。ECDSA（BIP-66 DER 编码，配合 low-S 规则）与 BIP-340 Schnorr 签名的不可伪造性都归约到 ECDLP。
2. **共识（Consensus）**：SHA256d 工作量证明与哈希承诺（HASH160、SHA-256 脚本哈希、Merkle 树）的抗原像与抗碰撞性。

Shor 算法对第 1 类假设是 **结构性破坏**（指数级到多项式级），Grover 算法对第 2 类假设仅是 **二次加速**。这一不对称性决定了本文的主线：比特币的量子风险集中在 **公钥暴露**，而非挖矿。

为避免把文献数字与仿真数字混淆，全文使用以下三种标签：

| 标签 | 含义 | 可复现性 |
|---|---|---|
| **[Lit]** | 引用自同行评审论文、标准或公开预印本的数字 | 见第 13 节参考文献 |
| **[Calc]** | 本文作者用公式或 Python 精确计算得到的数字（玩具曲线、字节/权重表、泊松模型） | 文中给出公式与参数，可逐项复算 |
| **[Model]** | 本仓库引擎（`qv_ftqc_bitcoin_resource_estimate`、`qshield/bitcoin` 审计器等）在给定参数下的模型输出 | 以 API 实时返回为准，受输入参数影响 |

> [!NOTE]
> [Model] 类数字是参数化工程模型，不是对任何真实量子硬件的预测。[Lit] 类数字之间的假设（物理错误率、码周期、反应时间、魔术态工厂设计）各不相同，不能直接横向比较。

---

## 2. 有限域椭圆曲线与 secp256k1 / Elliptic Curves over $\mathbb{F}_p$ and secp256k1

### 2.1 群律 / Group Law

设素数 $p > 3$，短 Weierstrass 曲线

$$
E(\mathbb{F}_p): \; y^2 \equiv x^3 + a x + b \pmod p, \qquad \Delta = -16(4a^3 + 27b^2) \not\equiv 0 \pmod p .
$$

点集 $E(\mathbb{F}_p) \cup \{\mathcal{O}\}$ 在弦切法下构成有限阿贝尔群，$\mathcal{O}$ 为无穷远点（单位元），$-(x, y) = (x, -y)$。对 $P_1 = (x_1, y_1)$、$P_2 = (x_2, y_2)$：

$$
\lambda =
\begin{cases}
\dfrac{y_2 - y_1}{x_2 - x_1} & P_1 \neq \pm P_2 \\[2mm]
\dfrac{3x_1^2 + a}{2y_1} & P_1 = P_2,\; y_1 \neq 0
\end{cases}
\qquad
x_3 = \lambda^2 - x_1 - x_2, \quad y_3 = \lambda(x_1 - x_3) - y_1 .
$$

若 $x_1 = x_2$ 且 $y_1 + y_2 \equiv 0$，则 $P_1 + P_2 = \mathcal{O}$。标量乘 $kP$ 用 double-and-add 计算，需要 $O(\log k)$ 次群运算。Hasse 定理给出 $\lvert \#E(\mathbb{F}_p) - (p+1) \rvert \le 2\sqrt{p}$。

> [!WARNING]
> 退化参数必须排除。例如 $p = 7$、$b = 7$ 时 $b \equiv 0$，曲线退化为尖点曲线 $y^2 = x^3$（$\Delta \equiv 0$），不构成椭圆曲线，不能作为 "secp256k1 家族" 玩具实例 [Calc]。

### 2.2 secp256k1 参数 / Domain Parameters

secp256k1 由 SEC 2 定义 [Lit: SEC 2 v2]，$a = 0$、$b = 7$，余因子 $h = 1$：

| 参数 | 值 |
|---|---|
| $p$ | $2^{256} - 2^{32} - 977$ = `FFFFFFFF FFFFFFFF FFFFFFFF FFFFFFFF FFFFFFFF FFFFFFFF FFFFFFFE FFFFFC2F` |
| 曲线 | $y^2 = x^3 + 7$ |
| $n$（群阶，素数） | `FFFFFFFF FFFFFFFF FFFFFFFF FFFFFFFE BAAEDCE6 AF48A03B BFD25E8C D0364141` |
| $G_x$ | `79BE667E F9DCBBAC 55A06295 CE870B07 029BFCDB 2DCE28D9 59F2815B 16F81798` |
| $G_y$ | `483ADA77 26A3C465 5DA4FBFC 0E1108A8 FD17B448 A6855419 9C47D08F FB10D4B8` |
| Frobenius 迹 $t = p + 1 - n$ | $432420386565659656852420866390673177327$（129 bit，满足 $\lvert t \rvert \le 2\sqrt{p}$）[Calc] |

本文用 Python 大整数复核了：$p$ 的十六进制展开、$G$ 满足曲线方程、$t$ 的位长 [Calc]。几个对实现与分析都重要的结构性事实：

- $p \equiv 3 \pmod 4$：平方根可用 $\sqrt{u} = u^{(p+1)/4}$ 直接求出，用于压缩公钥（`02`/`03` 前缀）与 BIP-340 x-only 公钥的解压。
- $p \equiv 1 \pmod 3$：存在三次单位根 $\beta$，从而有 GLV 自同态 $\phi(x, y) = (\beta x, y)$。它只能把经典 Pollard rho 加速常数倍，不改变安全级别。
- 经典最佳攻击 Pollard rho 的期望群运算次数约为 $\sqrt{\pi n / 4} \approx 2^{127.8}$ [Calc]，即约 128 bit 经典安全。
- $p$ 是伪梅森素数，模约简只需移位加法。本仓库 QShield 引擎用 4 x 64-bit limb 表示，坐标采用 Jacobian 射影坐标 $(X : Y : Z) \mapsto (X/Z^2, Y/Z^3)$，避免每步求逆。

### 2.3 比特币中的签名 / Signatures in Bitcoin

| 方案 | 标准 | 公钥 | 签名 | 量子安全 |
|---|---|---|---|---|
| ECDSA-secp256k1 | SEC 1、RFC 6979 确定性 nonce、BIP-66 DER、low-S | 33 B 压缩（65 B 非压缩） | DER 约 70-72 B，加 1 B sighash 标志 | 否 |
| Schnorr（BIP-340） | 标签哈希 `BIP0340/aux`、`BIP0340/nonce`、`BIP0340/challenge` | 32 B x-only | 64 B（`SIGHASH_DEFAULT` 时无额外字节） | 否 |

Schnorr 签名 $(R, s)$ 满足 $sG = R + eQ$，其中 $e = H_{\text{tag}}(R_x \Vert Q_x \Vert m) \bmod n$。只要攻击者拿到 $d$，就可以对任意消息签名。因此对于 Shor 攻击，ECDSA 与 Schnorr **同等脆弱**。

---

## 3. Shor 的 ECDLP 算法 / Shor's Algorithm for the ECDLP

### 3.1 问题与量子态 / Problem Statement and State Preparation

给定阶为 $r$ 的生成元 $G$ 和 $Q = dG$，求 $d \in \mathbb{Z}_r$。定义 $f: \mathbb{Z}_r^2 \to \langle G \rangle$，$f(a, b) = aG + bQ = (a + db)G$。$f$ 在格

$$
\Lambda_d = \{(a, b) \in \mathbb{Z}^2 : a + d b \equiv 0 \pmod r\}
$$

的平移下不变，是一个隐藏子群问题（HSP）实例。取两个 $m$ 量子比特控制寄存器，$M = 2^m$，$m \approx \lceil \log_2 r \rceil + \Delta$：

$$
\lvert \psi_0 \rangle = \frac{1}{M} \sum_{a=0}^{M-1} \sum_{b=0}^{M-1} \lvert a \rangle \lvert b \rangle \lvert \mathcal{O} \rangle
\;\xrightarrow{\;U_f\;}\;
\lvert \psi_1 \rangle = \frac{1}{M} \sum_{a,b} \lvert a \rangle \lvert b \rangle \lvert aG + bQ \rangle .
$$

$U_f$ 由受控的点加 $\lvert P \rangle \mapsto \lvert P + 2^i G \rangle$、$\lvert P \rangle \mapsto \lvert P + 2^i Q \rangle$ 组成，其中 $2^i G$、$2^i Q$ 经典预计算。可逆模逆运算是电路中最昂贵的部分（见第 5 节）。

### 3.2 二维逆 QFT 与对偶格 / 2D Inverse QFT and the Dual Lattice

测量（或延迟测量）点寄存器得到 $P_k = kG$，控制寄存器坍缩为陪集

$$
\lvert \psi_k \rangle = \frac{1}{\sqrt{N_k}} \sum_{(a,b) \in S_k} \lvert a, b \rangle,
\qquad S_k = \{(a,b) \in [0, M)^2 : a + db \equiv k \pmod r\} .
$$

施加 $\mathrm{QFT}_M^{\dagger} \otimes \mathrm{QFT}_M^{\dagger}$，令 $\omega = e^{2\pi i / M}$：

$$
A_k(j_1, j_2) = \frac{1}{M\sqrt{N_k}} \sum_{(a,b) \in S_k} \omega^{-(a j_1 + b j_2)} .
$$

**精确情形 $r \mid M$。** 此时 $S_k$ 是 $\mathbb{Z}_M^2$ 中子群 $H = \Lambda_d / M\mathbb{Z}^2$ 的陪集，$\lvert H \rvert = M^2 / r$。子群陪集指示函数的傅里叶变换支撑在零化子 $H^{\perp}$ 上，陪集偏移只贡献一个全局相位。$H$ 由 $(r, 0)$ 与 $(-d, 1)$ 生成，所以

$$
(j_1, j_2) \in H^{\perp}
\iff
\begin{cases}
r j_1 \equiv 0 \pmod M \\
-d j_1 + j_2 \equiv 0 \pmod M
\end{cases}
\iff
(j_1, j_2) = \frac{M}{r}(k_1, k_2), \quad k_2 \equiv d\,k_1 \pmod r .
$$

$\lvert H^{\perp} \rvert = M^2 / \lvert H \rvert = r$，每个峰的概率恰为 $1/r$，且与测得的 $k$ 无关。于是得到 **脊线方程（ridge equation）**：

$$
\boxed{\,k_2 - d\,k_1 \equiv 0 \pmod r \quad\Longrightarrow\quad d \equiv k_2\,k_1^{-1} \pmod r \quad (\gcd(k_1, r) = 1)\,}
$$

脊线的符号与哪个寄存器作分子取决于约定。下表由同样的零化子推导得出，[Calc] 已用精确态矢量仿真逐一验证：

| 点寄存器内容 | 陪集约束 | 脊线 | 解出 $d$ |
|---|---|---|---|
| $aG + bQ$ | $a + db \equiv k$ | $k_2 \equiv d k_1$ | $d = k_2 k_1^{-1}$ |
| $aG - bQ$ | $a - db \equiv k$ | $k_2 + d k_1 \equiv 0$ | $d = -k_2 k_1^{-1}$ |
| $aQ - bG$ | $da - b \equiv k$ | $k_1 + d k_2 \equiv 0$ | $d = -k_1 k_2^{-1}$ |

常见写法 "$j_1 + d j_2 \equiv 0$" 对应第三行的约定。无论采用哪种约定，最后都要做 **确定性校验** $\hat{d}\,G \stackrel{?}{=} Q$（一次经典标量乘），所以约定错误不会产生错误的输出，只会降低成功率。

**一般情形 $r \nmid M$（secp256k1 及玩具曲线都属于此类）。** 把 $a = k - db + rt$ 代入，对 $t$ 求和得到 Fejér 型核

$$
F_L(\delta) = \left\lvert \frac{1}{L}\sum_{t=0}^{L-1} e^{2\pi i t \delta} \right\rvert^2 = \frac{\sin^2(\pi L \delta)}{L^2 \sin^2(\pi \delta)}, \qquad L \approx M / r ,
$$

概率质量集中在 $\left(\tfrac{M k_1}{r}, \tfrac{M (d k_1 \bmod r)}{r}\right)$ 附近的整数格点上，宽度约为 1。经典后处理采用最近整数舍入：

$$
\hat{k}_i = \left\lfloor \frac{r\, j_i}{M} \right\rceil \bmod r, \qquad \hat{d} = \hat{k}_2\, \hat{k}_1^{-1} \bmod r .
$$

成功概率分析：

- 一维 Shor 标准界：最近格点捕获主峰的概率 $\ge 4/\pi^2 \approx 0.405$。把两个坐标近似当作独立，单次采样成功率的启发式下界约为 $(4/\pi^2)^2 \cdot \varphi(r)/r \approx 0.164\,\varphi(r)/r$。
- 渐近上界为 $\varphi(r)/r$，即 $k_1$ 可逆的比例。$\gcd(k_1, r) = g > 1$ 的样本仍携带 $d \bmod (r/g)$ 的信息，可以用中国剩余定理与其他样本合并。
- 对于 secp256k1，$r = n$ 是素数，$\varphi(n)/n = 1 - 1/n \approx 1$。再搜索 $\hat{k}_i \pm 1$ 等邻域候选并逐一校验 $\hat{d}G = Q$，单次运行成功率可以接近 1 [Lit: Proos-Zalka 2003; Ekerå 2021]。
- 增加精度位 $\Delta = m - \lceil\log_2 r\rceil$ 可以压窄 Fejér 核，第 4.3 节给出数值验证。

### 3.3 半经典 QFT 与量子比特复用 / Semiclassical QFT

两个 $m$ 比特寄存器只出现在 "受控点加 + 逆 QFT + 测量" 的结构中，因此可以用 Griffiths-Niu 半经典 QFT，把 $2m$ 个控制比特压缩为 **1 个循环复用的控制比特**：每一步测量后，用经典比特控制下一步的单比特相位旋转 [Lit: Griffiths-Niu 1996]。Roetteler 等人的 $9n + 2\lceil \log_2 n \rceil + 10$ 逻辑比特计数就是在这种框架下得到的，代价是 $2n$ 次顺序执行的受控点加。

```mermaid
flowchart LR
    A["Prepare H on 2m control qubits"] --> B["Controlled point additions: (a, b) to aG + bQ"]
    B --> C["Measure point register (optional, deferred)"]
    C --> D["2D inverse QFT on a and b registers"]
    D --> E["Sample (j1, j2)"]
    E --> F["Round k_i = round(r * j_i / 2^m) mod r"]
    F --> G{"gcd(k1, r) = 1 ?"}
    G -- "yes" --> H["d = k2 * k1^-1 mod r"]
    G -- "no" --> I["Partial info: d mod r/g, combine via CRT"]
    H --> J{"Verify d*G == Q"}
    I --> E
    J -- "pass" --> K["Recovered private key (toy curve only)"]
    J -- "fail" --> L["Try neighbor candidates or resample"]
    L --> E
```

---

## 4. 玩具实例：$y^2 = x^3 + 7 \bmod 11$ / Worked Toy Example

本节全部数字由本文作者用 Python 精确枚举与精确态矢量计算得到 [Calc]，参数与 `POST /api/v1/cryptanalysis/ecdlp-shor` 的默认请求 `{p: 11, a: 0, b: 7, gx: 7, gy: 8, secret_d: 5, register_bits: 4}` 一致。

### 4.1 曲线与群阶 / Curve and Group Order

$E: y^2 = x^3 + 7$ over $\mathbb{F}_{11}$ 共 11 个仿射点，加上 $\mathcal{O}$，**群阶为 12**：

$$
E(\mathbb{F}_{11}) = \{\mathcal{O}, (2,2), (2,9), (3,1), (3,10), (4,4), (4,7), (5,0), (6,5), (6,6), (7,3), (7,8)\} .
$$

各点的阶：

| 阶 | 点 |
|---|---|
| 1 | $\mathcal{O}$ |
| 2 | $(5,0)$ |
| 3 | $(3,1)$, $(3,10)$ |
| 4 | $(2,2)$, $(2,9)$ |
| 6 | $(6,5)$, $(6,6)$ |
| 12 | $(4,4)$, $(4,7)$, $(7,3)$, $(7,8)$ |

群为循环群 $\mathbb{Z}_{12}$，取 $G = (7, 8)$，$r = 12$。倍点表：

| $k$ | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| $kG$ | (7,8) | (6,6) | (2,2) | (3,10) | **(4,7)** | (5,0) | (4,4) | (3,1) | (2,9) | (6,5) | (7,3) | $\mathcal{O}$ |

手算 $2G$ 作为核对：$\lambda = \dfrac{3 \cdot 7^2}{2 \cdot 8} = \dfrac{147}{16} \equiv \dfrac{4}{5} \equiv 4 \cdot 9 \equiv 3 \pmod{11}$，$x_3 = 9 - 14 \equiv 6$，$y_3 = 3(7 - 6) - 8 \equiv 6$，得 $2G = (6, 6)$，与表一致。秘密 $d = 5$，公钥 $Q = 5G = (4, 7)$。

### 4.2 量子线路规模 / Circuit Size

$m = 4$，$M = 16$，控制寄存器共 $2m = 8$ 个量子比特。点寄存器若用群元素索引编码，需要 $\lceil \log_2 12 \rceil = 4$ 个比特，此时总计 12 个量子比特，Hilbert 维数 $2^{12} = 4096$。引擎实际使用的编码以响应字段 `quantum_circuit.total_qubits` / `hilbert_dim` 为准 [Model]。

### 4.3 干涉峰与恢复 / Interference Peaks and Recovery

无噪声精确仿真（$\mathrm{QFT}^\dagger$ 约定，$m = 4$）给出的最高峰 [Calc]：

| $(j_1, j_2)$ | $P(j_1, j_2)$ | $(\hat{k}_1, \hat{k}_2)$ | 推断 |
|---|---|---|---|
| (0,0), (4,4), (8,8), (12,12) | 各 0.0834 | (0,0), (3,3), (6,6), (9,9) | $k_1$ 不可逆；(4,4) 给出 $3 \equiv 3d \pmod{12} \Rightarrow d \equiv 1 \pmod 4$ |
| (7,1) | 0.0391 | (5,1) | $d = 1 \cdot 5^{-1} = 5$，校验 $5G = (4,7) = Q$ 通过 |
| (1,7) | 0.0391 | (1,5) | $d = 5 \cdot 1^{-1} = 5$，通过 |
| (9,15) | 0.0391 | (7,11) | $d = 11 \cdot 7^{-1} = 11 \cdot 7 = 77 \equiv 5$，通过 |
| (15,9) | 0.0391 | (11,7) | $d = 7 \cdot 11^{-1} = 7 \cdot 11 = 77 \equiv 5$，通过 |
| (5,11), (11,5), (3,13), (13,3) | 各 0.0391 | (4,8), (8,4), (2,10), (10,2) | $k_1$ 不可逆，只给出部分信息 |

单次采样成功率与精度位的关系 [Calc]：

| 曲线 | $r$ | $\varphi(r)/r$ 上界 | $m=3$ | $m=4$ | $m=5$ | $m=6$ |
|---|---|---|---|---|---|---|
| $y^2=x^3+7 \bmod 11$，$G=(7,8)$，$d=5$ | 12 | 0.333 | 0.000 | 0.157 | 0.244 | 0.294 |
| $y^2=x^3+7 \bmod 13$，$G=(7,5)$，$d=3$ | 7（素数） | 0.857 | 0.536 | 0.679 | 0.766 | 0.815 |

表中为直接舍入的成功率。若允许 $\lfloor\cdot\rfloor / \lceil\cdot\rceil$ 邻域候选并逐一校验，$r=12$、$m=4$ 时升至 0.246，$r=7$、$m=4$ 时升至 0.784。

$p = 13$ 的曲线有 7 个点（素数阶，与 secp256k1 一样余因子为 1）：$G = (7,5)$，$2G = (8,5)$，$3G = (11,8)$，$4G = (11,5)$，$5G = (8,8)$，$6G = (7,8)$，$7G = \mathcal{O}$。从这组数据可以读出两条规律：

1. 群阶 $r$ 为素数时，几乎所有峰都可用，这正是 secp256k1（$h = 1$，$n$ 为素数）的情形。
2. 单次成功率随精度位 $\Delta$ 单调上升，并趋近上界 $\varphi(r)/r$。

> [!TIP]
> 在 Studio 中把 `noise_prob` 从 0 调到 0.05-0.2，可以观察脊线峰被去极化噪声抹平、`success_probability` 下降的过程。这直观说明了容错纠错（第 5 节）是 Shor 攻击的必要前提。

---

## 5. 逻辑与物理资源估计 / Logical and Physical Resource Estimates

### 5.1 逻辑层 / Logical Level

| 来源 | 目标 | 逻辑量子比特 | 非 Clifford 成本 | 备注 |
|---|---|---|---|---|
| Proos-Zalka 2003 [Lit] | $n$ bit ECDLP | 约 $6n$ | $O(n^3)$ 门 | 最早的显式 ECDLP 线路分析 |
| Roetteler-Naehrig-Svore-Lauter 2017 [Lit] | P-256 等 NIST 素域曲线 | $9n + 2\lceil\log_2 n\rceil + 10$；$n = 256$ 时为 **2330** | Toffoli 约 $1.26 \times 10^{11}$（表值）；上界公式 $448 n^3 \log_2 n + 4090 n^3 \approx 1.29 \times 10^{11}$ | 二进制 GCD 可逆模逆，半经典 QFT |
| Häner-Jaques-Naehrig-Roetteler-Soeken 2020 [Lit] | 同上 | 给出若干 Pareto 折中点 | 相对 2017 年显著降低 T 数与 T 深度 | 窗口化标量乘，改进的模逆与模乘 |
| Litinski 2023 [Lit] | 256 bit 曲线私钥 | 见原文 | 每个密钥约 **5000 万 Toffoli** | 面向 active-volume 架构的极致优化 |
| Gidney-Ekerå 2021 [Lit] | RSA-2048 | $3n + 0.002\,n \lg n \approx 6200$ | $0.3n^3 + 0.0005\,n^3 \lg n \approx 2.7 \times 10^9$ Toffoli | 2000 万噪声比特、8 小时 |
| Gidney 2025 [Lit] | RSA-2048 | 约 1400 量级 | 数十亿 Toffoli 量级 | **少于 100 万噪声比特、少于一周** |

> [!IMPORTANT]
> secp256k1 与 P-256 都是 256 bit 素域短 Weierstrass 曲线，Roetteler/Häner/Litinski 的逻辑估计可以直接迁移到 secp256k1（$a = 0$ 还能略微简化倍点公式）。256 bit ECDLP 所需的逻辑资源 **明显少于** RSA-2048 因式分解，因此比特币签名在 Shor 面前比 RSA-2048 更早暴露。

### 5.2 物理层：纠错码模型 / Physical Level and QEC Model

表面码的标准经验模型 [Lit: Fowler et al. 2012]：

$$
p_L(d) \approx A \left(\frac{p}{p_{\text{th}}}\right)^{\lfloor (d+1)/2 \rfloor}, \qquad A \approx 0.1,\; p_{\text{th}} \approx 10^{-2}, \qquad N_{\text{phys}} \approx 2 d^2 \cdot Q_L \;(\text{不含工厂与路由}) .
$$

码距 $d$ 的选择要求总失败概率 $Q_L \cdot N_{\text{steps}} \cdot p_L(d) \le \varepsilon$。在顺序 Toffoli 模型中，每个 Toffoli 消耗约 $d$ 个码周期，同时运行时间受经典解码 **反应时间** $t_{\text{react}}$ 约束：

$$
T_{\text{run}} \gtrsim N_{\text{Tof}} \cdot \max(d \cdot t_{\text{cycle}},\; t_{\text{react}}) .
$$

下面用上述公式做 **一阶粗估** [Calc]：$Q_L = 2330$，$\varepsilon = 0.05$，$t_{\text{cycle}} = 1\,\mu s$，忽略魔术态工厂与并行化。它只用于说明量级，不是文献数字：

| 假设 Toffoli 数 | $p$ | 码距 $d$ | 数据比特 $2d^2 Q_L$ | 顺序运行时间 |
|---|---|---|---|---|
| $1.26 \times 10^{11}$（Roetteler 2017） | $10^{-3}$ | 29 | 约 $3.9 \times 10^6$ | 约 $3.7 \times 10^6$ s（约 42 天） |
| $1.26 \times 10^{11}$ | $5 \times 10^{-4}$ | 23 | 约 $2.5 \times 10^6$ | 约 $2.9 \times 10^6$ s（约 34 天） |
| $5 \times 10^{7}$（Litinski 2023） | $10^{-3}$ | 23 | 约 $2.5 \times 10^6$ | 约 1150 s（反应时间 10 µs 时下限 500 s） |
| $5 \times 10^{7}$ | $5 \times 10^{-4}$ | 17 | 约 $1.3 \times 10^6$ | 约 850 s |

这张表说明两件事：（1）算法层面的 Toffoli 优化（从 $10^{11}$ 降到 $5 \times 10^7$）对运行时间的影响远大于硬件错误率的小幅改善；（2）进入 "10 分钟级" 需要极低的 Toffoli 数、足够的并行魔术态工厂和亚 10 µs 的解码反应时间同时满足。

### 5.3 比特币专项文献估计 / Bitcoin-Specific Literature Estimates

| 来源 | 假设 | 结论 |
|---|---|---|
| Webber-Elfving-Weidt-Hensinger, *AVS Quantum Science* 2022 [Lit] | 表面码，码周期 1 µs，反应时间 10 µs，物理门错误率 $10^{-3}$ | 1 天内破解一把 256 bit 比特币密钥约需 **1300 万** 物理比特；1 小时内约需 **3.17 亿**；10 分钟级约需 19 亿量级 |
| Aggarwal et al., *Ledger* 2018 [Lit] | 对比 ASIC 算力与量子 Grover 挖矿 | 量子挖矿在可预见时期内难以超过 ASIC；签名层的 Shor 威胁更早到来 |
| Gouzien et al., *PRL* 2023 [Lit] | 重复码 cat qubit 架构 | 256 bit ECDLP 约 9 小时、约 12.6 万个 cat qubit |
| Bravyi et al., *Nature* 2024 [Lit] | IBM gross 码 $[[144, 12, 12]]$ | 144 个数据比特 + 144 个校验比特 = 288 个物理比特编码 12 个逻辑比特；在 $p = 10^{-3}$ 下保存约百万个综合征周期，同等保护的表面码约需近 3000 个物理比特，约 10 倍节省 |

### 5.4 本仓库的 FTQC 模型 / This Repository's FTQC Model [Model]

`qv_ftqc_bitcoin_resource_estimate`（API：`POST /api/v1/cryptanalysis/ftqc-bitcoin-resources`）把上述公式参数化，对 4 种架构给出 `code_distance_d`、`physical_qubits`、`break_time_sec`，并与比特币的两个时间窗比较：

| 架构 ID | 名称 | 建模要点 |
|---|---|---|
| `surface_2d` | 2D 旋转表面码 | $2d^2$ 比特/逻辑比特，晶格手术，独立魔术态工厂 |
| `xzzx_biased` | XZZX 偏置噪声表面码 | 在 Z 偏置噪声下有效阈值提高、码距降低 [Lit: Bonilla Ataides et al. 2021] |
| `litinski_active_volume` | Active-volume 架构 | 成本按 "活跃体积" 计，空闲比特几乎不计费 [Lit: Litinski-Nickerson 2022] |
| `ibm_gross_qldpc` | IBM gross qLDPC | 内存开销约为表面码的 1/10，逻辑运算需要额外的辅助模块 |

输出中的 `breaks_static_p2pk_p2tr`、`breaks_mempool_600s`、`breaks_congestion_3600s` 分别对应第 6 节的静态暴露、600 s 平均出块窗口和 3600 s 拥堵窗口。`timeline_curve` 给出物理错误率从 $10^{-2}$ 降到 $10^{-4}$ 时所需比特数与破解时间的变化曲线。所有输出均为 [Model]，具体数值随 `physical_error_rate`、`cycle_time_ns`、`target_logical_failure` 变化，以接口实时返回为准，基准见 [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md)。

---

## 6. 比特币量子暴露分层 / Bitcoin Quantum Exposure Tiers

关键区分在于 **公钥何时上链**。哈希锁定的输出（P2PKH、P2WPKH、P2SH、P2WSH）在首次花费之前只暴露 $\mathrm{HASH160}(Q)$ 或 $\mathrm{SHA256}(\text{script})$，Shor 无从下手；P2PK 与 P2TR 则在输出中直接写入公钥。

| 层级 | 脚本类型 | 公钥何时暴露 | 静态攻击（at rest） | 传输中攻击（in transit） | 风险 |
|---|---|---|---|---|---|
| T0 | P2PK（`<pubkey> OP_CHECKSIG`） | 创建输出时即上链 | 是：CRQC 可离线、无时限地求解 | 是 | 严重 |
| T0 | P2TR（Taproot，`OP_1 <32B x-only Q>`） | 输出键 $Q$ 直接上链 | 是：key-path 花费只需输出私钥 | 是 | 严重 |
| T1 | 重用地址（P2PKH/P2WPKH 已花费过） | 首次花费的 scriptSig/witness 中 | 是：同一地址的剩余 UTXO 全部暴露 | 是 | 高 |
| T2 | 未重用 P2PKH/P2WPKH/P2SH/P2WSH | 仅在花费交易广播时 | 否：Grover 求 HASH160 原像仍需约 $2^{80}$ 次迭代 | 是：内存池窗口内可被抢跑（第 7 节） | 中 |
| T3 | P2QRH 混合（BIP-360 草案） | 广播时暴露，但 PQC 签名无法被 Shor 伪造 | 否 | 否（在 PQC 方案安全的前提下） | 低 |

存量估计（均为第三方 **估算**，口径不一，仅作量级参考）：

- 早期 P2PK 输出（含普遍归于中本聪的挖矿奖励）约 **170 万 BTC 量级** [Lit: 公开链上分析估算]。
- 若把 P2PK、重用地址与 Taproot 合计，各类估算约 **400-700 万 BTC**。Deloitte 的分析给出约 400 万 BTC（约占当时流通量 25%）[Lit: Deloitte]。

> [!WARNING]
> Taproot 的隐私与效率优势（单键 key-path 花费）恰好让它在量子模型下回到 "P2PK 式" 的静态暴露。即使只打算用 script-path，只要 key-path 没有被禁用，掌握输出私钥的人就能直接花费。这是 BIP-360 一类提案引入新输出类型的主要动机。

---

## 7. 内存池抢跑模型 / Mempool Front-Running Race Model

### 7.1 泊松出块 / Poisson Block Arrivals

比特币出块近似为速率 $\lambda = 1/600\ \text{s}^{-1}$ 的泊松过程，出块间隔服从指数分布。在 $t$ 秒内至少出一个块的概率为

$$
P_{\text{block}}(t) = 1 - e^{-t/600} .
$$

攻击场景：受害者在 $t = 0$ 广播花费 T2 类输出的交易，公钥 $Q$ 随之暴露。攻击者用时 $T_{\text{Shor}}$ 求出 $d$，再以更高手续费广播冲突交易（Bitcoin Core 28.0 起默认启用 full-RBF）。若受害交易需要 1 个块确认，攻击成功要求在 $T_{\text{Shor}}$ 之前没有出块：

$$
P_{\text{snipe}}(T) = q \cdot e^{-T/600}, \qquad q \approx 1 \;(\text{替换交易成功传播并被矿工优先打包的概率}) .
$$

拥堵时受害交易平均要等 $k$ 个块才被打包，用 Erlang 尾概率建模：

$$
P_{\text{snipe}}^{(k)}(T) = q \sum_{i=0}^{k-1} e^{-\lambda T} \frac{(\lambda T)^i}{i!} .
$$

### 7.2 数值 / Numerical Values [Calc]

| $T_{\text{Shor}}$ | 60 s | 120 s | 300 s | 420 s | 600 s | 1200 s | 1800 s | 3600 s |
|---|---|---|---|---|---|---|---|---|
| 正常（$k=1$） | 0.905 | 0.819 | 0.607 | **0.497** | 0.368 | 0.135 | 0.050 | 0.0025 |
| 拥堵（$k=3$） | 1.000 | 0.999 | 0.986 | 0.966 | 0.920 | 0.677 | 0.423 | 0.062 |

由 $e^{-T/600} = 1/2$ 解出临界时间 $T_{1/2} = 600 \ln 2 \approx 416$ s：**一台 7 分钟内完成 Shor 的 CRQC，能以约一半概率抢走任意一笔 T2 花费**。这也是 `POST /api/v1/bitcoin/audit-utxos` 默认 `qpu_shor_time_sec = 420` 的依据，此时正常拥堵下 $P \approx 0.497$。`mempool_congestion_multiplier` 用来放大等待时间，响应中的 `mempool_race_curve` 是上式在不同 $T$ 下的采样 [Model]。

对持仓组合，期望损失为

$$
\mathbb{E}[\text{Loss}] = \sum_{u \in \text{UTXO}} v_u \cdot \Big( \mathbb{1}[\text{tier}(u) \in \{T0, T1\}] \cdot \pi_{\text{static}} + \mathbb{1}[\text{tier}(u) = T2] \cdot P_{\text{snipe}}(T) \Big),
$$

其中 $\pi_{\text{static}}$ 为 CRQC 存在条件下静态暴露资金被攻击的概率。`summary.portfolio_risk_score` 是该式的归一化形式。

---

## 8. Grover 与 SHA256d PoW / HASH160 / Grover vs. SHA256d PoW and HASH160

### 8.1 Grover 迭代 / Grover Iteration

在 $N = 2^n$ 个候选中有 $M$ 个解，记 $\theta = \arcsin\sqrt{M/N}$。经过 $k$ 次 $G = (2\lvert s\rangle\langle s\rvert - I)\,O_f$ 迭代后：

$$
P(k) = \sin^2\big((2k+1)\theta\big), \qquad k^{*} = \left\lfloor \frac{\pi}{4\theta} \right\rfloor \approx \frac{\pi}{4}\sqrt{\frac{N}{M}} .
$$

Grover 在查询复杂度意义下是最优的 [Lit: Bennett-Bernstein-Brassard-Vazirani 1997; Zalka 1999]。$M$ 未知时可用 BBHT 指数搜索 [Lit: Boyer et al. 1998]。

**玩具实例** [Calc]，对应 `POST /api/v1/cryptanalysis/grover-pow` 默认参数 $n = 12$、`difficulty_zero_bits = 8`：若微哈希在 12 bit 上是双射，则满足 "前导 8 个零" 的摘要恰有 $M = 2^{4} = 16$ 个，$N/M = 256$，$\theta = \arcsin(1/16) \approx 0.06254$，$k^{*} = 12$。

| 指标 | 值 |
|---|---|
| 量子：$P(12) = \sin^2(25\theta)$ | 约 0.99995 |
| 经典：12 次随机查询累计成功率 $1 - (255/256)^{12}$ | 约 0.0459 |
| 过冲：$P(25) = \sin^2(51\theta)$ | 约 0.0023（越过最优点后概率回落，振荡周期约 25 次迭代） |

### 8.2 为什么 PoW 不是主要威胁 / Why PoW Is Not the Main Threat

1. **只有二次加速，且并行效率差。** 用 $S$ 台机器并行时，单机迭代数为 $\frac{\pi}{4}\sqrt{N/(SM)}$，总工作量为 $\sqrt{S}\cdot\sqrt{N/M}$。$S$ 倍硬件只换来 $\sqrt{S}$ 倍加速，而经典挖矿是线性扩展的。
2. **时间窗约束。** 2025 年比特币难度约为 $10^{14}$ 量级，每块期望哈希数 $D \cdot 2^{32} \approx 4 \times 10^{23} \approx 2^{78}$。单台 Grover 矿机在 600 s 内需要约 $\frac{\pi}{4}\sqrt{2^{78}} \approx 4 \times 10^{11}$ 次 **顺序** 迭代，即约 $10^9$ 次/秒。每次迭代包含两次可逆 SHA-256 压缩，其逻辑深度为数千层，再乘以码距与微秒级码周期，所需逻辑时钟比现实高出许多个数量级 [Lit: Aggarwal et al. 2018 的数量级论证]。全网经典算力约 $10^{21}$ H/s 量级，且仍在增长。
3. **难度调整自愈。** 即使出现量子矿工，它也只相当于新增算力，难度调整会吸收它。它带来的是算力集中风险，而不是密码学破解。

### 8.3 HASH160 原像 / HASH160 Preimage

对未暴露公钥的 P2PKH/P2WPKH，攻击者需要找到私钥 $k$ 使 $\mathrm{HASH160}(kG) = h$。注意，只找到任意哈希原像是不够的，因为没有对应私钥仍然无法签名。Grover 搜索空间为 $2^{160}$ 量级，需要约 $2^{80}$ 次迭代，每次迭代包含一次可逆标量乘、一次 SHA-256 和一次 RIPEMD-160，成本远高于 "等公钥暴露后跑 Shor"。256 bit 哈希（P2WSH、P2TR 脚本树）的 Grover 安全约为 $2^{128}$。

量子碰撞算法（BHT）理论上是 $O(2^{160/3}) \approx 2^{53}$ 次查询，但需要大规模 QRAM，现实意义有限。P2SH 多签的 80 bit 经典碰撞问题早已是推荐 P2WSH 的原因之一。

| 目标 | 经典安全 | 量子安全 | 主要量子算法 | 比特币中的作用 |
|---|---|---|---|---|
| secp256k1 ECDLP | 约 128 bit | **多项式时间（被攻破）** | Shor | 所有签名授权 |
| SHA256d PoW | 难度相关 | 二次加速 | Grover | 共识出块 |
| HASH160 原像 | 160 bit | 约 80 bit | Grover | P2PKH/P2WPKH 公钥哈希 |
| SHA-256 原像 | 256 bit | 约 128 bit | Grover | P2WSH、Merkle、承诺 |
| ML-DSA-65 | NIST Level 3 | NIST Level 3 | 无已知有效攻击 | P2QRH 后量子签名 |
| SLH-DSA-SHAKE-128s | NIST Level 1 | NIST Level 1 | 仅依赖哈希安全 | P2QRH 保守备选 |

---

## 9. 后量子比特币迁移 / Post-Quantum Bitcoin Migration

### 9.1 BIP-360 与 P2QRH / BIP-360 and Pay-to-Quantum-Resistant-Hash

BIP-360 草案提出新的 SegWit 输出类型 P2QRH（Pay to Quantum Resistant Hash）。核心思想是：输出只承诺公钥（或公钥集合）的哈希，花费时在 witness 中揭示公钥与签名，并支持后量子签名方案。草案文本经过多轮修订，命名与细节可能变化，以 BIPs 仓库的最新版本为准 [Lit: BIP-360 draft]。本仓库实现的是一种 **混合（hybrid）** 构造：

$$
\text{commit} = \mathrm{SHA3\text{-}256}\big(\texttt{tag} \,\Vert\, Q_{\text{x-only}} \,\Vert\, pk_{\text{PQC}} \,\Vert\, \text{alg\_id}\big),
\qquad
\text{valid} \iff \mathrm{Schnorr.Vf}(Q, \sigma_c, m) \wedge \mathrm{PQC.Vf}(pk_{\text{PQC}}, \sigma_q, m) \wedge \text{commit matches},
$$

其中 $m$ 是 32 字节 SHA256d sighash。设计理由如下：

- **AND 组合**：只要 Schnorr 与 PQC 中有一个安全，伪造就不可行。这对冲了格密码新型密码分析的风险，也对冲了 CRQC 出现的风险。
- **SHA3-256 锚定**：与 SHA-2 系列结构独立（海绵结构），避免单一哈希族失效导致承诺被伪造。
- **篡改检测**：QShield 的 `POST /api/v1/bitcoin/hybrid-migrate` 支持 `tamper_mode ∈ {classical_sig, pqc_sig, sighash}`。任意 1 bit 翻转都会使对应验证失败，并返回 HTTP 200、`overall_verified: false`、`tamper_intercepted: true` 和 `error_code` [Model]。

```mermaid
flowchart TD
    U["Legacy UTXO: P2PK / P2TR / reused P2PKH"] --> A["Audit: classify exposure tier T0-T3"]
    A --> B{"Public key already exposed?"}
    B -- "yes (T0/T1)" --> C["Priority 1: migrate before CRQC"]
    B -- "no (T2)" --> D["Priority 2: migrate, avoid address reuse"]
    C --> E["Build sighash = SHA256d(tx)"]
    D --> E
    E --> F["Sign BIP-340 Schnorr (secp256k1)"]
    E --> G["Sign ML-DSA-65 / ML-DSA-44 / SLH-DSA-128s"]
    F --> H["SHA3-256 commitment over both public keys"]
    G --> H
    H --> I["Hybrid P2QRH witness"]
    I --> J{"Both signatures valid AND commitment matches?"}
    J -- "yes" --> K["Funds in quantum-resistant vault"]
    J -- "no" --> L["Reject: tamper intercepted"]
```

### 9.2 签名与公钥尺寸 / Signature and Key Sizes [Lit: FIPS 204, FIPS 205, BIP-340]

| 方案 | 安全级别 | 公钥 (B) | 签名 (B) | 公钥+签名 (B) | 相对 Schnorr |
|---|---|---|---|---|---|
| ECDSA-secp256k1 | 经典 128 bit / 量子 0 | 33 | 约 71-72（DER + sighash） | 约 105 | 1.1x |
| Schnorr BIP-340 | 经典 128 bit / 量子 0 | 32 | 64 | 96 | 1.0x |
| ML-DSA-44 | NIST Level 2 | 1312 | 2420 | 3732 | 38.9x |
| ML-DSA-65 | NIST Level 3 | 1952 | 3309 | 5261 | 54.8x |
| ML-DSA-87 | NIST Level 5 | 2592 | 4627 | 7219 | 75.2x |
| SLH-DSA-SHAKE-128s | NIST Level 1 | 32 | 7856 | 7888 | 82.2x |
| SLH-DSA-SHAKE-128f | NIST Level 1 | 32 | 17088 | 17120 | 178.3x |

### 9.3 SegWit 权重与吞吐 / SegWit Weight, vbytes and Block Throughput [Calc]

BIP-141 定义：

$$
\text{weight} = 4 \times \text{non-witness bytes} + \text{witness bytes}, \qquad
\text{vbytes} = \left\lceil \frac{\text{weight}}{4} \right\rceil, \qquad
\text{tx/block} = \left\lfloor \frac{4\,000\,000}{\text{weight}} \right\rfloor .
$$

witness 字节相当于享受 4 倍折扣，这对体积庞大的 PQC 签名至关重要。

**交易模型**：1 输入 2 输出；两个输出均为 34 字节 witness program（P2TR/P2QRH 风格，每个输出 $8 + 1 + 34 = 43$ B）。非 witness 部分为 $4\,(\text{version}) + 1 + (36 + 1 + 4) + 1 + 86 + 4\,(\text{locktime}) = 137$ B，即 548 WU；SegWit marker+flag 计 2 WU。witness 每个元素带 CompactSize 长度前缀：长度小于 253 时为 1 B，否则为 3 B。混合 P2QRH witness 包含 Schnorr 签名、32 B x-only 公钥、PQC 公钥和 PQC 签名。忽略区块头（320 WU）与 coinbase。

| 输入类型 | witness 计算 (B) | witness (WU) | 总权重 (WU) | vbytes | 10 sat/vB 手续费 (sat) | tx / 4 MWU 区块 | 约 TPS (/600 s) | 相对 P2TR |
|---|---|---|---|---|---|---|---|---|
| P2PKH（legacy，无 witness） | scriptSig $1+72+1+33 = 107$ | 0 | 976 | 244 | 2440 | 4098 | 6.8 | 1.58x |
| P2WPKH（ECDSA） | $1 + (1+72) + (1+33)$ | 108 | 658 | 165 | 1650 | 6079 | 10.1 | 1.07x |
| P2TR key-path（Schnorr） | $1 + (1+64)$ | 66 | 616 | 154 | 1540 | 6493 | 10.8 | 1.00x |
| P2QRH Schnorr + ML-DSA-44 | $1 + 65 + 33 + (3+1312) + (3+2420)$ | 3837 | 4387 | 1097 | 10970 | 911 | 1.52 | 7.12x |
| P2QRH Schnorr + ML-DSA-65 | $1 + 65 + 33 + (3+1952) + (3+3309)$ | 5366 | 5916 | 1479 | 14790 | 676 | 1.13 | 9.60x |
| P2QRH Schnorr + SLH-DSA-128s | $1 + 65 + 33 + (1+32) + (3+7856)$ | 7991 | 8541 | 2136 | 21360 | 468 | 0.78 | 13.87x |
| P2QRH 仅 ML-DSA-44 | $1 + (3+1312) + (3+2420)$ | 3739 | 4289 | 1073 | 10730 | 932 | 1.55 | 6.96x |
| P2QRH 仅 SLH-DSA-128s | $1 + (1+32) + (3+7856)$ | 7893 | 8443 | 2111 | 21110 | 473 | 0.79 | 13.71x |

若 witness 不享受折扣（全部按 4 WU/B 计），Schnorr + ML-DSA-65 交易为 $5505 \times 4 = 22020$ WU，每块仅 181 笔，比有折扣时少 73%。由此可得几个工程结论：

1. 迁移到 ML-DSA-65 混合签名后，单笔交易权重约为 Taproot 的 9.6 倍，链上吞吐降到约 1/10。手续费按 vbytes 计价，同等费率下手续费约为原来的 9.6 倍。
2. 混合方案中经典部分只多 98 B witness（ML-DSA-44 混合 3837 WU 对比纯 ML-DSA-44 3739 WU），**混合的代价几乎可以忽略**，主要成本来自 PQC 本身。
3. SLH-DSA-128s 的公钥只有 32 B，但签名长达 7856 B，适合作为 "冷钱包 / 长期保险库" 的保守选择（仅依赖哈希假设）；ML-DSA-44/65 适合日常花费。
4. 若要恢复吞吐，可能的方向包括：为 PQC witness 设置更高折扣（需软分叉）、签名聚合、交易外 PQC 证明（STARK 压缩签名），或者只在 CRQC 临近时才强制启用 PQC 分支。

`GET /api/v1/bitcoin/status` 中的 `scheme_comparison[]` 与 `POST /api/v1/bitcoin/hybrid-migrate` 中的 `weight_metrics{legacy_vbytes, hybrid_witness_wu, hybrid_vbytes, fee_sats_at_10_sat_vb}` 是同一组公式的实现 [Model]。不同交易模型（输入/输出数量、脚本形态）会使具体数字与上表略有出入。

### 9.4 Commit-Reveal 与保险库 / Commit-Reveal Schemes and Vaults

对于 **已暴露公钥** 的资金，即使在 CRQC 出现之后，也可以用 commit-reveal 协议抵御抢跑 [Lit: Stewart et al. 2018]：

1. **Commit**：先上链一个承诺 $c = H(\text{tx}_{\text{spend}} \Vert \text{nonce})$（例如通过 OP_RETURN 或 PQC 签名的承诺交易），其中不暴露任何新信息。
2. **Delay**：等待 $\Delta$ 个块（远大于重组深度）。
3. **Reveal**：广播真正的花费交易。共识规则只接受承诺时间最早且与承诺匹配的花费。

攻击者即使在 reveal 阶段恢复了私钥，也拿不出更早的承诺。代价是需要软分叉引入新的共识规则，并带来延迟与额外的区块空间开销。另一类是 **契约（covenant）保险库**：把资金锁在 "只能转入 PQC 输出" 的脚本中，或者设置时间锁加紧急 PQC 恢复路径。

### 9.5 迁移时间线与日落提案 / Migration Timeline and Sunset Proposals

| 时间 | 事件 | 来源 |
|---|---|---|
| 2016 | NIST 启动 PQC 标准化征集 | [Lit] |
| 2022-09 | NSA 发布 CNSA 2.0 | [Lit] |
| 2024-08 | NIST 发布 FIPS 203（ML-KEM）、FIPS 204（ML-DSA）、FIPS 205（SLH-DSA） | [Lit] |
| 2024-11 | NIST IR 8547（初始公开草案）：112 bit 安全的 RSA/ECC **2030 年后弃用（deprecated）**，所有量子脆弱算法 **2035 年后禁止（disallowed）** | [Lit] |
| 2024-2025 | BIP-360 草案持续修订；社区提出 "旧签名日落" 草案（例如 Lopp 等人的分阶段方案：阶段 A 禁止向量子脆弱输出转账，阶段 B 使旧 ECDSA/Schnorr 花费失效，阶段 C 研究基于零知识证明的种子恢复） | [Lit: 草案，细节可能变化] |
| 2030 | CNSA 2.0：软件/固件签名须专用 PQC；NIST 弃用节点 | [Lit] |
| 2033 | CNSA 2.0：浏览器、服务器与云服务须专用 PQC | [Lit] |
| 2035 | NIST 禁止量子脆弱算法；美国国家安全系统完成 PQC 过渡的目标年份 | [Lit] |

> [!NOTE]
> CNSA 2.0 要求 NIST Level 5（ML-KEM-1024、ML-DSA-87，或 LMS/XMSS 用于固件签名）。比特币社区讨论的 ML-DSA-44/65 并不满足 CNSA 2.0，但符合 NIST FIPS 204。是否选 Level 5 是 "安全裕度与区块空间" 之间的权衡：按 9.3 节模型推算，Schnorr + ML-DSA-87 混合交易为 witness 7324 WU、总权重 7874 WU（1969 vB），每块约 508 笔 [Calc]。

比特币的迁移面临一个独特的治理难题：**无法联系的持有者**（遗失私钥、早期矿工）。社区对此有两种立场，一是 "冻结/日落" 量子脆弱资金，避免 CRQC 持有者获得巨额横财并冲击市场；二是 "不干预"，以维护财产权与中立性。这一争论本身没有技术解，但技术上可以确定一点：迁移需要多年（一笔交易只能迁移一组 UTXO，全链迁移受区块空间限制），**必须在 CRQC 出现之前完成**。按 9.3 节的吞吐，假设每块全部用于 ML-DSA-65 混合迁移交易（676 笔），每年约 52560 个块，最多约 3550 万笔迁移交易/年。这还没有计入正常交易需求 [Calc]。

---

## 10. 理论与代码映射 / Theory-to-Code Mapping

| 理论章节 | 产品 / 引擎 | C ABI / Python 模块 | API 端点 | 测试与示例 |
|---|---|---|---|---|
| 第 2.1、3、4 节：群律、Shor ECDLP、2D 逆 QFT、脊线求解 | QuantumVista v9.0.0 `01-quantum-cloud-platform/cpp_core/shor_ecdlp_grover_engine.cpp` | `qv_shor_ecdlp_statevector`（C ABI 仅接收公钥 $Q$，采用 $\lvert x_1,x_2\rangle\lvert x_2 G - x_1 Q\rangle \Rightarrow j_1 + d \cdot j_2 \equiv 0 \pmod r$ 约定）；`quantumvista/simulators/cpp_engines.py`；`quantumvista/verticals/shor_ecdlp_bitcoin.py` | `GET /api/v1/cryptanalysis/presets`；`POST /api/v1/cryptanalysis/ecdlp-shor` | `tests/test_v90_bitcoin_ecdlp_shor_grover.py`；`examples/14_quantum_bitcoin_ecdlp_shor_and_grover_pow.py` |
| 第 8.1-8.2 节：Grover、PoW 微哈希预言机 | 同上 | `qv_grover_pow_preimage` | `POST /api/v1/cryptanalysis/grover-pow` | 同上 |
| 第 5 节：FTQC 资源模型、4 种 QEC 架构 | 同上 | `qv_ftqc_bitcoin_resource_estimate` | `POST /api/v1/cryptanalysis/ftqc-bitcoin-resources` | 同上 |
| 第 2.2-2.3 节：secp256k1、RFC 6979 ECDSA、BIP-340 Schnorr、SHA-256/SHA256d、RIPEMD-160/HASH160 | QShield v2.0.0 `02-pqc-security-platform/cpp_core/bitcoin_secp256k1_pqc_engine.cpp`（零依赖，4x64 limb） | `qs_bitcoin_secp256k1_kat_selftest` 等；导出声明见 `qshield_export.h` | `GET /api/v1/bitcoin/status` | `tests/test_bitcoin_secp256k1_pqc.py` |
| 第 6 节：地址格式与暴露分层 | 同上 + `qshield/bitcoin/`（Base58Check、Bech32、Bech32m） | Python 地址编码器 | `POST /api/v1/bitcoin/keygen-addresses` | `examples/05_bitcoin_quantum_audit_and_pqc_migration.py` |
| 第 7 节：泊松抢跑模型、组合风险 | `qshield/bitcoin/` UTXO 审计器 | Python 审计与模拟器 | `POST /api/v1/bitcoin/audit-utxos` | 同上 |
| 第 9 节：P2QRH 混合 witness、SHA3-256 承诺、权重计算、篡改检测 | C++20 引擎 + 既有 FIPS 204/205/202 引擎 | 混合签名/验证 C ABI | `POST /api/v1/bitcoin/hybrid-migrate` | 同上 |

请求/响应 schema 详见 [API_REFERENCE.md](API_REFERENCE.md)，架构决策记录见 [ARCHITECTURE_AND_ADR.md](ARCHITECTURE_AND_ADR.md)，性能与 KAT 结果见 [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md)。两个产品的使用说明分别见 [QuantumVista README](../01-quantum-cloud-platform/README.md) 与 [QShield README](../02-pqc-security-platform/README.md)。

**实现说明：**

- `qv_shor_ecdlp_statevector` 只接受小素数 $p$ 与 $3 \le m \le 5$。态矢量维数随 $2m + \lceil\log_2 \#E\rceil$ 指数增长，**从架构上** 就不可能扩展到 256 bit。
- `qv_grover_pow_preimage` 使用 ARX 微哈希预言机（$4 \le n \le 16$）模拟 "SHA256d < Target" 的结构，**不是** SHA-256 的量子线路实现。
- QShield 的 secp256k1 引擎是经典密码实现，用于生成地址、签名与审计，并通过 BIP-340 官方向量与 NIST SHA-256 / RIPEMD-160 向量自检。它不包含任何量子求解能力。

---

## 11. 防御性研究与伦理声明 / Defensive Research and Ethics Statement

> [!CAUTION]
> 本文档及配套代码 **仅用于教育、风险评估与防御性迁移规划**。

1. **玩具规模限定**：所有 Shor-ECDLP 仿真都在 $p \le$ 几十的玩具曲线上运行，是经典计算机上的精确态矢量仿真。它的复杂度随问题规模指数增长，**不具备、也无法获得** 恢复任何真实 secp256k1 私钥的能力。
2. **不提供攻击工具**：仓库不包含针对真实比特币地址的私钥搜索、内存池监听抢跑、RBF 替换广播等任何进攻性功能。UTXO 审计器只做离线分类与概率建模，默认数据为示例预设。
3. **资源估计的用途**：第 5 节的数字用于回答 "防御方还有多少时间"，引用的都是公开同行评审文献，不构成构建 CRQC 的工程指南。
4. **负责任披露**：如果使用者在本仓库的经典密码实现中发现缺陷（例如签名验证绕过），请通过私下渠道向维护者报告，不要公开利用。
5. **合规**：密码相关软件的使用与出口须遵守所在司法辖区的法律法规。生产环境的密钥管理应使用经过审计的库（如 libsecp256k1）与经过认证的 HSM。本仓库的从零实现用于教学与互操作验证。

---

## 12. 局限与开放问题 / Limitations and Open Problems

- **时间线不确定性**：专家调查（如 Global Risk Institute 年度《Quantum Threat Timeline Report》）给出的 CRQC 出现时间分布很宽。本文不对具体年份作预测。
- **物理估计假设敏感**：反应时间、解码器吞吐、魔术态工厂、长程连接（qLDPC 所需）等因素都可能让物理比特数相差一个数量级以上。
- **PQC 的成熟度**：ML-DSA 的侧信道防护、SLH-DSA 的签名体积，以及格密码的长期密码分析，仍是活跃的研究方向。混合（AND）构造可以对冲这些风险。
- **比特币治理**：任何新输出类型或日落规则都需要软分叉与广泛共识。本文的吞吐与时间估算只说明技术约束的量级。
- **模型简化**：第 7 节假设矿工按手续费贪心选择交易且 RBF 替换必定传播；第 9.3 节使用固定的 1 输入 2 输出模型。真实网络存在传播延迟、交易包中继与矿工策略差异。

---

## 13. 参考文献 / References

**量子算法 / Quantum algorithms**

1. P. W. Shor. "Polynomial-Time Algorithms for Prime Factorization and Discrete Logarithms on a Quantum Computer." *SIAM Journal on Computing* 26(5):1484-1509, 1997. arXiv:quant-ph/9508027.
2. J. Proos, C. Zalka. "Shor's discrete logarithm quantum algorithm for elliptic curves." *Quantum Information and Computation* 3(4):317-344, 2003. arXiv:quant-ph/0301141.
3. R. B. Griffiths, C.-S. Niu. "Semiclassical Fourier Transform for Quantum Computation." *Physical Review Letters* 76:3228, 1996. arXiv:quant-ph/9511007.
4. M. Ekerå. "Quantum algorithms for computing general discrete logarithms and orders with tradeoffs." *Journal of Mathematical Cryptology* 15(1), 2021.
5. L. K. Grover. "A fast quantum mechanical algorithm for database search." *Proceedings of the 28th ACM STOC*, 1996. arXiv:quant-ph/9605043.
6. M. Boyer, G. Brassard, P. Høyer, A. Tapp. "Tight bounds on quantum searching." *Fortschritte der Physik* 46:493-505, 1998. arXiv:quant-ph/9605034.
7. C. H. Bennett, E. Bernstein, G. Brassard, U. Vazirani. "Strengths and Weaknesses of Quantum Computing." *SIAM Journal on Computing* 26(5):1510-1523, 1997. arXiv:quant-ph/9701001.
8. C. Zalka. "Grover's quantum searching algorithm is optimal." *Physical Review A* 60:2746, 1999. arXiv:quant-ph/9711070.

**资源估计与容错 / Resource estimation and fault tolerance**

9. M. Roetteler, M. Naehrig, K. M. Svore, K. Lauter. "Quantum Resource Estimates for Computing Elliptic Curve Discrete Logarithms." *ASIACRYPT 2017*, LNCS 10625. arXiv:1706.06752.
10. T. Häner, S. Jaques, M. Naehrig, M. Roetteler, M. Soeken. "Improved Quantum Circuits for Elliptic Curve Discrete Logarithms." *PQCrypto 2020*, LNCS 12100. arXiv:2001.09580.
11. D. Litinski. "How to compute a 256-bit elliptic curve private key with only 50 million Toffoli gates." arXiv:2306.08585, 2023.
12. D. Litinski, N. Nickerson. "Active volume: An architecture for efficient fault-tolerant quantum computers with limited non-local connections." arXiv:2211.15465, 2022.
13. D. Litinski. "A Game of Surface Codes: Large-Scale Quantum Computing with Lattice Surgery." *Quantum* 3:128, 2019. arXiv:1808.02892.
14. M. Webber, V. Elfving, S. Weidt, W. K. Hensinger. "The impact of hardware specifications on reaching quantum advantage in the fault tolerant regime." *AVS Quantum Science* 4:013801, 2022.
15. C. Gidney, M. Ekerå. "How to factor 2048 bit RSA integers in 8 hours using 20 million noisy qubits." *Quantum* 5:433, 2021. arXiv:1905.09749.
16. C. Gidney. "How to factor 2048 bit RSA integers with less than a million noisy qubits." arXiv:2505.15917, 2025.
17. A. G. Fowler, M. Mariantoni, J. M. Martinis, A. N. Cleland. "Surface codes: Towards practical large-scale quantum computation." *Physical Review A* 86:032324, 2012. arXiv:1208.0928.
18. J. P. Bonilla Ataides, D. K. Tuckett, S. D. Bartlett, S. T. Flammia, B. J. Brown. "The XZZX surface code." *Nature Communications* 12:2172, 2021. arXiv:2009.07851.
19. S. Bravyi, A. W. Cross, J. M. Gambetta, D. Maslov, P. Rall, T. J. Yoder. "High-threshold and low-overhead fault-tolerant quantum memory." *Nature* 627:778-782, 2024. arXiv:2308.07915.
20. É. Gouzien, D. Ruiz, F.-M. Le Régent, J. Guillaud, N. Sangouard. "Performance Analysis of a Repetition Cat Code Architecture: Computing 256-bit Elliptic Curve Logarithm in 9 Hours with 126 133 Cat Qubits." *Physical Review Letters* 131:040602, 2023. arXiv:2302.06639.

**比特币与量子风险 / Bitcoin and quantum risk**

21. D. Aggarwal, G. K. Brennen, T. Lee, M. Santha, M. Tomamichel. "Quantum attacks on Bitcoin, and how to protect against them." *Ledger* 3, 2018. arXiv:1710.10377.
22. I. Stewart, D. Ilie, A. Zamyatin, S. Werner, M. F. Torshizi, W. J. Knottenbelt. "Committing to quantum resistance: a slow defence for Bitcoin against a fast quantum computing attack." *Royal Society Open Science* 5(6):180410, 2018.
23. Deloitte. "Quantum computers and the Bitcoin blockchain." Deloitte Netherlands, web article（暴露量估算来源，属非同行评审估算）.
24. M. Mosca, M. Piani. *Quantum Threat Timeline Report*. Global Risk Institute / evolutionQ, annual editions.

**比特币标准 / Bitcoin standards**

25. P. Wuille, J. Nick, T. Ruffing. "BIP-340: Schnorr Signatures for secp256k1." 2020.
26. P. Wuille, J. Nick, A. Towns. "BIP-341: Taproot: SegWit version 1 spending rules." 2020.
27. E. Lombrozo, J. Lau, P. Wuille. "BIP-141: Segregated Witness (Consensus layer)." 2015.
28. P. Wuille, G. Maxwell. "BIP-173: Base32 address format for native v0-16 witness outputs." 2017.
29. P. Wuille. "BIP-350: Bech32m format for v1+ witness addresses." 2020.
30. H. Beast et al. "BIP-360: Pay to Quantum Resistant Hash (P2QRH)." Draft, bitcoin/bips repository, 2024-2025（文本持续修订）.
31. J. Lopp et al. "Post Quantum Migration and Legacy Signature Sunset." Draft BIP proposal, 2025（草案，细节可能变化）.
32. T. Pornin. "RFC 6979: Deterministic Usage of the Digital Signature Algorithm (DSA) and Elliptic Curve Digital Signature Algorithm (ECDSA)." IETF, 2013.
33. Certicom Research. "SEC 2: Recommended Elliptic Curve Domain Parameters," Version 2.0, 2010.

**NIST 与政策 / NIST and policy**

34. NIST. FIPS 180-4, *Secure Hash Standard (SHS)*, 2015.
35. NIST. FIPS 202, *SHA-3 Standard: Permutation-Based Hash and Extendable-Output Functions*, 2015.
36. NIST. FIPS 203, *Module-Lattice-Based Key-Encapsulation Mechanism Standard*, 2024.
37. NIST. FIPS 204, *Module-Lattice-Based Digital Signature Standard*, 2024.
38. NIST. FIPS 205, *Stateless Hash-Based Digital Signature Standard*, 2024.
39. NIST. IR 8547 (Initial Public Draft), *Transition to Post-Quantum Cryptography Standards*, November 2024.
40. National Security Agency. *Announcing the Commercial National Security Algorithm Suite 2.0 (CNSA 2.0)*, Cybersecurity Advisory, September 2022.
41. H. Dobbertin, A. Bosselaers, B. Preneel. "RIPEMD-160: A Strengthened Version of RIPEMD." *Fast Software Encryption (FSE) 1996*, LNCS 1039, pp. 71-82.

---

*本文所有 [Calc] 数字均可由文中公式复算。[Model] 数字以 QuantumVista Studio v9.0.0 与 QShield PQC Enterprise v2.0.0 的 API 实时输出为准。*
