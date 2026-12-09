"""
示例 04：量子制药与物流优化 —— VQE 氢分子解离势能曲线 & QAOA 网络最大割
运行: python examples/04_vqe_and_qaoa_industry.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from quantumvista import run_qaoa_maxcut, run_vqe_h2


def main() -> None:
    print("1. VQE 求解 H2 氢分子解离势能曲线 (STO-3G 从头算哈密顿量 + 参数平移梯度):")
    print("   核间距 R (A) | Hartree-Fock (Ha) |  VQE 基态 (Ha)   | 精确 FCI (Ha)    | 化学精度达标")
    print("   " + "-" * 78)
    for r in (0.40, 0.60, 0.74, 1.00, 1.40, 2.00):
        res = run_vqe_h2(bond_length_angstrom=r)
        print(
            f"      {r:5.2f}     |    {res['hartree_fock_energy']:10.6f}     |  {res['vqe_ground_energy']:11.6f}   "
            f"|  {res['exact_fci_energy']:11.6f}   |    {res['chemical_accuracy_achieved']}"
        )

    print("\n2. QAOA 求解 5 节点物流枢纽最大割网络划分:")
    edges = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 0), (0, 2)]
    qaoa = run_qaoa_maxcut(num_nodes=5, edges=edges, layers=2, grid_resolution=12)
    print(f"   经典全局最大割边数: {qaoa['exact_max_cut']} (最优比特串: {qaoa['optimal_bitstrings'][:3]})")
    print(f"   2-Layer QAOA 期望割: {qaoa['qaoa_expected_cut']:.3f} (近似比 = {qaoa['approximation_ratio']:.2%})")
    print(f"   量子采样最高概率划分方案: |{qaoa['most_probable_partition']}>")


if __name__ == "__main__":
    main()
