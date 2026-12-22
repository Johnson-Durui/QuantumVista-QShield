"""
QuantumVista Domain Exceptions (统一领域异常体系)
"""

from __future__ import annotations


class QuantumVistaError(Exception):
    """QuantumVista 平台基础异常基类."""


class CircuitValidationError(QuantumVistaError):
    """量子线路结构、比特越界或门参数非法异常."""


class CompilationError(QuantumVistaError):
    """OpenQASM 编译、门分解或芯片耦合拓扑路由异常."""


class NonCliffordGateError(QuantumVistaError):
    """在稳定子 Tableau 模拟器中尝试执行非 Clifford 门时抛出."""


class SecurityInterceptError(QuantumVistaError):
    """量子密钥分发检测到窃听者 (QBER 超限或贝尔不等式违背不足) 时抛出."""


class JobExecutionError(QuantumVistaError):
    """量子运行时任务调度或执行失败异常."""
