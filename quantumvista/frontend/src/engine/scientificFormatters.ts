/**
 * QuantumVista Studio v9.0 — 专业量子计算与纯软件仿真指标中文标签与物理单位映射字典
 */

const EXACT_LABELS: Record<string, string> = {
  // 执行耗时与吞吐
  elapsed_ms: "执行耗时 (ms)",
  total_elapsed_ms: "总运行耗时 (ms)",
  avg_decode_us: "平均解码延迟 (μs)",
  shots_per_sec: "吞吐速率 (shots/s)",
  trials_per_sec: "采样吞吐 (trials/s)",
  throughput_shots_per_sec: "解码吞吐 (shots/s)",
  speedup_vs_python: "C++20 加速比 (x)",
  cpp20_ms: "C++20 耗时 (ms)",
  python_ms: "Python 参考耗时 (ms)",
  total_shots: "总采样次数",
  total_mc_trials: "蒙特卡洛总采样数",
  num_qubits: "量子比特数 (n)",
  max_perm_n: "永久式阶数 (N)",

  // 量子化学与分子势能面
  molecule: "目标分子",
  engine: "计算引擎",
  pes_curve: "势能面曲线 (PES)",
  r_angstrom: "键长 R (Å)",
  bond_length_angstrom: "键长 R (Å)",
  bond_angstrom: "键长 R (Å)",
  e_rhf_ha: "E_RHF (Ha)",
  e_hf_ha: "E_HF (Ha)",
  e_fci_ha: "E_FCI (Ha)",
  e_vqe_ha: "E_VQE (Ha)",
  e_uccsd_ha: "E_UCCSD (Ha)",
  hf_energy_ha: "E_RHF (Ha)",
  fci_energy_ha: "E_FCI (Ha)",
  vqe_energy_ha: "E_VQE (Ha)",
  ground_state_energy: "基态能量 E_0 (Ha)",
  uccsd_err_mha: "|ΔE| UCCSD 误差 (mHa)",
  error_mha: "|ΔE| 误差 (mHa)",
  max_error_mha: "最大 |ΔE| 误差 (mHa)",
  equilibrium_error_mha: "平衡态 |ΔE| (mHa)",
  equilibrium_r_angstrom: "平衡键长 R_eq (Å)",
  equilibrium_fci_ha: "平衡 FCI 能量 (Ha)",
  max_uccsd_error_mha: "最大 UCCSD 误差 (mHa)",
  rhf_breakdown_at_3p2a_mha: "3.2Å RHF 偏差 (mHa)",
  max_n_up_conservation_err: "自旋上守恒误差",
  max_n_dn_conservation_err: "自旋下守恒误差",
  max_norm_err: "波函数归一化误差",
  dissociation_energy_mha: "分子解离能 D_e (mHa)",
  chemical_accuracy_verified: "化学精度达标 (<1.6 mHa)",
  chemical_accuracy_mha: "化学精度阈值 (mHa)",
  correlation_energy_mha: "关联能 (mHa)",
  doublon_density: "双占据密度 <n_up n_dn>",

  // 组合优化与量化金融
  spot_s0: "标的价格 S0",
  strike_k: "行权价 K",
  exact_bs_price: "Black-Scholes 精确解",
  iqae_estimated_price: "IQAE 量子估值",
  abs_error: "绝对误差",
  relative_error_pct: "相对误差 (%)",
  approximation_ratio: "近似比 (r)",
  optimal_cut: "精确最优割值",
  qaoa_cut: "QAOA 期望割值",
  cvar_alpha: "CVaR 尾部分位 (α)",
  success_probability: "基态成功概率 P",
  cd_success_probability: "反绝热 CD-QA 成功率",
  qa_success_probability: "标准 QA 成功率",
  cd_enhancement_factor: "反绝热增益 (x)",

  // 多体物理、张量网络与玻色子
  chi_max: "最大键维 (χ)",
  truncation_fidelity_bound: "SVD 截断保真度下界",
  max_entanglement_entropy_bits: "最大纠缠熵 S (bits)",
  wigner_grid_2d: "维格纳相空间 W(q, p)",
  wigner_negativity_volume: "维格纳负性体积",
  wigner_min: "W_min",
  wigner_max: "W_max",
  mean_photon_number: "平均光子数 <n>",
  gkp_squeezing_db: "GKP 压缩度 (dB)",
  non_classical_negativity_verified: "非经典负性验证",
  magnetization: "磁化强度 <|M_z|>",
  susceptibility: "磁化率 (χ_z)",
  autocorrelation: "次谐波自相关 Z(t)Z(0)",
  l2_error: "L2 谱误差",
  kl_divergence: "KL 散度",

  // 容错纠错、误差缓解与编译
  p_phys: "物理错误率 p",
  p_total: "总错误率 p",
  p_error: "物理错误率 p",
  p_in: "输入错误率 p_in",
  p_out_mc: "蒸馏蒙特卡洛 p_out",
  p_out_analytic: "理论 35*p^3 输出",
  ler: "逻辑错误率 LER",
  ler_total: "块逻辑错误率",
  ler_per_round: "单轮逻辑错误率",
  ler_hard: "硬判决 LER",
  ler_soft_iq: "Soft-IQ LLR MAP LER",
  css_biased_ler: "CSS 偏置 LER",
  xzzx_biased_ler: "XZZX 偏置 LER",
  p0p10_css_ler: "CSS LER (p=10%)",
  p0p10_xzzx_ler: "XZZX LER (p=10%)",
  p0p10_suppression_factor: "XZZX 抑制倍数 (x)",
  suppression_factor: "LER 抑制倍数 (x)",
  snr: "读出信噪比 SNR",
  snr_1p8_suppression_factor: "Soft-IQ 增益 (SNR 1.8)",
  peak_suppression_factor: "峰值 Soft-IQ 增益 (x)",
  soft_iq_advantage_verified: "Soft-IQ 优势验证",
  xzzx_advantage_verified: "XZZX 阈值优势验证",
  bposd1_block_ler: "BP+OSD1 块 LER",
  bp_only_block_ler: "纯 BP 块 LER",
  per_logical_qubit_ler: "单逻辑比特 LER",
  physical_qubit_reduction_factor: "物理比特节省倍数 (x)",
  ptm_before: "随机编译前 PTM",
  ptm_after: "泡利旋转后 PTM",
  off_diagonal_suppression_pct: "非对角串扰抑制 (%)",
  f_xeb: "线性 XEB 保真度",
  t_count: "T 门数量",
  t_count_reduction_pct: "T 门削减比例 (%)",
  estimated_fidelity: "预估线路保真度",
  noisy_hellinger_fidelity: "含噪 Hellinger 保真度",
  zne_hellinger_fidelity: "ZNE 缓解后保真度",
  zne_error_reduction_factor: "ZNE 误差压制倍数 (x)",
  noisy_tvd: "含噪总变差距离 TVD",
  zne_tvd: "ZNE 缓解后 TVD",
  sharpe_ratio: "夏普比率 (Sharpe)",
  savings_pct: "里程节省率 (%)",
};

const UPPER_TOKENS = new Set([
  "pes", "rhf", "fci", "hf", "vqe", "vqd", "uccsd", "qaoa", "iqae", "qpe", "hhl",
  "qft", "pde", "qbm", "mpo", "mps", "tebd", "tfim", "dtc", "qpt", "gkp", "ptm",
  "cdr", "zne", "pec", "xeb", "qsp", "qsvt", "zx", "sabre", "ftqc", "qec", "ler",
  "snr", "llr", "map", "mwpm", "uf", "qldpc", "msd", "vrp", "cvar", "udmis", "cd",
  "qa", "rc", "jw", "bk", "tvd", "qubo",
]);

function titleWords(snake: string): string {
  return snake
    .split("_")
    .filter(Boolean)
    .map((w) => (UPPER_TOKENS.has(w) ? w.toUpperCase() : w[0].toUpperCase() + w.slice(1)))
    .join(" ");
}

export function formatScientificLabel(rawKey: string): string {
  const norm = rawKey.trim().toLowerCase().replace(/[\s-]+/g, "_");
  if (EXACT_LABELS[norm]) return EXACT_LABELS[norm];

  if (norm.endsWith("_ms")) return `${titleWords(norm.slice(0, -3))} (ms)`;
  if (norm.endsWith("_us")) return `${titleWords(norm.slice(0, -3))} (μs)`;
  if (norm.endsWith("_ns")) return `${titleWords(norm.slice(0, -3))} (ns)`;
  if (norm.endsWith("_ha")) return `${titleWords(norm.slice(0, -3))} (Ha)`;
  if (norm.endsWith("_mha")) return `${titleWords(norm.slice(0, -4))} (mHa)`;
  if (norm.endsWith("_pct")) return `${titleWords(norm.slice(0, -4))} (%)`;
  if (norm.endsWith("_km")) return `${titleWords(norm.slice(0, -3))} (km)`;
  if (norm.endsWith("_ghz")) return `${titleWords(norm.slice(0, -4))} (GHz)`;
  if (norm.endsWith("_db")) return `${titleWords(norm.slice(0, -3))} (dB)`;
  if (norm.endsWith("_angstrom")) return `${titleWords(norm.slice(0, -9))} (Å)`;
  return titleWords(norm);
}
