"""Unit tests for the binary Merkle tree (app/services/merkle.py)."""
import pytest
from app.services.merkle import MerkleTree, _leaf_hash, _node_hash


# ---------------------------------------------------------------------------
# Basic construction
# ---------------------------------------------------------------------------

class TestMerkleTreeConstruction:
    def test_single_leaf(self):
        tree = MerkleTree(["abc"])
        assert tree.root.startswith("0x")
        assert len(tree.root) == 66  # "0x" + 64 hex chars

    def test_two_leaves(self):
        tree = MerkleTree(["a", "b"])
        assert tree.root.startswith("0x")

    def test_eight_leaves_power_of_two(self):
        leaves = [str(i) for i in range(8)]
        tree = MerkleTree(leaves)
        assert tree.leaf_count == 8

    def test_odd_number_of_leaves(self):
        # Should not raise; last leaf is duplicated at each odd layer
        tree = MerkleTree(["a", "b", "c"])
        assert tree.root.startswith("0x")

    def test_empty_raises(self):
        with pytest.raises(ValueError):
            MerkleTree([])

    def test_different_inputs_produce_different_roots(self):
        t1 = MerkleTree(["x", "y"])
        t2 = MerkleTree(["x", "z"])
        assert t1.root != t2.root

    def test_same_inputs_produce_same_root(self):
        leaves = ["alpha", "beta", "gamma"]
        assert MerkleTree(leaves).root == MerkleTree(leaves).root

    def test_order_matters(self):
        t1 = MerkleTree(["a", "b"])
        t2 = MerkleTree(["b", "a"])
        assert t1.root != t2.root


# ---------------------------------------------------------------------------
# Proof generation
# ---------------------------------------------------------------------------

class TestMerkleProofGeneration:
    def test_proof_length_for_power_of_two(self):
        # 8 leaves → tree height = 3 → proof has 3 steps
        tree = MerkleTree([str(i) for i in range(8)])
        for i in range(8):
            assert len(tree.proof(i)) == 3

    def test_proof_contains_sibling_and_direction(self):
        tree = MerkleTree(["a", "b", "c", "d"])
        for step in tree.proof(0):
            assert "sibling" in step
            assert "direction" in step
            assert step["direction"] in ("left", "right")
            assert step["sibling"].startswith("0x")

    def test_first_leaf_sibling_is_to_right(self):
        tree = MerkleTree(["a", "b"])
        proof = tree.proof(0)
        assert proof[0]["direction"] == "right"

    def test_second_leaf_sibling_is_to_left(self):
        tree = MerkleTree(["a", "b"])
        proof = tree.proof(1)
        assert proof[0]["direction"] == "left"


# ---------------------------------------------------------------------------
# Proof verification
# ---------------------------------------------------------------------------

class TestMerkleProofVerification:
    @pytest.fixture
    def tree_4(self):
        return MerkleTree(["w", "x", "y", "z"])

    def test_all_leaves_verify(self, tree_4):
        for i, leaf in enumerate(["w", "x", "y", "z"]):
            proof = tree_4.proof(i)
            assert MerkleTree.verify(tree_4.root, leaf, proof) is True

    def test_wrong_leaf_fails(self, tree_4):
        proof = tree_4.proof(0)
        assert MerkleTree.verify(tree_4.root, "WRONG", proof) is False

    def test_wrong_root_fails(self, tree_4):
        proof = tree_4.proof(0)
        bad_root = "0x" + "ff" * 32
        assert MerkleTree.verify(bad_root, "w", proof) is False

    def test_tampered_proof_sibling_fails(self, tree_4):
        proof = tree_4.proof(0)
        # Corrupt the first sibling
        tampered = [{"sibling": "0x" + "aa" * 32, "direction": proof[0]["direction"]}] + proof[1:]
        assert MerkleTree.verify(tree_4.root, "w", tampered) is False

    def test_single_leaf_tree_verifies(self):
        tree = MerkleTree(["only"])
        assert MerkleTree.verify(tree.root, "only", tree.proof(0)) is True

    def test_large_batch_all_verify(self):
        leaves = [f"record_{i:04d}" for i in range(100)]
        tree = MerkleTree(leaves)
        for i, leaf in enumerate(leaves):
            assert MerkleTree.verify(tree.root, leaf, tree.proof(i)) is True

    def test_leaf_proof_pairs_helper(self):
        tree = MerkleTree(["a", "b", "c"])
        for leaf_hash, proof in tree.leaf_proof_pairs():
            # leaf_proof_pairs returns hashed leaves, so we can't use verify() directly
            # Just check structure
            assert isinstance(leaf_hash, str)
            assert isinstance(proof, list)


# ---------------------------------------------------------------------------
# Domain separation (security property)
# ---------------------------------------------------------------------------

class TestDomainSeparation:
    def test_leaf_and_node_hash_differ_for_same_input(self):
        """A leaf hash must never equal an internal node hash for the same data."""
        val = "same_data"
        leaf = _leaf_hash(val)
        # Build a two-leaf tree where both leaves are val; the root is a node hash
        tree = MerkleTree([val, val])
        root_hex = tree.root[2:]  # strip 0x
        assert leaf != root_hex

    def test_two_different_leaves_produce_different_leaf_hashes(self):
        assert _leaf_hash("foo") != _leaf_hash("bar")

    def test_node_hash_not_commutative(self):
        """Order matters: H(a,b) != H(b,a) in general."""
        a = "a" * 64
        b = "b" * 64
        assert _node_hash(a, b) != _node_hash(b, a)
