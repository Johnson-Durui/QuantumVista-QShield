"""Script trees shared by Taproot (BIP-341) and Pay-to-Merkle-Root (BIP-360).

A tree is a leaf {"id", "script" (hex), "leafVersion"} or a list of two subtrees,
the format of the official BIP test vectors.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .. import crypto

TAPSCRIPT_LEAF_VERSION = 0xC0


@dataclass
class Leaf:
    id: int
    script: bytes
    leaf_version: int
    leaf_hash: bytes = b""
    path: list[bytes] = field(default_factory=list)  # sibling hashes from the leaf up to the root


def _walk(node: Any, leaves: list[Leaf], depth: int) -> bytes:
    if depth > 128:
        raise ValueError("script tree deeper than 128 levels")
    if isinstance(node, dict):
        script, version = node.get("script"), node.get("leafVersion", TAPSCRIPT_LEAF_VERSION)
        number = node.get("id", len(leaves))
        if not isinstance(script, str):
            raise ValueError('a leaf needs "script", the script as hexadecimal text')
        if type(version) is not int or type(number) is not int:
            raise ValueError('"leafVersion" and "id" of a leaf are whole numbers')
        if version & 1 or not 0 <= version <= 0xFE:
            raise ValueError(f"invalid leaf version {version:#x}")
        leaf = Leaf(number, bytes.fromhex(script), version)
        leaf.leaf_hash = crypto.tapleaf_hash(version, leaf.script)
        leaves.append(leaf)
        return leaf.leaf_hash
    if isinstance(node, list) and len(node) == 2:
        first = len(leaves)
        left = _walk(node[0], leaves, depth + 1)
        middle = len(leaves)
        right = _walk(node[1], leaves, depth + 1)
        for leaf in leaves[first:middle]:
            leaf.path.append(right)
        for leaf in leaves[middle:]:
            leaf.path.append(left)
        return crypto.tapbranch_hash(left, right)
    raise ValueError("a script tree node is a leaf object or a list of two nodes")


def build(tree: Any) -> tuple[bytes, list[Leaf]]:
    """Returns (Merkle root, leaves sorted by id, each with its hash and Merkle path)."""
    if tree is None:
        raise ValueError("a script tree is required")
    leaves: list[Leaf] = []
    root = _walk(tree, leaves, 0)
    return root, sorted(leaves, key=lambda lf: lf.id)
