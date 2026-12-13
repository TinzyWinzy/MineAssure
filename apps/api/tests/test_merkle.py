"""RFC 9162 Merkle tree proofs, checked exhaustively on small trees."""

import pytest

from app.merkle import (
    consistency_proof,
    inclusion_path,
    leaf_hash,
    merkle_tree_hash,
    node_hash,
    verify_consistency,
    verify_inclusion,
)


def entries(n: int) -> list[bytes]:
    return [f"audit-entry-{i}".encode() for i in range(n)]


def test_empty_tree_is_sha256_of_empty_string():
    import hashlib

    assert merkle_tree_hash([]) == hashlib.sha256(b"").digest()


def test_single_leaf_is_prefixed_hash():
    data = b"only"
    assert merkle_tree_hash([data]) == leaf_hash(data)
    assert leaf_hash(data) != node_hash(data, data)


@pytest.mark.parametrize("n", range(1, 65))
def test_every_inclusion_proof_verifies(n):
    leaves = entries(n)
    root = merkle_tree_hash(leaves)
    for index in range(n):
        path = inclusion_path(index, leaves)
        assert verify_inclusion(leaves[index], index, n, path, root)
        # A different leaf must not verify at that position.
        other = leaves[(index + 1) % n]
        if other != leaves[index]:
            assert not verify_inclusion(other, index, n, path, root)


@pytest.mark.parametrize("n", range(2, 34))
def test_every_consistency_proof_verifies(n):
    leaves = entries(n)
    second_root = merkle_tree_hash(leaves)
    for first in range(1, n):
        first_root = merkle_tree_hash(leaves[:first])
        proof = consistency_proof(first, leaves)
        assert verify_consistency(first, first_root, n, second_root, proof), (
            first,
            n,
        )


def test_consistency_rejects_a_changed_prefix():
    leaves = entries(16)
    proof = consistency_proof(7, leaves)
    tampered = leaves[:]
    tampered[3] = b"edited-entry"
    assert not verify_consistency(
        7, merkle_tree_hash(tampered[:7]), 16, merkle_tree_hash(leaves), proof
    )


def test_inclusion_rejects_a_tampered_path():
    leaves = entries(9)
    path = inclusion_path(4, leaves)
    root = merkle_tree_hash(leaves)
    path[0] = b"\x00" * 32
    assert not verify_inclusion(leaves[4], 4, 9, path, root)


def test_index_bounds_are_enforced():
    with pytest.raises(IndexError):
        inclusion_path(3, entries(3))
    assert not verify_inclusion(b"x", 3, 3, [], b"\x00" * 32)
