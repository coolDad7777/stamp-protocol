"""
Simple binary Merkle tree for batching billing record hashes.

Leaves are SHA-256 hashes (hex strings, no 0x prefix).
Internal nodes hash left||right with an additional domain separator so
leaf hashes and internal hashes never collide (prevents second-preimage attacks).

Usage:
    tree = MerkleTree(["hash1", "hash2", "hash3"])
    root = tree.root          # "0x..."
    proof = tree.proof(0)     # list of {"sibling": "0x...", "direction": "right"}
    ok = MerkleTree.verify(root, leaf_hash, proof)
"""

import hashlib
from typing import Optional


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# Domain separators prevent length-extension / second-preimage on internal nodes
_LEAF_PREFIX = b"\x00"
_NODE_PREFIX = b"\x01"


def _leaf_hash(value: str) -> str:
    """Hash a leaf value with domain separator."""
    return _sha256(_LEAF_PREFIX + value.encode())


def _node_hash(left: str, right: str) -> str:
    """Hash two child hashes with domain separator."""
    return _sha256(_NODE_PREFIX + bytes.fromhex(left) + bytes.fromhex(right))


class MerkleTree:
    def __init__(self, leaf_values: list[str]):
        if not leaf_values:
            raise ValueError("Cannot build Merkle tree with zero leaves")

        self._leaves = [_leaf_hash(v) for v in leaf_values]
        self._tree: list[list[str]] = self._build(self._leaves)

    def _build(self, leaves: list[str]) -> list[list[str]]:
        """Build tree bottom-up.  layers[0] = leaves, layers[-1] = [root]."""
        layers = [list(leaves)]
        current = list(leaves)
        while len(current) > 1:
            next_layer = []
            for i in range(0, len(current), 2):
                left = current[i]
                # Duplicate last node if odd number of nodes
                right = current[i + 1] if i + 1 < len(current) else current[i]
                next_layer.append(_node_hash(left, right))
            layers.append(next_layer)
            current = next_layer
        return layers

    @property
    def root(self) -> str:
        """Return the Merkle root with 0x prefix."""
        return "0x" + self._tree[-1][0]

    def proof(self, leaf_index: int) -> list[dict]:
        """
        Return the Merkle proof for the leaf at leaf_index.

        Each step: {"sibling": "0xHEX", "direction": "left"|"right"}
        direction tells the verifier where the *sibling* sits relative to the
        node being proved (so the verifier knows the order when hashing).
        """
        proof_steps = []
        index = leaf_index
        for layer in self._tree[:-1]:  # All layers except root
            if index % 2 == 0:
                # We're the left child; sibling is to the right (or duplicate)
                sibling_index = index + 1 if index + 1 < len(layer) else index
                direction = "right"
            else:
                sibling_index = index - 1
                direction = "left"
            proof_steps.append({"sibling": "0x" + layer[sibling_index], "direction": direction})
            index //= 2
        return proof_steps

    @staticmethod
    def verify(root: str, leaf_value: str, proof_steps: list[dict]) -> bool:
        """
        Verify a leaf_value is included in the tree with the given root.

        root        - "0x"-prefixed hex Merkle root
        leaf_value  - the original value (not the hashed leaf)
        proof_steps - list returned by proof()
        """
        current = _leaf_hash(leaf_value)
        for step in proof_steps:
            sibling = step["sibling"].lstrip("0x") or step["sibling"][2:]
            # Strip 0x prefix properly
            sibling_hex = step["sibling"][2:] if step["sibling"].startswith("0x") else step["sibling"]
            if step["direction"] == "right":
                current = _node_hash(current, sibling_hex)
            else:
                current = _node_hash(sibling_hex, current)
        expected = root[2:] if root.startswith("0x") else root
        return current == expected

    @property
    def leaf_count(self) -> int:
        return len(self._leaves)

    def leaf_proof_pairs(self) -> list[tuple[str, list[dict]]]:
        """Return [(leaf_hash, proof), ...] for all leaves."""
        return [(self._leaves[i], self.proof(i)) for i in range(len(self._leaves))]
