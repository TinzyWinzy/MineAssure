"""Append-only Merkle log (RFC 9162 section 2.1).

A hash chain proves that consecutive entries were not altered, but it
cannot prove that one specific entry is still present in a log of a
million entries without handing over the whole chain. A Merkle tree can.
An auditor who pins a signed tree head (size and root) can later check

* an inclusion proof: this audit event is leaf i of the pinned tree, and
* a consistency proof: the pinned tree is a prefix of the current one,

without seeing any other entry. Any insertion, deletion, reorder or edit
below the pinned size changes the root and fails verification.

Leaf and node hashing follow RFC 9162 exactly (0x00 prefix for leaves,
0x01 for interior nodes), so the algorithms can be checked against the
published CT construction. Entries must be delimited by the caller's
serialization; this module hashes opaque byte strings.
"""

from __future__ import annotations

import hashlib

EMPTY_ROOT = hashlib.sha256(b"").digest()


def leaf_hash(data: bytes) -> bytes:
    return hashlib.sha256(b"\x00" + data).digest()


def node_hash(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def _largest_power_of_two_less_than(n: int) -> int:
    return 1 << ((n - 1).bit_length() - 1)


def merkle_tree_hash(leaves: list[bytes]) -> bytes:
    """MTH(D[n]) over raw leaf data."""
    n = len(leaves)
    if n == 0:
        return EMPTY_ROOT
    if n == 1:
        return leaf_hash(leaves[0])
    k = _largest_power_of_two_less_than(n)
    return node_hash(merkle_tree_hash(leaves[:k]), merkle_tree_hash(leaves[k:]))


def inclusion_path(index: int, leaves: list[bytes]) -> list[bytes]:
    """PATH(m, D[n]) from RFC 9162 section 2.1.3.1, ordered leaf to root."""
    n = len(leaves)
    if not 0 <= index < n:
        raise IndexError("leaf index outside the tree")
    if n == 1:
        return []
    k = _largest_power_of_two_less_than(n)
    if index < k:
        return inclusion_path(index, leaves[:k]) + [merkle_tree_hash(leaves[k:])]
    return inclusion_path(index - k, leaves[k:]) + [merkle_tree_hash(leaves[:k])]


def verify_inclusion(
    data: bytes, index: int, tree_size: int, path: list[bytes], root: bytes
) -> bool:
    """The RFC 9162 section 2.1.3.2 verification algorithm."""
    if index < 0 or index >= tree_size:
        return False
    fn, sn, r = index, tree_size - 1, leaf_hash(data)
    for p in path:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            r = node_hash(p, r)
            if not fn & 1:
                while fn and not fn & 1:
                    fn >>= 1
                    sn >>= 1
        else:
            r = node_hash(r, p)
        fn >>= 1
        sn >>= 1
    return sn == 0 and r == root


def consistency_proof(first: int, leaves: list[bytes]) -> list[bytes]:
    """PROOF(m, D[n]) from RFC 9162 section 2.1.4.1."""
    if not 0 < first <= len(leaves):
        raise ValueError("first size outside the tree")
    return _subproof(first, leaves, True)


def _subproof(m: int, leaves: list[bytes], complete: bool) -> list[bytes]:
    n = len(leaves)
    if m == n:
        return [] if complete else [merkle_tree_hash(leaves)]
    k = _largest_power_of_two_less_than(n)
    if m <= k:
        return _subproof(m, leaves[:k], complete) + [merkle_tree_hash(leaves[k:])]
    return _subproof(m - k, leaves[k:], False) + [merkle_tree_hash(leaves[:k])]


def verify_consistency(
    first_size: int,
    first_root: bytes,
    second_size: int,
    second_root: bytes,
    proof: list[bytes],
) -> bool:
    """The RFC 9162 section 2.1.4.2 verification algorithm."""
    if first_size == second_size:
        return not proof and first_root == second_root
    if not 0 < first_size < second_size:
        return False
    if not proof:
        return False
    path = list(proof)
    if first_size & (first_size - 1) == 0:  # exact power of two
        path.insert(0, first_root)
    fn, sn = first_size - 1, second_size - 1
    while fn & 1:
        fn >>= 1
        sn >>= 1
    fr = sr = path[0]
    for c in path[1:]:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            fr = node_hash(c, fr)
            sr = node_hash(c, sr)
            if not fn & 1:
                while fn and not fn & 1:
                    fn >>= 1
                    sn >>= 1
        else:
            sr = node_hash(sr, c)
        fn >>= 1
        sn >>= 1
    return sn == 0 and fr == first_root and sr == second_root
