// Published resource estimates for breaking 256-bit elliptic-curve keys (and RSA-2048 for
// comparison) with Shor's algorithm. Every figure is taken from the paper's own abstract
// (read 2026-12-23); none is computed here except where `note` says so.
const T = (zh, en) => ({ zh, en });
export const estimates = [
  { year: 2017, who: 'Roetteler, Naehrig, Svore, Lauter', url: 'https://arxiv.org/abs/1706.06752', target: T('256 位素域曲线', '256-bit prime-field curve'),
    cost: T('至多 2,330 个逻辑量子比特，约 1.3 × 10<sup>11</sup> 个 Toffoli 门', 'at most 2,330 logical qubits, about 1.3 × 10<sup>11</sup> Toffoli gates'),
    if: T('摘要给出公式，这里代入 n = 256', 'the abstract gives formulas; here n = 256') },
  { year: 2021, who: 'Webber, Elfving, Weidt, Hensinger', url: 'https://arxiv.org/abs/2108.12371', target: T('比特币的 256 位曲线', 'Bitcoin’s 256-bit curve'),
    cost: T('1 小时内：约 3.17 亿个物理量子比特；1 天内：约 1,300 万个', 'within an hour: about 317 million physical qubits; within a day: about 13 million'),
    if: T('表面码，周期 1 µs，反应时间 10 µs，物理错误率 10<sup>−3</sup>', 'surface code, 1 µs cycle, 10 µs reaction time, 10<sup>−3</sup> physical error rate') },
  { year: 2023, who: 'Gouzien, Ruiz, Le Régent, Guillaud, Sangouard', url: 'https://arxiv.org/abs/2302.06639', target: T('256 位曲线', '256-bit curve'),
    cost: T('126,133 个猫量子比特，9 小时', '126,133 cat qubits, 9 hours'),
    if: T('重复码猫量子比特，单光子与双光子损耗之比 10<sup>−5</sup>，周期 500 ns', 'repetition cat code, single- to two-photon loss ratio 10<sup>−5</sup>, 500 ns cycle') },
  { year: 2023, who: 'Litinski', url: 'https://arxiv.org/abs/2306.08585', target: T('256 位曲线', '256-bit curve'),
    cost: T('6,000 个模块，每个 1,152 个物理量子比特，每 10 分钟一把私钥', '6,000 modules of 1,152 physical qubits each, one key every 10 minutes'),
    if: T('周期 10 µs，模块间有非局域连接；只有平面近邻连接时每 38 小时一把', '10 µs cycle, non-local links between modules; one key every 38 hours with 2D-local links only') },
  { year: 2026, who: 'Babbush, Zalcman, Gidney et al.', url: 'https://arxiv.org/abs/2603.28846', target: T('256 位曲线', '256-bit curve'),
    cost: T('少于 1,200 个逻辑量子比特和 9,000 万个 Toffoli 门；少于 50 万个物理量子比特，几分钟', 'fewer than 1,200 logical qubits and 90 million Toffoli gates; fewer than half a million physical qubits, minutes'),
    if: T('超导，平面连接，物理错误率 10<sup>−3</sup>', 'superconducting, planar connectivity, 10<sup>−3</sup> physical error rate') },
  { year: 2026, who: 'Cain, Xu, King et al.', url: 'https://arxiv.org/abs/2603.28627', target: T('P-256 曲线', 'curve P-256'),
    cost: T('26,000 个物理量子比特，几天', '26,000 physical qubits, a few days'),
    if: T('可重构的中性原子阵列（设计）', 'reconfigurable neutral-atom arrays (a design)') },
  { year: 2026, who: 'Häner, Tripier et al.', url: 'https://arxiv.org/abs/2609.05625', target: T('secp256k1', 'secp256k1'),
    cost: T('约 1,450 个逻辑量子比特、4,000 万个 Toffoli 门；19,397 个物理量子比特，约 25.7 天', 'about 1,450 logical qubits and 40 million Toffoli gates; 19,397 physical qubits, about 25.7 days'),
    if: T('容错离子阱', 'fault-tolerant trapped ions') },
  { year: 2026, who: 'Pappalardo, Goudarzi et al.', url: 'https://arxiv.org/abs/2610.37839', target: T('secp256k1', 'secp256k1'),
    cost: T('至多 30,000 个猫量子比特，1 小时', 'at most 30,000 cat qubits, 1 hour'),
    if: T('周期 1 µs，反应时间 10 µs，相位翻转概率 5 × 10<sup>−4</sup>，没有比特翻转', '1 µs cycle, 10 µs reaction time, phase-flip probability 5 × 10<sup>−4</sup>, no bit flips') },
];
export const rsa = [
  { year: 2019, who: 'Gidney, Ekerå', url: 'https://arxiv.org/abs/1905.09749', target: T('RSA-2048', 'RSA-2048'),
    cost: T('2,000 万个含噪量子比特，8 小时', '20 million noisy qubits, 8 hours'),
    if: T('平面超导，物理错误率 10<sup>−3</sup>，周期 1 µs，反应时间 10 µs', 'planar superconducting, 10<sup>−3</sup> physical error rate, 1 µs cycle, 10 µs reaction time') },
  { year: 2025, who: 'Gidney', url: 'https://arxiv.org/abs/2505.15917', target: T('RSA-2048', 'RSA-2048'),
    cost: T('不到 100 万个含噪量子比特，不到一周', 'fewer than a million noisy qubits, less than a week'),
    if: T('正方形网格、近邻连接，门错误率 0.1%，周期 1 µs，反应时间 10 µs，与 2019 年那篇相同', 'square grid with nearest-neighbour connections, 0.1% gate error rate, 1 µs cycle, 10 µs reaction time, as in 2019') },
  { year: 2026, who: 'Webster, Berent et al.', url: 'https://arxiv.org/abs/2602.11457', target: T('RSA-2048', 'RSA-2048'),
    cost: T('不到 10 万个物理量子比特', 'fewer than 100,000 physical qubits'),
    if: T('qLDPC 码，物理错误率 10<sup>−3</sup>，周期 1 µs，反应时间 10 µs', 'qLDPC codes, 10<sup>−3</sup> physical error rate, 1 µs cycle, 10 µs reaction time') },
  { year: 2026, who: 'Pappalardo, Goudarzi et al.', url: 'https://arxiv.org/abs/2610.37839', target: T('RSA-2048', 'RSA-2048'),
    cost: T('约 23,000 个猫量子比特，3.14 天', 'about 23,000 cat qubits, 3.14 days'),
    if: T('周期 1 µs，反应时间 10 µs，相位翻转概率 5 × 10<sup>−4</sup>，没有比特翻转', '1 µs cycle, 10 µs reaction time, phase-flip probability 5 × 10<sup>−4</sup>, no bit flips') },
];
