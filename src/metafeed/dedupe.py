"""Near-duplicate detection: word 2-shingles, MinHash signatures, LSH candidates, Jaccard confirmation."""

from __future__ import annotations

import numpy as np
from datasketch import MinHash, MinHashLSH

from metafeed.text import tokens

NUM_PERM = 128
SCHEME = "affine32"  # datasketch>=2 requires an explicit scheme for stored hash values
SIGNATURE_CHARS = 1500


SHINGLE_K = (
    2  # 2-word shingles: calibrated on Persian rewrites (same story ~0.65, other stories 0.0)
)


def shingles(words: list[str], k: int = SHINGLE_K) -> set[str]:
    if len(words) < k:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def make_minhash(title: str, text: str) -> MinHash:
    words = tokens(f"{title} {text[:SIGNATURE_CHARS]}")
    mh = MinHash(num_perm=NUM_PERM, scheme=SCHEME)
    for shingle in shingles(words):
        mh.update(shingle.encode("utf-8"))
    return mh


def to_list(mh: MinHash) -> list[int]:
    return [int(x) for x in mh.hashvalues]


def from_list(values: list[int]) -> MinHash:
    return MinHash(num_perm=NUM_PERM, hashvalues=np.array(values, dtype=np.uint64), scheme=SCHEME)


def assign_clusters(
    new: list[tuple[str, MinHash]],
    existing: list[tuple[str, str, MinHash]],
    threshold: float,
) -> dict[str, str]:
    """Map each new item id to a cluster id.

    `existing` holds (item_id, cluster_id, signature) for items already clustered. An item joins
    the cluster of its most similar existing or earlier-in-batch item when Jaccard >= threshold;
    otherwise it starts a new cluster named after itself. Deterministic for the same input order.
    """
    lsh = MinHashLSH(threshold=threshold, num_perm=NUM_PERM)
    known: dict[str, tuple[str, MinHash]] = {}
    for item_id_, cluster_id, mh in existing:
        lsh.insert(item_id_, mh)
        known[item_id_] = (cluster_id, mh)

    result: dict[str, str] = {}
    for item_id_, mh in new:
        best_cluster, best_score = None, 0.0
        for candidate in lsh.query(mh):
            cluster_id, other = known[candidate]
            score = mh.jaccard(other)
            if score >= threshold and score > best_score:
                best_cluster, best_score = cluster_id, score
        cluster_id = best_cluster or item_id_
        result[item_id_] = cluster_id
        lsh.insert(item_id_, mh)
        known[item_id_] = (cluster_id, mh)
    return result
