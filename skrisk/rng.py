"""Deterministic per-node random number streams.

The stream layout is versioned (``RNG_SCHEME_VERSION``) and stable across
model edits that do not touch the node itself: each stochastic node's seed is
derived from the model seed and the node name with domain-separated hashing,
independent of declaration order or other nodes. Observations are generated in
fixed-size stream blocks whose seeds depend only on the node stream and the
absolute block index, so results do not depend on requested simulation chunk
sizes or on how many observations are requested at a time.
"""

from __future__ import annotations

import hashlib
import numbers
from collections.abc import Mapping
from typing import Any

import numpy as np

from .exceptions import InvalidParameterError

__all__ = [
    "RNG_SCHEME_VERSION",
    "STREAM_BLOCK_SIZE",
    "node_rng",
    "node_seed_hex",
    "node_seed_sequence",
    "node_seed_words",
    "sample_distribution",
    "seed_fingerprint",
    "validate_seed",
]

RNG_SCHEME_VERSION = "1"
STREAM_BLOCK_SIZE = 1024
_HASH_DOMAIN = b"scikit-risk/rng"
_SEED_PREFIX = b"\x00seed\x00"
_NODE_PREFIX = b"\x00node\x00"
_BLOCK_PREFIX = b"\x00block\x00"


def _seed_material(seed: Any) -> bytes:
    if isinstance(seed, np.random.SeedSequence):
        state = seed.generate_state(8, dtype=np.uint32)
        return b"seedsequence:" + state.tobytes()
    if isinstance(seed, numbers.Integral) and not isinstance(seed, bool):
        return b"int:" + str(int(seed)).encode("ascii")
    if isinstance(seed, str):
        return b"str:" + seed.encode("utf-8")
    if isinstance(seed, (bytes, bytearray)):
        return b"bytes:" + bytes(seed)
    raise InvalidParameterError(
        "Unsupported seed type "
        f"{type(seed).__name__}; use an integer, string, bytes or "
        "numpy.random.SeedSequence."
    )


def validate_seed(seed: Any) -> None:
    """Validate that ``seed`` is a supported deterministic seed type.

    Parameters
    ----------
    seed : int, str, bytes or numpy.random.SeedSequence
        Seed value to validate.

    Raises
    ------
    InvalidParameterError
        If the seed type is unsupported.
    """
    _seed_material(seed)


def seed_fingerprint(seed: Any) -> str:
    """Return a stable hexadecimal fingerprint of the seed material."""
    digest = hashlib.blake2b(digest_size=16)
    digest.update(_HASH_DOMAIN)
    digest.update(_SEED_PREFIX)
    digest.update(_seed_material(seed))
    return digest.hexdigest()


def node_seed_words(seed: Any, node_name: str) -> list[int]:
    """Derive stable 32-bit seed words for a node from ``seed`` and its name.

    The derivation uses BLAKE2b with domain separation including the RNG scheme
    version. It does not depend on node declaration order or other nodes.

    Parameters
    ----------
    seed : int, str, bytes or numpy.random.SeedSequence
        Model seed.
    node_name : str
        Stable node identifier (typically the model node name).

    Returns
    -------
    list of int
        Eight unsigned 32-bit words suitable for a ``SeedSequence``.

    Raises
    ------
    InvalidParameterError
        If the seed or node name is invalid.
    """
    if not isinstance(node_name, str) or not node_name:
        raise InvalidParameterError(
            "Node name must be a non-empty string for stream derivation."
        )
    digest = hashlib.blake2b(digest_size=32)
    digest.update(_HASH_DOMAIN)
    digest.update(RNG_SCHEME_VERSION.encode("ascii"))
    digest.update(_SEED_PREFIX)
    digest.update(_seed_material(seed))
    digest.update(_NODE_PREFIX)
    digest.update(node_name.encode("utf-8"))
    raw = digest.digest()
    return [
        int.from_bytes(raw[offset : offset + 4], "little")
        for offset in range(0, len(raw), 4)
    ]


def node_seed_hex(seed: Any, node_name: str) -> str:
    """Return the derived node seed words as a hexadecimal string."""
    return "".join(f"{word:08x}" for word in node_seed_words(seed, node_name))


def node_seed_sequence(seed: Any, node_name: str) -> np.random.SeedSequence:
    """Return the ``SeedSequence`` for a node stream."""
    return np.random.SeedSequence(node_seed_words(seed, node_name))


def node_rng(
    seed: Any,
    node_name: str,
    *,
    block_index: int = 0,
) -> np.random.Generator:
    """Return the generator for a node's fixed-size stream block.

    Parameters
    ----------
    seed : int, str, bytes or numpy.random.SeedSequence
        Model seed.
    node_name : str
        Stable node identifier.
    block_index : int, default 0
        Absolute block index in the node stream (must be non-negative).

    Returns
    -------
    numpy.random.Generator
        Generator seeded deterministically for this node and block.
    """
    if (
        not isinstance(block_index, numbers.Integral)
        or isinstance(block_index, bool)
        or block_index < 0
    ):
        raise InvalidParameterError("block_index must be a non-negative integer.")
    words = node_seed_words(seed, node_name)
    digest = hashlib.blake2b(digest_size=32)
    digest.update(_HASH_DOMAIN)
    digest.update(RNG_SCHEME_VERSION.encode("ascii"))
    digest.update(_NODE_PREFIX)
    digest.update(node_name.encode("utf-8"))
    digest.update(b"\x00words\x00")
    for word in words:
        digest.update(word.to_bytes(4, "little"))
    digest.update(_BLOCK_PREFIX)
    digest.update(str(int(block_index)).encode("ascii"))
    raw = digest.digest()
    block_words = [
        int.from_bytes(raw[offset : offset + 4], "little")
        for offset in range(0, len(raw), 4)
    ]
    return np.random.default_rng(np.random.SeedSequence(block_words))


def sample_distribution(
    seed: Any,
    node_name: str,
    distribution: str,
    parameters: Mapping[str, Any],
    nsim: int,
    *,
    chunk_size: int | None = None,
) -> np.ndarray:
    """Sample a distribution node using fixed deterministic stream blocks.

    Each block is generated from its own block generator seeded from the node
    stream and absolute block index, and a full block is drawn before slicing.
    Consequently the returned array is a prefix-stable, chunk-size-independent
    sequence: requesting a different ``nsim`` or ``chunk_size`` does not change
    the first observations.

    Parameters
    ----------
    seed : int, str, bytes or numpy.random.SeedSequence
        Model seed.
    node_name : str
        Stable node identifier.
    distribution : str
        Name of a ``numpy.random.Generator`` distribution method.
    parameters : mapping of str to Any
        Distribution parameters (without ``size``).
    nsim : int
        Number of observations to return.
    chunk_size : int, optional
        Optional chunk-size hint validated for forward compatibility. Stream
        block generation ensures results are independent of this value.

    Returns
    -------
    numpy.ndarray
        Sampled values with length ``nsim``.
    """
    if not isinstance(nsim, numbers.Integral) or isinstance(nsim, bool) or nsim <= 0:
        raise InvalidParameterError("nsim must be a positive integer.")
    if chunk_size is not None and (
        not isinstance(chunk_size, numbers.Integral)
        or isinstance(chunk_size, bool)
        or chunk_size <= 0
    ):
        raise InvalidParameterError("chunk_size must be a positive integer.")
    pieces: list[np.ndarray] = []
    remaining = int(nsim)
    block_index = 0
    while remaining > 0:
        rng = node_rng(seed, node_name, block_index=block_index)
        block = getattr(rng, distribution)(
            size=STREAM_BLOCK_SIZE,
            **parameters,
        )
        take = min(STREAM_BLOCK_SIZE, remaining)
        pieces.append(block[:take])
        remaining -= take
        block_index += 1
    return np.concatenate(pieces)
