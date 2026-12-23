"""Dependency graph of a circuit: a gate depends on the gate before it on each of its qubits."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple

from ..statevector import GateOp, QuantumCircuit


@dataclass
class DAGNode:
    """One gate and its neighbours in the graph."""

    node_id: int
    op: GateOp
    qubits: Tuple[int, ...]
    predecessors: Set[int] = field(default_factory=set)
    successors: Set[int] = field(default_factory=set)


class CircuitDAG:
    """Directed acyclic graph of the gates of a circuit."""

    def __init__(self, num_qubits: int, name: str = "dag") -> None:
        self.num_qubits = num_qubits
        self.name = name
        self.nodes: Dict[int, DAGNode] = {}
        self._next_id = 0
        self._last_node_on_wire: Dict[int, int] = {}

    @classmethod
    def from_circuit(cls, circuit: QuantumCircuit) -> "CircuitDAG":
        dag = cls(circuit.num_qubits, name=circuit.name)
        for op in circuit.ops:
            dag.append_op(op)
        return dag

    def append_op(self, op: GateOp) -> int:
        nid = self._next_id
        self._next_id += 1
        qs = tuple(dict.fromkeys(list(op.controls) + list(op.targets)))
        node = DAGNode(node_id=nid, op=op, qubits=qs)
        for q in qs:
            prev = self._last_node_on_wire.get(q)
            if prev is not None and prev in self.nodes:
                node.predecessors.add(prev)
                self.nodes[prev].successors.add(nid)
            self._last_node_on_wire[q] = nid
        self.nodes[nid] = node
        return nid

    def topological_nodes(self) -> List[DAGNode]:
        """Gates in an order that respects every dependency (Kahn, smallest id first)."""
        in_deg = {nid: len(n.predecessors) for nid, n in self.nodes.items()}
        ready = sorted(nid for nid, deg in in_deg.items() if deg == 0)
        order: List[DAGNode] = []
        while ready:
            cur = ready.pop(0)
            node = self.nodes[cur]
            order.append(node)
            for nxt in sorted(node.successors):
                in_deg[nxt] -= 1
                if in_deg[nxt] == 0:
                    ready.append(nxt)
                    ready.sort()
        return order

    def parallel_layers(self) -> List[List[GateOp]]:
        """Gates grouped into layers that can run at the same time, each as early as possible."""
        in_deg = {nid: len(n.predecessors) for nid, n in self.nodes.items()}
        current = sorted(nid for nid, deg in in_deg.items() if deg == 0)
        layers: List[List[GateOp]] = []
        while current:
            layers.append([self.nodes[nid].op for nid in current])
            nxt_wave: List[int] = []
            for nid in current:
                for succ in self.nodes[nid].successors:
                    in_deg[succ] -= 1
                    if in_deg[succ] == 0:
                        nxt_wave.append(succ)
            current = sorted(nxt_wave)
        return layers

    def to_circuit(self) -> QuantumCircuit:
        qc = QuantumCircuit(self.num_qubits, name=self.name)
        qc.ops = [node.op for node in self.topological_nodes()]
        return qc

    def stats(self) -> Dict[str, int]:
        layers = self.parallel_layers()
        two_q = sum(1 for n in self.nodes.values() if len(n.qubits) >= 2)
        one_q = len(self.nodes) - two_q
        return {
            "total_gates": len(self.nodes),
            "single_qubit_gates": one_q,
            "two_qubit_gates": two_q,
            "dag_depth": len(layers),
        }
