"""
QuantumVista — Multi-Vendor Virtual QPU Fleet & Calibration Profiles (虚拟量子芯片硬件抽象层)
=============================================================================================

模拟工业级量子云平台后端管理，内置三款代表性物理架构的 10~12 比特虚拟量子处理器 (vQPU)：
1. wukong_12q_grid     : 3x4 二维网格超导芯片（对标本源悟空 / 祖冲之号二维阵列，含真实非均匀边缘缺陷比特）
2. heron_12q_heavyhex  : 12比特低串扰重六角桥接超导芯片（对标 IBM Heron 架构）
3. aria_10q_iontrap    : 10比特全连接离子阱量子处理器（对标 IonQ Aria，零路由开销但门时长较长）
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Sequence, Tuple


@dataclass
class QubitCalib:
    """单颗物理量子比特的实测标定参数."""

    qubit_id: int
    freq_ghz: float
    anharmonicity_mhz: float
    t1_us: float
    t2_us: float
    error_1q: float
    readout_e01: float       # P(测得1 | 真实0)
    readout_e10: float       # P(测得0 | 真实1)
    gate_1q_ns: float
    pi_pulse_amp: float
    x_pos: float             # 芯片版图归一化坐标 X in [0, 1]
    y_pos: float             # 芯片版图归一化坐标 Y in [0, 1]

    @property
    def readout_error_avg(self) -> float:
        return 0.5 * (self.readout_e01 + self.readout_e10)


@dataclass
class CouplerCalib:
    """连接两颗相邻物理比特的可调耦合器 (Tunable Coupler / Bus Resonator) 标定参数."""

    u: int
    v: int
    error_2q: float
    gate_2q_ns: float
    cx_fidelity: float


class VirtualQPU:
    """虚拟量子处理器硬件抽象对象 (Hardware Abstraction Layer Backend)."""

    def __init__(
        self,
        backend_id: str,
        title: str,
        modality: str,
        native_gates: Tuple[str, ...],
        qubits: Sequence[QubitCalib],
        couplers: Sequence[CouplerCalib],
        description: str,
    ) -> None:
        self.backend_id = backend_id
        self.title = title
        self.modality = modality
        self.native_gates = native_gates
        self.qubits: List[QubitCalib] = list(qubits)
        self.couplers: List[CouplerCalib] = list(couplers)
        self.description = description
        self.num_qubits = len(self.qubits)

        self.adj: Dict[int, List[int]] = {q.qubit_id: [] for q in self.qubits}
        self.edge_map: Dict[Tuple[int, int], CouplerCalib] = {}
        for c in self.couplers:
            self.adj[c.u].append(c.v)
            self.adj[c.v].append(c.u)
            self.edge_map[(c.u, c.v)] = c
            self.edge_map[(c.v, c.u)] = c

        self.dist_matrix: List[List[int]] = self._compute_all_pairs_hops()

    def _compute_all_pairs_hops(self) -> List[List[int]]:
        n = self.num_qubits
        dist = [[999] * n for _ in range(n)]
        for src in range(n):
            dist[src][src] = 0
            q: deque[int] = deque([src])
            while q:
                cur = q.popleft()
                for nxt in self.adj[cur]:
                    if dist[src][nxt] > dist[src][cur] + 1:
                        dist[src][nxt] = dist[src][cur] + 1
                        q.append(nxt)
        return dist

    def is_adjacent(self, u: int, v: int) -> bool:
        return (u, v) in self.edge_map

    def coupler_error(self, u: int, v: int) -> float:
        c = self.edge_map.get((u, v))
        return c.error_2q if c is not None else 0.15

    def gate_duration_ns(self, is_two_qubit: bool, u: int = 0, v: int = 0) -> float:
        if is_two_qubit:
            c = self.edge_map.get((u, v))
            return c.gate_2q_ns if c is not None else 200.0
        return self.qubits[u].gate_1q_ns

    def average_metrics(self) -> Dict[str, float]:
        avg_t1 = sum(q.t1_us for q in self.qubits) / self.num_qubits
        avg_t2 = sum(q.t2_us for q in self.qubits) / self.num_qubits
        avg_1q_fid = 1.0 - sum(q.error_1q for q in self.qubits) / self.num_qubits
        avg_2q_fid = sum(c.cx_fidelity for c in self.couplers) / max(1, len(self.couplers))
        avg_ro_err = sum(q.readout_error_avg for q in self.qubits) / self.num_qubits
        return {
            "avg_t1_us": round(avg_t1, 2),
            "avg_t2_us": round(avg_t2, 2),
            "avg_1q_fidelity": round(avg_1q_fid, 5),
            "avg_2q_fidelity": round(avg_2q_fid, 5),
            "avg_readout_error": round(avg_ro_err, 5),
        }

    def to_dict(self) -> Dict[str, object]:
        return {
            "backend_id": self.backend_id,
            "title": self.title,
            "modality": self.modality,
            "num_qubits": self.num_qubits,
            "native_gates": list(self.native_gates),
            "description": self.description,
            "summary": self.average_metrics(),
            "qubits": [asdict(q) for q in self.qubits],
            "couplers": [asdict(c) for c in self.couplers],
        }


def _build_wukong_12q_grid() -> VirtualQPU:
    """构建 3x4 二维超导晶格芯片（特意在角落 Q0、Q11 设置较低 T2 与较高耦合误差，以检验噪声感知布局编译器！）."""
    qubits: List[QubitCalib] = []
    # 3 行 x 4 列
    degraded = {0, 11}
    for idx in range(12):
        r, c = divmod(idx, 4)
        is_bad = idx in degraded
        t1 = 68.0 if is_bad else 135.0 + 9.0 * ((idx * 3) % 5)
        t2 = 42.0 if is_bad else 108.0 + 7.5 * ((idx * 5) % 4)
        err1 = 0.0018 if is_bad else 0.00035 + 0.00005 * (idx % 3)
        ro = 0.038 if is_bad else 0.009 + 0.002 * (idx % 3)
        qubits.append(
            QubitCalib(
                qubit_id=idx,
                freq_ghz=round(4.88 + 0.045 * ((idx * 7) % 9), 4),
                anharmonicity_mhz=-278.0 - 4.0 * (idx % 3),
                t1_us=t1,
                t2_us=t2,
                error_1q=round(err1, 6),
                readout_e01=round(ro * 0.85, 5),
                readout_e10=round(ro * 1.15, 5),
                gate_1q_ns=32.0,
                pi_pulse_amp=round(0.192 + 0.003 * (idx % 4), 4),
                x_pos=round(0.14 + 0.24 * c, 3),
                y_pos=round(0.20 + 0.30 * r, 3),
            )
        )

    raw_edges: List[Tuple[int, int]] = []
    for r in range(3):
        for c in range(4):
            u = r * 4 + c
            if c + 1 < 4:
                raw_edges.append((u, u + 1))
            if r + 1 < 3:
                raw_edges.append((u, u + 4))

    couplers: List[CouplerCalib] = []
    for u, v in raw_edges:
        bad_edge = (u in degraded) or (v in degraded)
        err2 = 0.032 if bad_edge else round(0.0065 + 0.0012 * ((u + v) % 4), 5)
        couplers.append(
            CouplerCalib(
                u=u,
                v=v,
                error_2q=err2,
                gate_2q_ns=160.0,
                cx_fidelity=round(1.0 - err2, 5),
            )
        )

    return VirtualQPU(
        backend_id="wukong_12q_grid",
        title="Wukong-12Q 二维超导网格芯片",
        modality="Superconducting Transmon (2D Lattice)",
        native_gates=("rz", "sx", "x", "cx"),
        qubits=qubits,
        couplers=couplers,
        description="3×4 二维超导比特阵列，中心区域 (Q1~Q10) 具有 >99.2% 双比特门保真度，边缘 (Q0, Q11) 模拟热缺陷比特。",
    )


def _build_heron_12q_heavyhex() -> VirtualQPU:
    """构建 12 比特稀疏重六角桥接超导芯片（抑制频率碰撞串扰，平均保真度极高，但连通度稀疏）."""
    coords = [
        (0.12, 0.20), (0.36, 0.20), (0.60, 0.20), (0.84, 0.20),
        (0.12, 0.50),               (0.60, 0.50),
        (0.12, 0.80), (0.36, 0.80), (0.60, 0.80), (0.84, 0.80),
        (0.36, 0.50), (0.84, 0.50),
    ]
    edges = [
        (0, 1), (1, 2), (2, 3),
        (0, 4), (4, 6),
        (2, 5), (5, 8),
        (6, 7), (7, 8), (8, 9),
        (1, 10), (10, 7),
        (3, 11), (11, 9),
    ]
    qubits = [
        QubitCalib(
            qubit_id=i,
            freq_ghz=round(4.95 + 0.03 * (i % 5), 4),
            anharmonicity_mhz=-310.0,
            t1_us=185.0 + 10.0 * (i % 4),
            t2_us=155.0 + 8.0 * (i % 3),
            error_1q=0.00022,
            readout_e01=0.006,
            readout_e10=0.008,
            gate_1q_ns=28.0,
            pi_pulse_amp=0.196,
            x_pos=coords[i][0],
            y_pos=coords[i][1],
        )
        for i in range(12)
    ]
    couplers = [
        CouplerCalib(
            u=u,
            v=v,
            error_2q=round(0.0038 + 0.0006 * ((u + v) % 3), 5),
            gate_2q_ns=120.0,
            cx_fidelity=round(1.0 - (0.0038 + 0.0006 * ((u + v) % 3)), 5),
        )
        for u, v in edges
    ]
    return VirtualQPU(
        backend_id="heron_12q_heavyhex",
        title="Heron-12Q 低串扰重六角超导芯片",
        modality="Superconducting Tunable-Coupler Heavy-Hex",
        native_gates=("rz", "sx", "x", "cx"),
        qubits=qubits,
        couplers=couplers,
        description="采用重六角低频谱拥挤拓扑与可调耦合器，双比特门错误率低至 ~0.4%，适合深度纠错与 SABRE 路由测试。",
    )


def _build_aria_10q_iontrap() -> VirtualQPU:
    """构建 10 比特全连接激光囚禁离子阱芯片."""
    qubits = []
    for i in range(10):
        ang = -math.pi / 2 + 2 * math.pi * i / 10.0
        qubits.append(
            QubitCalib(
                qubit_id=i,
                freq_ghz=12.6428,
                anharmonicity_mhz=-9999.0,  # 超精细能级天然二能级原子，无高能级泄漏
                t1_us=10_000_000.0,
                t2_us=1_000_000.0,
                error_1q=0.00015,
                readout_e01=0.003,
                readout_e10=0.003,
                gate_1q_ns=1500.0,
                pi_pulse_amp=0.08,
                x_pos=round(0.5 + 0.36 * math.cos(ang), 3),
                y_pos=round(0.5 + 0.36 * math.sin(ang), 3),
            )
        )
    couplers = [
        CouplerCalib(u=i, v=j, error_2q=0.0045, gate_2q_ns=8500.0, cx_fidelity=0.9955)
        for i in range(10)
        for j in range(i + 1, 10)
    ]
    return VirtualQPU(
        backend_id="aria_10q_iontrap",
        title="Aria-10Q 全连接离子阱处理器",
        modality="171Yb+ Trapped-Ion All-to-All",
        native_gates=("rz", "sx", "x", "cx"),
        qubits=qubits,
        couplers=couplers,
        description="声子集体振动模全连接耦合，任意两比特直接纠缠（零 SWAP 开销），相干时间长达秒级。",
    )


BACKEND_FLEET: Dict[str, VirtualQPU] = {
    "wukong_12q_grid": _build_wukong_12q_grid(),
    "heron_12q_heavyhex": _build_heron_12q_heavyhex(),
    "aria_10q_iontrap": _build_aria_10q_iontrap(),
}


def get_backend(backend_id: str = "wukong_12q_grid") -> VirtualQPU:
    if backend_id not in BACKEND_FLEET:
        raise KeyError(f"Unknown backend_id '{backend_id}'. Available: {list(BACKEND_FLEET.keys())}")
    return BACKEND_FLEET[backend_id]
