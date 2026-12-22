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
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from .exceptions import InvalidParameterError

__all__ = [
    "RNG_SCHEME_VERSION",
    "STREAM_BLOCK_SIZE",
    "DistributionStream",
    "RowRNGStream",
    "correlation_rng",
    "correlation_seed_words",
    "node_rng",
    "node_seed_hex",
    "node_seed_sequence",
    "node_seed_words",
    "observation_rng",
    "sample_distribution",
    "sampling_rng",
    "sampling_seed_words",
    "seed_fingerprint",
    "validate_seed",
]

RNG_SCHEME_VERSION = "1"
STREAM_BLOCK_SIZE = 1024
_HASH_DOMAIN = b"scikit-risk/rng"
_SEED_PREFIX = b"\x00seed\x00"
_NODE_PREFIX = b"\x00node\x00"
_BLOCK_PREFIX = b"\x00block\x00"
_ROW_PREFIX = b"\x00row\x00"
_CORRELATION_PREFIX = b"\x00correlation\x00"
_SAMPLING_PREFIX = b"\x00sampling\x00"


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


def correlation_seed_words(seed: Any, node_names: Sequence[str]) -> list[int]:
    """Derive stable 32-bit seed words for a correlated-node group stream.

    The joint stream identity depends on the model seed and the ordered tuple
    of correlated node names, with domain separation from independent node,
    block and row-wise streams. Adding or editing unrelated nodes therefore
    does not change the joint stream.
    """
    if isinstance(node_names, str) or not isinstance(node_names, Sequence):
        raise InvalidParameterError(
            "node_names must be a sequence of non-empty node names."
        )
    names = tuple(node_names)
    if len(names) < 2 or not all(isinstance(name, str) and name for name in names):
        raise InvalidParameterError(
            "correlation streams require at least two non-empty node names."
        )
    digest = hashlib.blake2b(digest_size=32)
    digest.update(_HASH_DOMAIN)
    digest.update(RNG_SCHEME_VERSION.encode("ascii"))
    digest.update(_SEED_PREFIX)
    digest.update(_seed_material(seed))
    digest.update(_CORRELATION_PREFIX)
    digest.update(len(names).to_bytes(4, "little"))
    for name in names:
        encoded = name.encode("utf-8")
        digest.update(len(encoded).to_bytes(4, "little"))
        digest.update(encoded)
    raw = digest.digest()
    return [
        int.from_bytes(raw[offset : offset + 4], "little")
        for offset in range(0, len(raw), 4)
    ]


def correlation_rng(
    seed: Any,
    node_names: Sequence[str],
    *,
    block_index: int = 0,
) -> np.random.Generator:
    """Return the deterministic generator for one correlation group block."""
    if (
        not isinstance(block_index, numbers.Integral)
        or isinstance(block_index, bool)
        or block_index < 0
    ):
        raise InvalidParameterError("block_index must be a non-negative integer.")
    words = correlation_seed_words(seed, node_names)
    digest = hashlib.blake2b(digest_size=32)
    digest.update(_HASH_DOMAIN)
    digest.update(RNG_SCHEME_VERSION.encode("ascii"))
    digest.update(_CORRELATION_PREFIX)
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


def sampling_seed_words(
    seed: Any,
    method: str,
    identifier: str = "",
) -> list[int]:
    """Derive stable 32-bit seed words for a sampling strategy stream.

    The stream identity is domain-separated from independent distribution,
    correlation-group and row-wise streams. ``identifier`` optionally scopes
    the stream to a particular group or purpose so different sampling plans
    never share random material.
    """
    validate_seed(seed)
    if not isinstance(method, str) or not method:
        raise InvalidParameterError(
            "Sampling method must be a non-empty string for stream derivation."
        )
    if not isinstance(identifier, str):
        raise InvalidParameterError("Sampling stream identifier must be a string.")
    digest = hashlib.blake2b(digest_size=32)
    digest.update(_HASH_DOMAIN)
    digest.update(RNG_SCHEME_VERSION.encode("ascii"))
    digest.update(_SEED_PREFIX)
    digest.update(_seed_material(seed))
    digest.update(_SAMPLING_PREFIX)
    method_bytes = method.encode("utf-8")
    digest.update(len(method_bytes).to_bytes(4, "little"))
    digest.update(method_bytes)
    identifier_bytes = identifier.encode("utf-8")
    digest.update(len(identifier_bytes).to_bytes(4, "little"))
    digest.update(identifier_bytes)
    raw = digest.digest()
    return [
        int.from_bytes(raw[offset : offset + 4], "little")
        for offset in range(0, len(raw), 4)
    ]


def sampling_rng(
    seed: Any,
    method: str,
    identifier: str = "",
) -> np.random.Generator:
    """Return a deterministic generator for a sampling strategy stream.

    The generator is reproducible for a fixed seed, method and identifier and
    independent of unrelated model nodes or other sampling streams.
    """
    words = sampling_seed_words(seed, method, identifier)
    return np.random.default_rng(np.random.SeedSequence(words))


class DistributionStream:
    """Sequential reader of fixed deterministic stream blocks for one node.

    The stream caches only the current block, so requesting arbitrary
    ``[start, stop)`` slices produces values identical to reading the whole
    stream while keeping working memory bounded by the block and slice size.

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
    block_size : int, default STREAM_BLOCK_SIZE
        Number of observations per deterministic stream block.
    """

    def __init__(
        self,
        seed: Any,
        node_name: str,
        distribution: str,
        parameters: Mapping[str, Any],
        *,
        block_size: int = STREAM_BLOCK_SIZE,
    ) -> None:
        if (
            not isinstance(block_size, numbers.Integral)
            or isinstance(block_size, bool)
            or block_size <= 0
        ):
            raise InvalidParameterError("block_size must be a positive integer.")
        self.seed = seed
        self.node_name = node_name
        self.distribution = distribution
        self.parameters = dict(parameters)
        self.block_size = int(block_size)
        self._cached_index: int | None = None
        self._cached_block: np.ndarray | None = None

    def _block(self, block_index: int) -> np.ndarray:
        if self._cached_index != block_index:
            rng = node_rng(self.seed, self.node_name, block_index=block_index)
            if isinstance(self.distribution, str):
                block = getattr(rng, self.distribution)(
                    size=self.block_size,
                    **self.parameters,
                )
            else:
                block = self.distribution.sample(rng, self.block_size)
            self._cached_block = np.asarray(block)
            self._cached_index = block_index
        return self._cached_block

    def sample(self, start: int, stop: int) -> np.ndarray:
        """Sample observations for absolute indices ``[start, stop)``.

        Parameters
        ----------
        start : int
            Inclusive start index (non-negative).
        stop : int
            Exclusive stop index (>= ``start``).

        Returns
        -------
        numpy.ndarray
            One-dimensional array of length ``stop - start``.
        """
        if (
            not isinstance(start, numbers.Integral)
            or isinstance(start, bool)
            or not isinstance(stop, numbers.Integral)
            or isinstance(stop, bool)
            or start < 0
            or stop < start
        ):
            raise InvalidParameterError(
                "sample() requires integer indices with 0 <= start <= stop."
            )
        start = int(start)
        stop = int(stop)
        if start == stop:
            return np.empty(0, dtype=float)
        pieces: list[np.ndarray] = []
        position = start
        while position < stop:
            block_index = position // self.block_size
            offset = position % self.block_size
            block = self._block(block_index)
            take = min(self.block_size - offset, stop - position)
            pieces.append(block[offset : offset + take])
            position += take
        if len(pieces) == 1:
            return np.array(pieces[0], copy=True)
        return np.concatenate(pieces)


def _rng_from_node_words(
    words: list[int],
    prefix: bytes,
    index: int,
) -> np.random.Generator:
    digest = hashlib.blake2b(digest_size=32)
    digest.update(_HASH_DOMAIN)
    digest.update(RNG_SCHEME_VERSION.encode("ascii"))
    digest.update(b"\x00words\x00")
    for word in words:
        digest.update(word.to_bytes(4, "little"))
    digest.update(prefix)
    digest.update(str(int(index)).encode("ascii"))
    raw = digest.digest()
    derived_words = [
        int.from_bytes(raw[offset : offset + 4], "little")
        for offset in range(0, len(raw), 4)
    ]
    return np.random.default_rng(np.random.SeedSequence(derived_words))


class RowRNGStream:
    """Deterministic per-observation RNG generator for a row-wise node.

    Each observation index receives an independent generator derived from the
    node stream and the absolute observation index, so row-wise stochastic
    callables remain reproducible across runs, chunk sizes and simulation
    lengths without sharing mutable RNG state.

    Parameters
    ----------
    seed : int, str, bytes or numpy.random.SeedSequence
        Model seed.
    node_name : str
        Stable node identifier.
    """

    def __init__(self, seed: Any, node_name: str) -> None:
        self.node_name = node_name
        self._words = node_seed_words(seed, node_name)

    def rng(self, observation_index: int) -> np.random.Generator:
        """Return the deterministic generator for ``observation_index``."""
        if (
            not isinstance(observation_index, numbers.Integral)
            or isinstance(observation_index, bool)
            or observation_index < 0
        ):
            raise InvalidParameterError(
                "observation_index must be a non-negative integer."
            )
        return _rng_from_node_words(
            self._words,
            _ROW_PREFIX,
            int(observation_index),
        )


def observation_rng(
    seed: Any,
    node_name: str,
    observation_index: int,
) -> np.random.Generator:
    """Return a deterministic per-observation generator for a node.

    Parameters
    ----------
    seed : int, str, bytes or numpy.random.SeedSequence
        Model seed.
    node_name : str
        Stable node identifier.
    observation_index : int
        Zero-based absolute observation index.

    Returns
    -------
    numpy.random.Generator
        Generator for the requested node observation.
    """
    return RowRNGStream(seed, node_name).rng(observation_index)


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
    return DistributionStream(seed, node_name, distribution, parameters).sample(
        0,
        int(nsim),
    )
