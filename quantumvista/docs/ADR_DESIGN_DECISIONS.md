# QuantumVista Studio v9.0 (`v9.0.0`) — 架构决策记录 (ADR)

> 本文件提炼 QuantumVista Studio 纯软件量子仿真与编译器工作台最核心的 **12 项架构决策**（完整双纯软件旗舰 ADR 见根目录 [`docs/ARCHITECTURE_AND_ADR.md`](../../docs/ARCHITECTURE_AND_ADR.md)）。

---

1. **ADR-001 · SoA AVX2+FMA 态矢内存布局（`statevector_avx2.cpp`）**：摒弃 `std::complex` AoS 交错存储，采用分离 `re[] / im[]` 零拷贝指针，满载 256-bit YMM FMA 流水线，20Q 压至 `10.34 ms`（`3.33e-16` 误差）。
2. **ADR-002 · 64-Bit 位压缩辛表 + 硬件 `POPCNT` 稳定子（`stabilizer_bitpacked.cpp`）**：按 `uint64_t` 打包辛矩阵行，内存省 `8×`、行乘提速 `~40×`，2,048Q × 512 shots 仅 `78.66 ms`。
3. **ADR-003 · 表面码确定性每样本 OpenMP 播种、2-Opt MWPM 与半边 Union-Find（`surface_qec_engine.cpp`）**：消除多线程动态调度随机偏差，高权重缺陷突发 ($k>16$) 经 6 轮 2-Opt 交换精修，110 万次解码 `6.041 s` 且 100% 可复现。
4. **ADR-004 · 多家族 FTQC 解码体系（IBM Gross `[[144,12,12]]` qLDPC + 15-to-1 MSD + `[[19,1,5]]` Color + XZZX 偏置码）**：覆盖高码率低开销（`12×` 密度）、魔态蒸馏（`277.1×` 立方抑制）与偏置噪声抗性（$\eta=100\times$ 超越 CSS `10.3%` 阈值）。
5. **ADR-005 · 无矩阵 OpenMP Lanczos 与 24Q MPO / 32Q TEBD 破除指数内存墙**：以 `14.5 MB` 替代 `32 GB` 稠密矩阵求解 16Q 2D `4×4` 伊辛量子相变；24Q MPO `0.666 ms` 突破 4 PB 密度矩阵内存极限。
6. **ADR-006 · 多层级编译栈与多框架源码互转（ZX-Calculus + Litinski + SABRE O3 + Qiskit/Cirq/PennyLane）**：逻辑层（ZX `-71.03%` 门）、容错层（Litinski `2.0×`）、物理拓扑层（SABRE `+26.78%` 保真度）分层优化，并支持 `POST /api/v1/compiler/convert` 等价性验证（`F=1.0`）。
7. **ADR-007 · Gray-Code Glynn #P-Hard 积和式与非阿贝尔 Majorana 编织**：利用格雷码每次仅翻转 1 位符号将积和式复杂度压至 $O(n\cdot 2^{n-1})$（`18×18` 仅 `2.24 ms`），并检验 64 维 Fock Majorana 编织 Yang-Baxter `0.0`。
8. **ADR-008 · 粒子数守恒 8Q `LiH` Givens-UCCSD 与门级 6Q QFT 谱方法 PDE**：基于 Heitler-London 积分对称性保护单态基态（全曲线 `0.0 mHa` 误差、$U(1)$ 误差 `2.22e-16`）；344 门纯电路 QFT-PDE 达到 `L2 = 1.47e-15`。
9. **ADR-009 · 模拟 Soft-IQ 对数似然比（LLR）精确 Viterbi MAP 时空解码（`qec_neural_mwpm_fusion.cpp`）**：直接将连续色散 IQ 似然比馈入 32 态时空路径度量，实测 `1.38M shots/s` 下实现峰值 **`2.83×`** LER 压制。
10. **ADR-010 · 12Q 受挫自旋玻璃 1+2 体反绝热捷径（CD/STA, `quantum_annealing_spin_glass.cpp`）**：在 4,096 维精确 Hilbert 空间叠加变分规范势，将 `T=1.0` 快淬火基态概率提升 **`783.25×`**（模长误差 `2.18e-14`）。
11. **ADR-011 · 纯软件解耦与三路自定义噪声/ZNE 对比（`pure_software_v8.py`）**：彻底剥离外部硬件测控依赖，将硬件噪声建模收敛为可交互调参的纯软件仿真模型（理想态矢 vs 自定义 Kraus 密度矩阵 vs `1x/3x/5x` 酉折叠 ZNE，实测 TVD 压制 `10.88×`）。
12. **ADR-012 · 真实业务 CSV/JSON 数据求解器与独立双仓产品边界**：在 QuantumVista Studio 中提供可直接导入企业真实 CSV/JSON 的投资组合、VRP 路径与加权图 MaxCut 量子优化工作台，同时将完整企业级后量子密码（CBOM/KMS/PKI/Hybrid TLS）拆分至独立旗舰 `量盾 QShield PQC Enterprise v2.0`。
13. **ADR-013 · 第 26 引擎：玩具曲线 Shor ECDLP 精确态矢 + Grover PoW + FTQC 比特币资源模型（`shor_ecdlp_grover_engine.cpp`）**：以精确仿射群律与 2D 逆 QFT 在 $3 \le m \le 5$ 的玩具素域曲线上完整复现 Shor ECDLP（脊线 $k_2 \equiv d\,k_1 \pmod r$，确定性校验 $d_{\text{rec}}G = Q$，绝不回显输入私钥），并以 Roetteler / Webber / Litinski / IBM Gross qLDPC 文献锚定 4 架构 FTQC 资源模型对比比特币 `600 s` 内存池窗口；攻击能力被刻意限制在玩具规模，作为防御性迁移规划与教学工具（见根目录 `SECURITY.md`）。
