"""Run manifests, result checksums and deterministic replay verification.

Every simulation run records provenance on its :class:`SimulationResult`
(model identity, input hashes, runtime environment, command line and
timestamps). :meth:`SimulationResult.run_manifest` turns that provenance into
a versioned JSON-ready manifest with deterministic per-node and overall result
checksums, and :func:`write_run_manifest` persists it alongside outputs.

A manifest can be replayed with :func:`replay_manifest`,
:meth:`Model.replay` or the ``skrisk replay`` CLI. Replay verifies the model
identity and recomputes the recorded checksums so identical environments
reproduce the exact result and mismatches produce structured diagnostics.
"""

from __future__ import annotations

import copy
import hashlib
import importlib
import importlib.metadata
import json
import math
import numbers
import os
import platform
import re
import struct
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from .exceptions import (
    InvalidParameterError,
    ReplayMismatchError,
    SerializationError,
)

__all__ = [
    "ENVIRONMENT_SNAPSHOT_FORMAT",
    "MANIFEST_FORMAT_VERSION",
    "MANIFEST_KIND",
    "RESULT_CHECKSUM_ALGORITHM",
    "RESULT_CHECKSUM_FORMAT",
    "SCENARIO_MANIFEST_KIND",
    "ReplayVerification",
    "build_run_manifest",
    "environment_snapshot",
    "load_run_manifest",
    "manifest_json",
    "model_provenance",
    "node_checksums",
    "replay_manifest",
    "result_checksum",
    "result_checksum_details",
    "sanitize_command",
    "sanitize_manifest_data",
    "scenario_result_checksum",
    "verify_replay",
    "verify_result_against_manifest",
    "write_run_manifest",
]

MANIFEST_FORMAT_VERSION = 1
MANIFEST_KIND = "skrisk.run-manifest"
SCENARIO_MANIFEST_KIND = "skrisk.scenario-manifest"
RESULT_CHECKSUM_FORMAT = "skrisk-result-v1"
RESULT_CHECKSUM_ALGORITHM = "sha256"
ENVIRONMENT_SNAPSHOT_FORMAT = "skrisk-environment-v1"

_CORE_PACKAGES: tuple[tuple[str, str], ...] = (
    ("scikit-risk", "skrisk"),
    ("numpy", "numpy"),
    ("scipy", "scipy"),
    ("pandas", "pandas"),
    ("networkx", "networkx"),
    ("jsonschema", "jsonschema"),
    ("PyYAML", "yaml"),
    ("matplotlib", "matplotlib"),
)
_OPTIONAL_PACKAGES: tuple[tuple[str, str], ...] = (
    ("seaborn", "seaborn"),
    ("SnakeMD", "snakemd"),
)

_SECRET_KEY_TOKENS = (
    "password",
    "passwd",
    "secret",
    "token",
    "apikey",
    "accesskey",
    "privatekey",
    "authorization",
    "credential",
    "clientsecret",
    "pwd",
)
_URL_CREDENTIAL_RE = re.compile(r"(?i)([a-z][a-z0-9+.-]*://)([^/@\s]+)@")
_INLINE_SECRET_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|authorization)"
    r"(\s*[=:]\s*)([^\s,;]+)"
)
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")
_LOCKFILE_HASH_CACHE: dict[tuple[str, int, int], str] = {}


# ---------------------------------------------------------------------------
# General JSON/path/sanitization helpers


def _utc_now() -> str:
    """Return the current UTC timestamp in ISO-8601 ``Z`` form."""
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def _json_safe(value: Any) -> Any:
    """Convert NumPy and binary values to JSON-friendly Python objects."""
    if isinstance(value, np.generic):
        return _json_safe(value.item())
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    if isinstance(value, np.random.SeedSequence):
        return {
            "entropy": _json_safe(value.entropy),
            "spawn_key": _json_safe(list(value.spawn_key)),
            "pool_size": value.pool_size,
        }
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.ndarray):
        return _json_safe(value.tolist())
    return value


def _strict_json_value(value: Any) -> Any:
    """Recursively enforce strict JSON values (no NaN/Infinity, str keys)."""
    value = _json_safe(value)
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, numbers.Integral) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, numbers.Real) and not isinstance(value, bool):
        number = float(value)
        if math.isnan(number):
            return "NaN"
        if math.isinf(number):
            return "Infinity" if number > 0 else "-Infinity"
        return number
    if isinstance(value, Mapping):
        return {str(key): _strict_json_value(item) for key, item in value.items()}
    if isinstance(value, (set, frozenset)):
        return [
            _strict_json_value(item)
            for item in sorted(value, key=lambda item: _safe_repr(item))
        ]
    if isinstance(value, (list, tuple)):
        return [_strict_json_value(item) for item in value]
    if isinstance(value, (datetime,)):
        return value.isoformat()
    if hasattr(value, "isoformat") and callable(value.isoformat):
        try:
            return value.isoformat()
        except Exception:
            pass
    if isinstance(value, os.PathLike):
        return os.fspath(value)
    return _safe_repr(value)


def _canonical_json(value: Any) -> str:
    """Return compact key-sorted strict JSON text for ``value``."""
    return json.dumps(
        _strict_json_value(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def _hash_payload(value: Any) -> str:
    """Return a SHA-256 hex digest of a canonical JSON payload."""
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _safe_repr(value: Any) -> str:
    try:
        return repr(value)
    except Exception:  # pragma: no cover - defensive
        return f"<{type(value).__name__}>"


def _sanitize_path(
    path: Any,
    base_directory: str | os.PathLike[str] | None = None,
) -> str | None:
    """Return a relative path when practical, otherwise only the file name."""
    if path is None:
        return None
    raw = os.fspath(path)
    if not raw:
        return None
    candidate = Path(raw).expanduser()
    base = Path(os.getcwd() if base_directory is None else base_directory).expanduser()
    try:
        resolved = candidate.resolve(strict=False)
        base_resolved = base.resolve(strict=False)
    except OSError:
        return candidate.name or None
    try:
        relative = resolved.relative_to(base_resolved)
    except ValueError:
        try:
            raw_relative = os.path.relpath(resolved, base_resolved)
        except ValueError:
            return resolved.name or None
        rel_parts = Path(raw_relative).parts
        parent_hops = 0
        for part in rel_parts:
            if part == "..":
                parent_hops += 1
            else:
                break
        if parent_hops > 2:
            return resolved.name or None
        return Path(raw_relative).as_posix()
    text = relative.as_posix()
    return text or "."


def _is_secret_key(key: Any) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", str(key).lower())
    if not normalized:
        return False
    if normalized in {"auth", "pwd"}:
        return True
    return any(token in normalized for token in _SECRET_KEY_TOKENS)


def _redact_string(value: str) -> str:
    value = _URL_CREDENTIAL_RE.sub(r"\1[REDACTED]@", value)
    return _INLINE_SECRET_RE.sub(r"\1\2[REDACTED]", value)


def sanitize_manifest_data(value: Any) -> Any:
    """Redact secret-looking keys and inline credentials from freeform data."""
    if isinstance(value, Mapping):
        sanitized: dict[str, Any] = {}
        for key, item in value.items():
            key_text = str(key)
            if _is_secret_key(key_text):
                sanitized[key_text] = "[REDACTED]"
            else:
                sanitized[key_text] = sanitize_manifest_data(item)
        return sanitized
    if isinstance(value, (list, tuple)):
        return [sanitize_manifest_data(item) for item in value]
    if isinstance(value, str):
        return _redact_string(value)
    return value


_sanitize_user_data = sanitize_manifest_data


def _sanitize_argument_value(
    token: str,
    base_directory: str | os.PathLike[str] | None,
) -> str:
    if token.startswith("-"):
        return token
    if _WINDOWS_DRIVE_RE.match(token) or token.startswith(("/", "~")):
        sanitized = _sanitize_path(token, base_directory)
        return sanitized if sanitized is not None else token
    return _redact_string(token)


def sanitize_command(
    argv: Sequence[str] | None = None,
    *,
    base_directory: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """Return a JSON-friendly, secret-redacted command description.

    Secret-bearing flags (for example ``--token``, ``--password`` or
    ``--api-key=...``) have their values replaced with ``[REDACTED]``.
    Absolute paths outside the working directory are reduced to file names,
    and paths under the working directory are recorded as relative paths.
    """
    raw = [str(item) for item in (sys.argv if argv is None else argv)]
    if not raw:
        return {"name": None, "arguments": [], "argv": []}
    name = Path(raw[0].replace("\\", "/")).name or raw[0]
    arguments: list[str] = []
    redact_next = False
    for token in raw[1:]:
        if redact_next:
            arguments.append("[REDACTED]")
            redact_next = False
            continue
        if token.startswith("-") and "=" in token:
            flag, _, value = token.partition("=")
            if _is_secret_key(flag.lstrip("-")):
                arguments.append(f"{flag}=[REDACTED]")
            else:
                arguments.append(
                    f"{flag}={_sanitize_argument_value(value, base_directory)}"
                )
            continue
        if token.startswith("-") and _is_secret_key(token.lstrip("-")):
            arguments.append(token)
            redact_next = True
            continue
        arguments.append(_sanitize_argument_value(token, base_directory))
    return {
        "name": name,
        "arguments": arguments,
        "argv": [name, *arguments],
    }


# ---------------------------------------------------------------------------
# Environment snapshot


def _package_version(distribution: str, module: str) -> str | None:
    try:
        return importlib.metadata.version(distribution)
    except Exception:
        pass
    try:
        imported = importlib.import_module(module)
    except Exception:
        return None
    version = getattr(imported, "__version__", None)
    return str(version) if version is not None else None


@lru_cache(maxsize=1)
def _static_environment() -> dict[str, Any]:
    python_info = {
        "implementation": platform.python_implementation(),
        "version": platform.python_version(),
        "full_version": sys.version.split()[0],
        "version_info": list(sys.version_info[:3]),
        "executable_name": Path(sys.executable).name,
    }
    platform_info = {
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
        "platform": platform.platform(),
    }
    packages: dict[str, str | None] = {}
    for distribution, module in _CORE_PACKAGES:
        packages[distribution] = _package_version(distribution, module)
    for distribution, module in _OPTIONAL_PACKAGES:
        version = _package_version(distribution, module)
        if version is not None:
            packages[distribution] = version
    return {
        "format": ENVIRONMENT_SNAPSHOT_FORMAT,
        "python": python_info,
        "platform": platform_info,
        "packages": dict(sorted(packages.items())),
    }


def _hash_file(path: Path) -> str:
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    cached = _LOCKFILE_HASH_CACHE.get(key)
    if cached is not None:
        return cached
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    value = digest.hexdigest()
    _LOCKFILE_HASH_CACHE[key] = value
    return value


def _find_lockfile(
    search_paths: Sequence[Path],
    base_directory: Path,
) -> Path | None:
    checked: set[Path] = set()
    candidates: list[Path] = []
    for start in [*search_paths, base_directory]:
        try:
            path = start.expanduser()
            if path.is_file():
                path = path.parent
            path = path.resolve(strict=False)
        except OSError:
            continue
        candidates.append(path)
        candidates.extend(path.parents)
    for directory in candidates:
        if directory in checked:
            continue
        checked.add(directory)
        lockfile = directory / "uv.lock"
        if lockfile.is_file():
            return lockfile
    return None


def environment_snapshot(
    *,
    base_directory: str | os.PathLike[str] | None = None,
    lockfile_path: str | os.PathLike[str] | None = None,
    search_paths: Sequence[str | os.PathLike[str]] = (),
) -> dict[str, Any]:
    """Return a portable environment snapshot for reproducibility manifests.

    The snapshot contains the Python implementation/version, platform details,
    versions of core and installed optional packages, and the SHA-256 digest
    of the nearest ``uv.lock`` (or an explicitly supplied lockfile). It never
    reads or records environment variables, so secrets are not exported.
    """
    base = Path(os.getcwd() if base_directory is None else base_directory).expanduser()
    snapshot = copy.deepcopy(_static_environment())
    lockfile: Path | None = None
    if lockfile_path is not None:
        candidate = Path(lockfile_path).expanduser()
        if candidate.is_file():
            lockfile = candidate
    else:
        search = [Path(item).expanduser() for item in search_paths]
        lockfile = _find_lockfile(search, base)
    lock_info: dict[str, Any] = {
        "present": False,
        "path": None,
        "algorithm": RESULT_CHECKSUM_ALGORITHM,
        "hash": None,
    }
    if lockfile is not None:
        try:
            lock_info = {
                "present": True,
                "path": _sanitize_path(lockfile, base),
                "algorithm": RESULT_CHECKSUM_ALGORITHM,
                "hash": _hash_file(lockfile),
            }
        except OSError:
            pass
    snapshot["lockfile"] = lock_info
    snapshot["uv_lock_hash"] = lock_info.get("hash")
    snapshot["python_version"] = snapshot["python"]["version"]
    snapshot["platform_string"] = snapshot["platform"]["platform"]
    return snapshot


# ---------------------------------------------------------------------------
# Model identity / input hashes


def _callable_descriptor(value: Any) -> dict[str, Any]:
    func = getattr(value, "__func__", value)
    descriptor: dict[str, Any] = {
        "module": getattr(func, "__module__", None),
        "qualname": getattr(
            func,
            "__qualname__",
            getattr(func, "__name__", type(func).__qualname__),
        ),
    }
    code = getattr(func, "__code__", None)
    if code is not None:
        descriptor["code"] = code.co_code.hex()
        descriptor["consts"] = [_constant_descriptor(item) for item in code.co_consts]
        descriptor["names"] = list(code.co_names)
        descriptor["varnames"] = list(code.co_varnames)
        descriptor["freevars"] = list(code.co_freevars)
        descriptor["cellvars"] = list(code.co_cellvars)
        descriptor["argcount"] = code.co_argcount
        descriptor["kwonlyargcount"] = code.co_kwonlyargcount
    defaults = getattr(func, "__defaults__", None)
    if defaults:
        descriptor["defaults"] = [_runtime_encode(item) for item in defaults]
    closure = getattr(func, "__closure__", None)
    if closure:
        closure_values = []
        for cell in closure:
            try:
                closure_values.append(_constant_descriptor(cell.cell_contents))
            except ValueError:
                closure_values.append("<empty>")
        descriptor["closure"] = closure_values
    return descriptor


def _constant_descriptor(value: Any) -> Any:
    code_type = type((lambda: None).__code__)
    if isinstance(value, code_type):
        return {
            "code": value.co_code.hex(),
            "consts": [_constant_descriptor(item) for item in value.co_consts],
            "names": list(value.co_names),
            "varnames": list(value.co_varnames),
            "freevars": list(value.co_freevars),
        }
    return _runtime_encode(value)


def _runtime_encode(value: Any) -> Any:
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, numbers.Integral) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, numbers.Real) and not isinstance(value, bool):
        number = float(value)
        if math.isfinite(number):
            return number
        return {"__float__": repr(number)}
    if isinstance(value, (bytes, bytearray)):
        return {"__bytes__": bytes(value).hex()}
    if isinstance(value, np.generic):
        return _runtime_encode(value.item())
    if isinstance(value, np.ndarray):
        return {
            "__ndarray__": {
                "dtype": value.dtype.str,
                "shape": list(value.shape),
                "values": _runtime_encode(value.tolist()),
            }
        }
    if isinstance(value, Mapping):
        return {str(key): _runtime_encode(value[key]) for key in sorted(value, key=str)}
    if isinstance(value, (list, tuple)):
        return [_runtime_encode(item) for item in value]
    if callable(value):
        return {"__callable__": _callable_descriptor(value)}
    if hasattr(value, "to_dict") and callable(value.to_dict):
        try:
            return {
                "__object__": f"{type(value).__module__}.{type(value).__qualname__}",
                "data": _runtime_encode(value.to_dict()),
            }
        except Exception:
            pass
    if hasattr(value, "__dict__"):
        return {
            "__object__": f"{type(value).__module__}.{type(value).__qualname__}",
            "data": _runtime_encode(vars(value)),
        }
    return {
        "__object__": f"{type(value).__module__}.{type(value).__qualname__}",
        "repr": _safe_repr(value),
    }


def _runtime_model_dict(model: Any) -> dict[str, Any]:
    nodes: dict[str, Any] = {}
    for name in sorted(getattr(model, "_nodes", {}), key=str):
        spec = model._nodes[name]
        entry: dict[str, Any] = {
            "node_type": spec.node_type,
            "description": spec.description,
            "rowwise": bool(spec.rowwise),
        }
        incoming = spec.incoming_nodes
        if isinstance(incoming, Mapping):
            entry["incoming"] = {
                str(key): str(value) for key, value in sorted(incoming.items(), key=str)
            }
        elif incoming is not None:
            entry["incoming"] = [str(item) for item in incoming]
        if spec.node_type == "input":
            entry["value"] = _runtime_encode(spec.value)
        elif spec.node_type == "distribution":
            distribution = spec.distribution
            if hasattr(distribution, "to_dict"):
                entry["distribution"] = _runtime_encode(distribution.to_dict())
            else:
                entry["distribution"] = _runtime_encode(distribution)
            entry["parameters"] = _runtime_encode(spec.parameters)
        elif spec.expression_source is not None:
            entry["expression"] = spec.expression_source
        else:
            if spec.operation_name is not None:
                entry["operation"] = spec.operation_name
            else:
                entry["operation"] = _runtime_encode(spec.operation)
        nodes[str(name)] = entry
    correlations = []
    for node_names, matrix in getattr(model, "_correlations", []) or []:
        correlations.append(
            {
                "nodes": [str(item) for item in node_names],
                "matrix": _runtime_encode(np.asarray(matrix, dtype=float).tolist()),
            }
        )
    sampler = getattr(model, "sampler", None)
    sampling = (
        sampler.to_dict()
        if sampler is not None and hasattr(sampler, "to_dict")
        else _runtime_encode(getattr(model, "sampling", None))
    )
    return {
        "format_version": getattr(model, "format_version", None),
        "metadata": _runtime_encode(getattr(model, "metadata", {})),
        "seed": _runtime_encode(getattr(model, "seed", None)),
        "nsim": _runtime_encode(getattr(model, "nsim", None)),
        "sampling": sampling,
        "workers": _runtime_encode(getattr(model, "workers", None)),
        "declared_scenarios": _runtime_encode(
            getattr(model, "declared_scenarios", {}) or {}
        ),
        "report": _runtime_encode(getattr(model, "report_settings", {}) or {}),
        "nodes": nodes,
        "correlations": correlations,
    }


def model_provenance(
    model: Any,
    *,
    base_directory: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """Return manifest model identity for ``model``.

    Portable models are hashed with the canonical model hash. Models that
    contain unregistered Python callables (which cannot be represented in the
    portable YAML schema) receive a deterministic runtime fingerprint so that
    every simulated run can still emit a manifest. ``hash_kind`` distinguishes
    the two cases.
    """
    from .schema import MODEL_FORMAT_VERSION, model_hash

    digest: str | None = None
    hash_kind = "canonical"
    portable = True
    try:
        digest = model_hash(model)
    except Exception:
        portable = False
        hash_kind = "runtime"
        try:
            digest = _hash_payload(_runtime_model_dict(model))
        except Exception:  # pragma: no cover - defensive
            digest = _hash_payload(
                {
                    "module": type(model).__module__,
                    "qualname": type(model).__qualname__,
                    "metadata": _runtime_encode(getattr(model, "metadata", {})),
                    "seed": _runtime_encode(getattr(model, "seed", None)),
                    "nsim": _runtime_encode(getattr(model, "nsim", None)),
                }
            )
    source_path = getattr(model, "_source_path", None)
    return {
        "hash": digest,
        "hash_algorithm": RESULT_CHECKSUM_ALGORITHM,
        "hash_kind": hash_kind,
        "schema_version": int(getattr(model, "format_version", MODEL_FORMAT_VERSION)),
        "format_version": int(getattr(model, "format_version", MODEL_FORMAT_VERSION)),
        "portable": portable,
        "path": _sanitize_path(source_path, base_directory),
    }


def _distribution_payload(spec: Any) -> Any:
    distribution = spec.distribution
    if hasattr(distribution, "to_dict") and callable(distribution.to_dict):
        try:
            return distribution.to_dict()
        except Exception:
            pass
    return {
        "type": _json_safe(distribution),
        "parameters": _json_safe(spec.parameters or {}),
    }


def _input_data_provenance(
    model: Any,
    *,
    explicit_samples: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    hashes: dict[str, str] = {}
    for name, spec in getattr(model, "_nodes", {}).items():
        if spec.node_type == "input":
            hashes[str(name)] = _hash_payload(_json_safe(spec.value))
        elif spec.node_type == "distribution":
            hashes[str(name)] = _hash_payload(_distribution_payload(spec))
    result: dict[str, Any] = {
        "algorithm": RESULT_CHECKSUM_ALGORITHM,
        "hashes": hashes,
        "files": {},
    }
    if explicit_samples:
        samples: dict[str, Any] = {}
        for name in sorted(explicit_samples, key=str):
            value = explicit_samples[name]
            samples[str(name)] = {
                "checksum": _digest_value(value),
                "summary": _value_summary(value),
            }
        result["explicit_samples"] = samples
    return result


# ---------------------------------------------------------------------------
# Result checksums


def _update_length_prefixed(hasher: "hashlib._Hash", payload: bytes) -> None:
    hasher.update(len(payload).to_bytes(8, "big"))
    hasher.update(payload)


def _update_tag(hasher: "hashlib._Hash", tag: str) -> None:
    hasher.update(tag.encode("ascii"))
    hasher.update(b"\x00")


def _update_value_digest(hasher: "hashlib._Hash", value: Any) -> None:
    if isinstance(value, np.ndarray):
        _update_tag(hasher, "array")
        dtype = value.dtype
        hasher.update(f"{dtype.kind}:{dtype.itemsize}".encode("ascii"))
        hasher.update(len(value.shape).to_bytes(4, "big"))
        for dimension in value.shape:
            hasher.update(int(dimension).to_bytes(8, "big"))
        if dtype.kind == "O":
            for item in value.flat:
                _update_value_digest(hasher, item)
        elif dtype.kind in "biufc":
            array = np.ascontiguousarray(value)
            if array.dtype.byteorder == ">" or (
                array.dtype.byteorder == "=" and sys.byteorder == "big"
            ):
                array = array.astype(array.dtype.newbyteorder("<"))
            _update_length_prefixed(hasher, array.tobytes(order="C"))
        elif dtype.kind in "SU":
            for item in value.flat:
                _update_value_digest(hasher, item.item())
        else:
            for item in value.flat:
                _update_value_digest(hasher, item)
        return
    if isinstance(value, np.generic):
        _update_tag(hasher, "numpy")
        _update_value_digest(hasher, value.item())
        return
    if value is None:
        _update_tag(hasher, "null")
        return
    if isinstance(value, bool):
        _update_tag(hasher, "bool")
        hasher.update(b"1" if value else b"0")
        return
    if isinstance(value, numbers.Integral):
        _update_tag(hasher, "int")
        hasher.update(str(int(value)).encode("ascii"))
        return
    if isinstance(value, numbers.Real):
        number = float(value)
        if math.isnan(number):
            _update_tag(hasher, "float-nan")
        elif math.isinf(number):
            _update_tag(hasher, "float-inf" if number > 0 else "float-ninf")
        else:
            _update_tag(hasher, "float")
            hasher.update(struct.pack("<d", number))
        return
    if isinstance(value, numbers.Complex):
        _update_tag(hasher, "complex")
        hasher.update(struct.pack("<dd", float(value.real), float(value.imag)))
        return
    if isinstance(value, str):
        _update_tag(hasher, "str")
        _update_length_prefixed(hasher, value.encode("utf-8"))
        return
    if isinstance(value, (bytes, bytearray)):
        _update_tag(hasher, "bytes")
        _update_length_prefixed(hasher, bytes(value))
        return
    if isinstance(value, Mapping):
        _update_tag(hasher, "dict")
        items = [(str(key), value[key]) for key in sorted(value, key=str)]
        hasher.update(len(items).to_bytes(8, "big"))
        for key, item in items:
            _update_length_prefixed(hasher, key.encode("utf-8"))
            _update_value_digest(hasher, item)
        return
    if isinstance(value, (list, tuple)):
        _update_tag(hasher, "tuple" if isinstance(value, tuple) else "list")
        hasher.update(len(value).to_bytes(8, "big"))
        for item in value:
            _update_value_digest(hasher, item)
        return
    if hasattr(value, "__dict__"):
        _update_tag(hasher, "object")
        _update_length_prefixed(
            hasher,
            f"{type(value).__module__}.{type(value).__qualname__}".encode("utf-8"),
        )
        _update_value_digest(hasher, vars(value))
        return
    _update_tag(hasher, "object-repr")
    _update_length_prefixed(
        hasher,
        f"{type(value).__module__}.{type(value).__qualname__}".encode("utf-8"),
    )
    _update_length_prefixed(hasher, _safe_repr(value).encode("utf-8"))


def _digest_value(value: Any) -> str:
    hasher = hashlib.sha256()
    _update_value_digest(hasher, value)
    return hasher.hexdigest()


def _iter_result_items(result: Any) -> list[tuple[str, Any]]:
    if isinstance(result, Mapping):
        return [(str(name), result[name]) for name in result]
    keys = getattr(result, "keys", None)
    if callable(keys):
        return [(str(name), result[name]) for name in keys()]
    raise TypeError(
        "Result checksum expects a SimulationResult or mapping of node values."
    )


def node_checksums(result: Any) -> dict[str, str]:
    """Return deterministic SHA-256 checksums for every result node value."""
    items = _iter_result_items(result)
    return {
        name: _digest_value(value)
        for name, value in sorted(items, key=lambda item: item[0])
    }


def _overall_result_checksum(checksums: Mapping[str, str]) -> str:
    hasher = hashlib.sha256()
    hasher.update(RESULT_CHECKSUM_FORMAT.encode("ascii"))
    hasher.update(b"\x00")
    for name in sorted(checksums):
        _update_length_prefixed(hasher, name.encode("utf-8"))
        _update_length_prefixed(hasher, checksums[name].encode("ascii"))
    return hasher.hexdigest()


def result_checksum(result: Any) -> str:
    """Return the overall deterministic SHA-256 checksum of a result."""
    return _overall_result_checksum(node_checksums(result))


def _value_summary(value: Any) -> dict[str, Any]:
    if isinstance(value, np.ndarray):
        return {
            "kind": "array",
            "dtype": str(value.dtype),
            "shape": list(value.shape),
        }
    if isinstance(value, np.generic):
        return {"kind": "scalar", "dtype": str(value.dtype), "shape": []}
    return {
        "kind": "scalar",
        "dtype": type(value).__name__,
        "shape": [],
    }


def result_checksum_details(result: Any) -> dict[str, Any]:
    """Return structured result checksums for manifest and verification use."""
    items = _iter_result_items(result)
    nodes = {
        name: _digest_value(value)
        for name, value in sorted(items, key=lambda item: item[0])
    }
    overlap = getattr(result, "output_names", None)
    if overlap is None:
        output_names = [name for name, _ in items]
    else:
        output_names = [str(name) for name in overlap]
    outputs = {name: nodes[name] for name in output_names if name in nodes}
    return {
        "algorithm": RESULT_CHECKSUM_ALGORITHM,
        "format": RESULT_CHECKSUM_FORMAT,
        "overall": _overall_result_checksum(nodes),
        "nodes": nodes,
        "outputs": outputs,
    }


def scenario_result_checksum(
    run_manifests: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Return a deterministic aggregate checksum over scenario run manifests."""
    run_checksums: dict[str, str | None] = {}
    for name in sorted(run_manifests):
        manifest = run_manifests[name]
        checksums = (
            manifest.get("result", {}).get("checksums", {})
            if isinstance(manifest, Mapping)
            else {}
        )
        run_checksums[str(name)] = (
            checksums.get("overall")
            if isinstance(checksums, Mapping)
            else manifest.get("result_checksum")
        )
    hasher = hashlib.sha256()
    hasher.update(SCENARIO_MANIFEST_KIND.encode("ascii"))
    hasher.update(b"\x00")
    for name, checksum in run_checksums.items():
        _update_length_prefixed(hasher, name.encode("utf-8"))
        _update_length_prefixed(hasher, str(checksum or "").encode("ascii"))
    return {
        "algorithm": RESULT_CHECKSUM_ALGORITHM,
        "format": "skrisk-scenario-result-v1",
        "overall": hasher.hexdigest(),
        "runs": run_checksums,
    }


# ---------------------------------------------------------------------------
# Provenance and manifest construction


def build_run_provenance(
    model: Any,
    *,
    run_config: Mapping[str, Any] | None = None,
    started_at: str | None = None,
    completed_at: str | None = None,
    distribution_samples: Mapping[str, Any] | None = None,
    base_directory: str | os.PathLike[str] | None = None,
    argv: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Capture JSON-ready provenance for a simulation run."""
    started = started_at or _utc_now()
    completed = completed_at or _utc_now()
    try:
        start_dt = datetime.fromisoformat(started.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(completed.replace("Z", "+00:00"))
        duration = max(0.0, (end_dt - start_dt).total_seconds())
    except ValueError:
        duration = None
    source_path = getattr(model, "_source_path", None)
    search_paths = [Path(source_path)] if source_path is not None else []
    model_info = model_provenance(model, base_directory=base_directory)
    environment = environment_snapshot(
        base_directory=base_directory,
        search_paths=search_paths,
    )
    input_data = _input_data_provenance(
        model,
        explicit_samples=distribution_samples,
    )
    command = sanitize_command(argv, base_directory=base_directory)
    seed_fingerprint: str | None = None
    seed = None
    if isinstance(run_config, Mapping):
        seed = run_config.get("seed")
    if seed is not None:
        try:
            from .rng import seed_fingerprint as _seed_fingerprint

            seed_fingerprint = _seed_fingerprint(seed)
        except Exception:
            seed_fingerprint = None
    return {
        "model": model_info,
        "environment": environment,
        "input_data": input_data,
        "command": command,
        "timestamps": {
            "started_at": started,
            "completed_at": completed,
            "duration_seconds": duration,
        },
        "seed_fingerprint": seed_fingerprint,
        "seed_encoding": _encode_seed(seed) if seed is not None else None,
    }


def _encode_seed(seed: Any) -> dict[str, Any]:
    """Encode a supported seed with an explicit type for replay."""
    if isinstance(seed, np.random.SeedSequence):
        return {
            "type": "seed_sequence",
            "entropy": _json_safe(seed.entropy),
            "spawn_key": list(seed.spawn_key),
            "pool_size": seed.pool_size,
        }
    if isinstance(seed, (bytes, bytearray)):
        return {"type": "bytes", "value": bytes(seed).hex()}
    if isinstance(seed, bool):
        return {"type": "invalid", "value": _json_safe(seed)}
    if isinstance(seed, numbers.Integral):
        return {"type": "int", "value": int(seed)}
    if isinstance(seed, str):
        return {"type": "str", "value": seed}
    return {"type": type(seed).__name__, "value": _json_safe(seed)}


def _decode_seed(manifest: Mapping[str, Any]) -> Any:
    """Decode a manifest seed, including bytes/SeedSequence provenance."""
    top_level = manifest.get("seed")
    spec = manifest.get("seed_encoding")
    if isinstance(spec, Mapping):
        seed_type = spec.get("type")
        if seed_type == "int":
            if isinstance(top_level, numbers.Integral) and not isinstance(
                top_level, bool
            ):
                return int(top_level)
            return int(spec["value"])
        if seed_type == "str":
            if isinstance(top_level, str):
                return top_level
            return str(spec["value"])
        if seed_type == "bytes":
            raw_hex = str(spec["value"])
            if isinstance(top_level, str) and top_level != raw_hex:
                try:
                    return bytes.fromhex(top_level)
                except ValueError:
                    return top_level
            return bytes.fromhex(raw_hex)
        if seed_type == "seed_sequence":
            return np.random.SeedSequence(
                spec.get("entropy"),
                spawn_key=tuple(spec.get("spawn_key") or ()),
                pool_size=int(spec.get("pool_size", 4)),
            )
        return spec.get("value")
    return top_level


def _chunking_section(run_config: Mapping[str, Any]) -> dict[str, Any]:
    keys = (
        "chunk_size",
        "requested_chunk_size",
        "chunk_count",
        "memory_limit_bytes",
        "workers",
        "effective_workers",
        "parallel_execution",
        "worker_start_method",
        "parallel_fallback",
    )
    return {
        key: _strict_json_value(run_config.get(key))
        for key in keys
        if key in run_config
    }


def build_run_manifest(
    result: Any,
    *,
    base_directory: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """Build a versioned, JSON-ready run manifest for ``result``.

    Existing legacy manifest fields (seed, nsim, sampling, run_config,
    outputs, metadata, correlation diagnostics and scenario) remain available
    alongside the structured provenance, environment, input-data, command,
    timestamp and checksum sections.
    """
    provenance_raw = getattr(result, "provenance", None) or {}
    provenance = copy.deepcopy(dict(provenance_raw)) if provenance_raw else {}
    model_info = provenance.get("model")
    if not isinstance(model_info, Mapping):
        model_info = {
            "hash": None,
            "hash_algorithm": RESULT_CHECKSUM_ALGORITHM,
            "hash_kind": "unavailable",
            "schema_version": None,
            "format_version": None,
            "portable": False,
            "path": None,
        }
    else:
        model_info = dict(model_info)
    source_model_path = getattr(result, "_source_model_path", None)
    if source_model_path is not None and base_directory is not None:
        model_info["path"] = _sanitize_path(source_model_path, base_directory)
    environment = provenance.get("environment")
    if not isinstance(environment, Mapping):
        environment = environment_snapshot(base_directory=base_directory)
    else:
        environment = dict(environment)
    input_data = provenance.get("input_data")
    if not isinstance(input_data, Mapping):
        input_data = {
            "algorithm": RESULT_CHECKSUM_ALGORITHM,
            "hashes": {},
            "files": {},
        }
    else:
        input_data = copy.deepcopy(dict(input_data))
    command = provenance.get("command")
    if not isinstance(command, Mapping):
        command = sanitize_command(base_directory=base_directory)
    else:
        command = {
            "name": command.get("name"),
            "arguments": list(command.get("arguments") or []),
            "argv": list(command.get("argv") or []),
        }
    timestamps_raw = provenance.get("timestamps")
    timestamps = (
        copy.deepcopy(dict(timestamps_raw))
        if isinstance(timestamps_raw, Mapping)
        else {}
    )
    timestamps.setdefault("started_at", None)
    timestamps.setdefault("completed_at", None)
    timestamps.setdefault("duration_seconds", None)
    created_at = (
        timestamps.get("manifest_created_at")
        or timestamps.get("completed_at")
        or _utc_now()
    )
    timestamps["manifest_created_at"] = created_at

    metadata = _strict_json_value(_sanitize_user_data(_json_safe(result.metadata)))
    run_config_raw = _json_safe(copy.deepcopy(result.run_config))
    if isinstance(run_config_raw, dict) and "scenario" in run_config_raw:
        run_config_raw["scenario"] = _sanitize_user_data(run_config_raw["scenario"])
    run_config = _strict_json_value(run_config_raw)
    scenario = result.run_config.get("scenario") or result.metadata.get("scenario")
    scenario_safe = (
        _strict_json_value(_sanitize_user_data(_json_safe(copy.deepcopy(scenario))))
        if scenario is not None
        else None
    )
    checksums = result_checksum_details(result)
    seed_safe = _strict_json_value(_json_safe(result.seed))
    seed_fingerprint = provenance.get("seed_fingerprint")
    if seed_fingerprint is None and result.seed is not None:
        try:
            from .rng import seed_fingerprint as _seed_fingerprint

            seed_fingerprint = _seed_fingerprint(result.seed)
        except Exception:
            seed_fingerprint = None
    samplings = _strict_json_value(_json_safe(copy.deepcopy(result.sampling_config)))
    manifest: dict[str, Any] = {
        "manifest_version": MANIFEST_FORMAT_VERSION,
        "kind": MANIFEST_KIND,
        "created_at": created_at,
        "model": _strict_json_value(model_info),
        "model_hash": model_info.get("hash"),
        "model_format_version": model_info.get("format_version"),
        "schema_version": model_info.get("schema_version"),
        "seed": seed_safe,
        "seed_encoding": _strict_json_value(
            provenance.get("seed_encoding") or _encode_seed(result.seed)
        ),
        "seed_fingerprint": seed_fingerprint,
        "nsim": result.nsim,
        "rng_scheme_version": result.rng_scheme_version,
        "sampling_method": result.sampling_method,
        "sampler": result.sampling_method,
        "sampling": samplings,
        "chunking": _chunking_section(result.run_config),
        "run_config": run_config,
        "environment": _strict_json_value(environment),
        "uv_lock_hash": (
            environment.get("lockfile", {}).get("hash")
            if isinstance(environment.get("lockfile"), Mapping)
            else None
        ),
        "python_version": (
            environment.get("python", {}).get("version")
            if isinstance(environment.get("python"), Mapping)
            else None
        ),
        "packages": _strict_json_value(environment.get("packages", {})),
        "input_data": _strict_json_value(input_data),
        "input_data_hashes": _strict_json_value(input_data.get("hashes", {})),
        "input_hashes": _strict_json_value(input_data.get("hashes", {})),
        "command": _strict_json_value(command),
        "arguments": list(command.get("arguments") or []),
        "timestamps": _strict_json_value(timestamps),
        "result": {
            "outputs": list(result.output_names),
            "nodes": [str(name) for name in result.keys()],
            "metadata": metadata,
            "checksums": checksums,
        },
        "result_checksum": checksums["overall"],
        "result_checksums": checksums,
        "outputs": list(result.output_names),
        "metadata": metadata,
    }
    if result.correlation_diagnostics:
        manifest["correlation_diagnostics"] = _strict_json_value(
            _json_safe(copy.deepcopy(result.correlation_diagnostics))
        )
    if scenario_safe is not None:
        manifest["scenario"] = scenario_safe
    return _strict_json_value(manifest)


def _manifest_object(
    source: Any,
    *,
    base_directory: str | os.PathLike[str] | None = None,
) -> Any:
    if isinstance(source, Mapping):
        return source
    method = getattr(source, "run_manifest", None)
    if callable(method):
        try:
            return method(base_directory=base_directory)
        except TypeError:
            return method()
    method = getattr(source, "to_manifest", None)
    if callable(method):
        try:
            return method(base_directory=base_directory)
        except TypeError:
            return method()
    return source


def manifest_json(
    source: Any,
    *,
    indent: int | None = 2,
    base_directory: str | os.PathLike[str] | None = None,
) -> str:
    """Serialize a SimulationResult manifest or manifest mapping to JSON."""
    manifest = _manifest_object(source, base_directory=base_directory)
    return (
        json.dumps(
            _strict_json_value(manifest),
            indent=indent,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )


def write_run_manifest(
    source: Any,
    path: str | os.PathLike[str],
    *,
    indent: int | None = 2,
) -> Path:
    """Write a run manifest as JSON and return the written path."""
    target = Path(path).expanduser()
    manifest = _manifest_object(source, base_directory=target.parent)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        manifest_json(manifest, indent=indent),
        encoding="utf-8",
    )
    return target


def load_run_manifest(source: Any) -> dict[str, Any]:
    """Load and validate the envelope of a JSON run manifest.

    ``source`` may be a path, a text stream, JSON text or an existing mapping.
    The returned mapping is a deep copy.
    """
    if isinstance(source, Mapping):
        manifest = copy.deepcopy(dict(source))
    elif hasattr(source, "read"):
        try:
            text = source.read()
            if isinstance(text, bytes):
                text = text.decode("utf-8")
            manifest = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SerializationError(f"Invalid run manifest JSON: {exc}") from exc
    elif isinstance(source, (str, os.PathLike)):
        raw = os.fspath(source)
        candidate = Path(raw).expanduser()
        try:
            is_file = candidate.is_file()
        except OSError:
            is_file = False
        if is_file:
            try:
                manifest = json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise SerializationError(
                    f"Cannot read run manifest {raw!r}: {exc}"
                ) from exc
        elif raw.lstrip().startswith(("{", "[")):
            try:
                manifest = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise SerializationError(f"Invalid run manifest JSON: {exc}") from exc
        else:
            raise SerializationError(f"Run manifest file not found: {raw!r}.")
    else:
        raise TypeError(
            "Run manifest source must be a path, stream, JSON text or mapping."
        )
    if not isinstance(manifest, Mapping):
        raise SerializationError("Run manifest JSON must be an object.")
    version = manifest.get("manifest_version")
    if isinstance(version, bool) or not isinstance(version, int):
        raise SerializationError("Run manifest is missing an integer manifest_version.")
    if version != MANIFEST_FORMAT_VERSION:
        raise SerializationError(
            f"Unsupported run manifest version {version}; "
            f"expected {MANIFEST_FORMAT_VERSION}."
        )
    return copy.deepcopy(dict(manifest))


# ---------------------------------------------------------------------------
# Verification and replay


@dataclass(frozen=True)
class ReplayVerification:
    """Structured result of comparing a replay against a run manifest."""

    manifest_version: int | None
    verified: bool
    model_hash_expected: str | None = None
    model_hash_actual: str | None = None
    model_hash_matches: bool | None = None
    result_checksum_expected: str | None = None
    result_checksum_actual: str | None = None
    result_checksum_matches: bool | None = None
    expected_nodes: tuple[str, ...] = ()
    actual_nodes: tuple[str, ...] = ()
    missing_nodes: tuple[str, ...] = ()
    unexpected_nodes: tuple[str, ...] = ()
    mismatched_nodes: tuple[str, ...] = ()
    node_checksums_expected: Mapping[str, str] = field(default_factory=dict)
    node_checksums_actual: Mapping[str, str] = field(default_factory=dict)
    environment_matches: bool | None = None
    environment_differences: tuple[dict[str, Any], ...] = ()
    strict_environment: bool = False
    mismatches: tuple[dict[str, Any], ...] = ()
    warnings: tuple[str, ...] = ()
    replayed_at: str | None = None
    replay_duration_seconds: float | None = None

    @property
    def ok(self) -> bool:
        """Whether verification passed."""
        return self.verified

    @property
    def matches(self) -> bool:
        """Alias for :attr:`verified`."""
        return self.verified

    def to_dict(self) -> dict[str, Any]:
        """Return a strict JSON-friendly verification report."""
        return _strict_json_value(
            {
                "manifest_version": self.manifest_version,
                "verified": self.verified,
                "model_hash_expected": self.model_hash_expected,
                "model_hash_actual": self.model_hash_actual,
                "model_hash_matches": self.model_hash_matches,
                "result_checksum_expected": self.result_checksum_expected,
                "result_checksum_actual": self.result_checksum_actual,
                "result_checksum_matches": self.result_checksum_matches,
                "expected_nodes": list(self.expected_nodes),
                "actual_nodes": list(self.actual_nodes),
                "missing_nodes": list(self.missing_nodes),
                "unexpected_nodes": list(self.unexpected_nodes),
                "mismatched_nodes": list(self.mismatched_nodes),
                "node_checksums_expected": dict(self.node_checksums_expected),
                "node_checksums_actual": dict(self.node_checksums_actual),
                "environment_matches": self.environment_matches,
                "environment_differences": list(self.environment_differences),
                "strict_environment": self.strict_environment,
                "mismatches": list(self.mismatches),
                "warnings": list(self.warnings),
                "replayed_at": self.replayed_at,
                "replay_duration_seconds": self.replay_duration_seconds,
            }
        )

    def summary(self) -> str:
        """Return a human-readable single-paragraph verification summary."""
        if self.verified:
            return (
                "Replay verified: result checksum matches "
                f"{self.result_checksum_actual}."
            )
        messages: list[str] = []
        for mismatch in self.mismatches:
            message = mismatch.get("message")
            if message:
                messages.append(str(message))
        if not messages:
            messages.append("replay verification failed.")
        return "Replay verification failed: " + " ".join(messages)

    def __bool__(self) -> bool:
        return self.verified


def _iter_paths(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, Mapping):
        flattened: dict[str, Any] = {}
        for key in sorted(value, key=str):
            path = f"{prefix}.{key}" if prefix else str(key)
            flattened.update(_iter_paths(value[key], path))
        return flattened
    return {prefix: value}


def _environment_differences(
    expected: Any,
    actual: Mapping[str, Any],
) -> list[dict[str, Any]]:
    if not isinstance(expected, Mapping) or not expected:
        return []
    expected_flat = _iter_paths(expected)
    actual_flat = _iter_paths(actual)
    differences: list[dict[str, Any]] = []
    for path in sorted(set(expected_flat) | set(actual_flat)):
        if expected_flat.get(path) != actual_flat.get(path):
            differences.append(
                {
                    "path": f"environment.{path}",
                    "expected": expected_flat.get(path),
                    "actual": actual_flat.get(path),
                }
            )
    return differences


def _expected_checksums(
    manifest: Mapping[str, Any],
) -> tuple[str | None, Mapping[str, str]]:
    result_section = manifest.get("result")
    checksums = None
    if isinstance(result_section, Mapping):
        checksums = result_section.get("checksums")
    if not isinstance(checksums, Mapping):
        checksums = manifest.get("result_checksums")
    overall = None
    if isinstance(checksums, Mapping) and checksums.get("overall") is not None:
        overall = checksums.get("overall")
    if overall is None:
        alias = manifest.get("result_checksums")
        if isinstance(alias, Mapping):
            overall = alias.get("overall")
    if overall is None:
        overall = manifest.get("result_checksum")
    nodes: Mapping[str, str] = {}
    if isinstance(checksums, Mapping):
        raw_nodes = checksums.get("nodes")
        if isinstance(raw_nodes, Mapping):
            nodes = {str(key): str(value) for key, value in raw_nodes.items()}
    return (str(overall) if overall is not None else None, nodes)


def _manifest_checksum_conflicts(
    manifest: Mapping[str, Any],
) -> list[dict[str, Any]]:
    overall_values: dict[str, Any] = {}
    result_section = manifest.get("result")
    if isinstance(result_section, Mapping):
        checksums = result_section.get("checksums")
        if isinstance(checksums, Mapping) and checksums.get("overall") is not None:
            overall_values["result.checksums.overall"] = checksums["overall"]
    alias = manifest.get("result_checksums")
    if isinstance(alias, Mapping) and alias.get("overall") is not None:
        overall_values["result_checksums.overall"] = alias["overall"]
    if manifest.get("result_checksum") is not None:
        overall_values["result_checksum"] = manifest["result_checksum"]
    conflicts: list[dict[str, Any]] = []
    if len({str(value) for value in overall_values.values()}) > 1:
        conflicts.append(
            {
                "kind": "manifest_checksum_conflict",
                "values": overall_values,
                "message": (
                    "Manifest contains inconsistent result checksum fields: "
                    + ", ".join(
                        f"{path}={value!r}" for path, value in overall_values.items()
                    )
                    + "."
                ),
            }
        )
    node_maps: dict[str, Any] = {}
    if isinstance(result_section, Mapping):
        checksums = result_section.get("checksums")
        if isinstance(checksums, Mapping) and isinstance(
            checksums.get("nodes"), Mapping
        ):
            node_maps["result.checksums.nodes"] = checksums["nodes"]
    if isinstance(alias, Mapping) and isinstance(alias.get("nodes"), Mapping):
        node_maps["result_checksums.nodes"] = alias["nodes"]
    if len(node_maps) > 1:
        serialized = {
            path: _canonical_json(mapping) for path, mapping in node_maps.items()
        }
        if len(set(serialized.values())) > 1:
            conflicts.append(
                {
                    "kind": "manifest_node_checksum_conflict",
                    "values": serialized,
                    "message": (
                        "Manifest contains inconsistent per-node checksum maps "
                        "under result.checksums.nodes and result_checksums.nodes."
                    ),
                }
            )
    return conflicts


def verify_result_against_manifest(
    manifest: Mapping[str, Any],
    result: Any,
    *,
    model: Any = None,
    strict_environment: bool = False,
    replay_duration_seconds: float | None = None,
) -> ReplayVerification:
    """Compare a replayed result and model against a run manifest.

    Returns a :class:`ReplayVerification` instead of raising. Result
    checksum/model-hash mismatches always fail verification; environment
    differences are recorded as warnings unless ``strict_environment=True``.
    """
    manifest_data = (
        manifest if isinstance(manifest, Mapping) else load_run_manifest(manifest)
    )
    expected_overall, expected_nodes = _expected_checksums(manifest_data)
    actual_details = result_checksum_details(result)
    actual_nodes = actual_details["nodes"]
    actual_overall = actual_details["overall"]

    checksum_conflicts = _manifest_checksum_conflicts(manifest_data)
    mismatches: list[dict[str, Any]] = []
    warnings: list[str] = []
    missing_nodes = tuple(sorted(set(expected_nodes) - set(actual_nodes)))
    unexpected_nodes = tuple(sorted(set(actual_nodes) - set(expected_nodes)))
    mismatched_nodes = tuple(
        sorted(
            name
            for name in set(expected_nodes) & set(actual_nodes)
            if expected_nodes[name] != actual_nodes[name]
        )
    )
    if not expected_overall or not expected_nodes:
        mismatches.append(
            {
                "kind": "missing_result_checksums",
                "message": "Manifest does not contain result checksums.",
            }
        )
    if expected_overall is not None and actual_overall != expected_overall:
        mismatches.append(
            {
                "kind": "result_checksum",
                "expected": expected_overall,
                "actual": actual_overall,
                "message": (
                    "result checksum mismatch "
                    f"(expected {expected_overall}, got {actual_overall})."
                ),
            }
        )
    for name in missing_nodes:
        mismatches.append(
            {
                "kind": "missing_node",
                "node": name,
                "expected": expected_nodes[name],
                "actual": None,
                "message": f"replayed result is missing node {name!r}.",
            }
        )
    for name in unexpected_nodes:
        mismatches.append(
            {
                "kind": "unexpected_node",
                "node": name,
                "expected": None,
                "actual": actual_nodes[name],
                "message": f"replayed result has unexpected node {name!r}.",
            }
        )
    for name in mismatched_nodes:
        mismatches.append(
            {
                "kind": "node_checksum",
                "node": name,
                "expected": expected_nodes[name],
                "actual": actual_nodes[name],
                "message": (
                    f"node {name!r} checksum mismatch "
                    f"(expected {expected_nodes[name]}, got {actual_nodes[name]})."
                ),
            }
        )

    expected_model_hash = None
    model_info = manifest_data.get("model")
    if isinstance(model_info, Mapping):
        expected_model_hash = model_info.get("hash")
    if expected_model_hash is None:
        expected_model_hash = manifest_data.get("model_hash")
    actual_model_hash = None
    model_hash_matches: bool | None = None
    if model is not None:
        actual_model_hash = model_provenance(model).get("hash")
    else:
        provenance = getattr(result, "provenance", None)
        if isinstance(provenance, Mapping):
            provenance_model = provenance.get("model")
            if isinstance(provenance_model, Mapping):
                actual_model_hash = provenance_model.get("hash")
    if expected_model_hash is None:
        mismatches.append(
            {
                "kind": "missing_model_hash",
                "message": "Manifest does not contain a model hash.",
            }
        )
    else:
        model_hash_matches = actual_model_hash == expected_model_hash
        if not model_hash_matches:
            mismatches.append(
                {
                    "kind": "model_hash",
                    "expected": expected_model_hash,
                    "actual": actual_model_hash,
                    "message": (
                        "model hash mismatch "
                        f"(expected {expected_model_hash}, got {actual_model_hash})."
                    ),
                }
            )

    expected_environment = manifest_data.get("environment")
    actual_environment = environment_snapshot() if model is not None else None
    if actual_environment is None:
        provenance = getattr(result, "provenance", None)
        if isinstance(provenance, Mapping) and isinstance(
            provenance.get("environment"), Mapping
        ):
            actual_environment = provenance["environment"]
    environment_matches: bool | None = None
    environment_differences: list[dict[str, Any]] = []
    if isinstance(expected_environment, Mapping) and actual_environment is not None:
        environment_differences = _environment_differences(
            expected_environment, actual_environment
        )
        environment_matches = not environment_differences
        if environment_differences:
            if strict_environment:
                mismatch = {
                    "kind": "environment",
                    "differences": environment_differences,
                    "message": (
                        "environment differs from manifest under "
                        "strict_environment verification."
                    ),
                }
                mismatches.append(mismatch)
            else:
                paths = ", ".join(item["path"] for item in environment_differences[:8])
                if len(environment_differences) > 8:
                    paths += f", ... ({len(environment_differences) - 8} more)"
                warnings.append(f"Environment differs from manifest: {paths}.")

    mismatches.extend(checksum_conflicts)
    verified = (
        expected_overall is not None
        and bool(expected_nodes)
        and actual_overall == expected_overall
        and not missing_nodes
        and not unexpected_nodes
        and not mismatched_nodes
        and (model_hash_matches is not False)
        and not mismatches
    )
    return ReplayVerification(
        manifest_version=manifest_data.get("manifest_version"),
        verified=verified,
        model_hash_expected=expected_model_hash,
        model_hash_actual=actual_model_hash,
        model_hash_matches=model_hash_matches,
        result_checksum_expected=expected_overall,
        result_checksum_actual=actual_overall,
        result_checksum_matches=(
            None if expected_overall is None else actual_overall == expected_overall
        ),
        expected_nodes=tuple(sorted(expected_nodes)),
        actual_nodes=tuple(sorted(actual_nodes)),
        missing_nodes=missing_nodes,
        unexpected_nodes=unexpected_nodes,
        mismatched_nodes=mismatched_nodes,
        node_checksums_expected=dict(sorted(expected_nodes.items())),
        node_checksums_actual=dict(sorted(actual_nodes.items())),
        environment_matches=environment_matches,
        environment_differences=tuple(environment_differences),
        strict_environment=strict_environment,
        mismatches=tuple(mismatches),
        warnings=tuple(warnings),
        replayed_at=_utc_now(),
        replay_duration_seconds=replay_duration_seconds,
    )


verify_replay = verify_result_against_manifest


def _resolve_manifest_source(
    source: Any,
) -> tuple[dict[str, Any], Path | None]:
    manifest_path: Path | None = None
    if isinstance(source, (str, os.PathLike)):
        candidate = Path(os.fspath(source)).expanduser()
        if candidate.is_file():
            manifest_path = candidate.resolve()
    manifest = load_run_manifest(source)
    return manifest, manifest_path


def _manifest_model_path(
    manifest: Mapping[str, Any],
    manifest_path: Path | None,
    base_directory: str | os.PathLike[str] | None,
) -> Path | None:
    model_info = manifest.get("model")
    if not isinstance(model_info, Mapping):
        return None
    raw_path = model_info.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    candidate = Path(raw_path).expanduser()
    if candidate.is_absolute():
        return candidate if candidate.is_file() else None
    bases: list[Path] = []
    if base_directory is not None:
        bases.append(Path(base_directory).expanduser())
    if manifest_path is not None:
        bases.append(manifest_path.parent)
    bases.append(Path.cwd())
    for base in bases:
        resolved = (base / candidate).resolve(strict=False)
        if resolved.is_file():
            return resolved
    return None


def _resolve_replay_model(
    manifest: Mapping[str, Any],
    *,
    model: Any,
    model_path: str | os.PathLike[str] | None,
    manifest_path: Path | None,
    base_directory: str | os.PathLike[str] | None,
) -> Any:
    if model is not None:
        return model
    if model_path is not None:
        from .schema import load_model

        return load_model(Path(model_path).expanduser())
    discovered = _manifest_model_path(manifest, manifest_path, base_directory)
    if discovered is not None:
        from .schema import load_model

        return load_model(discovered)
    raise SerializationError(
        "Cannot locate the model for this manifest. Re-run with an explicit "
        "model path (Model.replay(manifest, ...) on the model object, "
        "replay_manifest(..., model_path=...) or CLI --model)."
    )


def _effective_scenario_model(
    manifest: Mapping[str, Any],
    model: Any,
) -> Any:
    """Apply a recorded scenario override when replaying on the base model."""
    scenario_spec = manifest.get("scenario")
    model_info = manifest.get("model")
    expected_hash = model_info.get("hash") if isinstance(model_info, Mapping) else None
    if expected_hash is None:
        expected_hash = manifest.get("model_hash")
    current_hash = model_provenance(model).get("hash")
    if expected_hash is None or current_hash == expected_hash:
        return model
    if not isinstance(scenario_spec, Mapping):
        return model
    try:
        from .scenarios import Scenario, _apply_scenario_to_model

        scenario = Scenario.from_dict(scenario_spec)
        candidate = _apply_scenario_to_model(
            model,
            scenario,
            default_seed=manifest.get("seed"),
            default_nsim=manifest.get("nsim"),
            default_sampling=manifest.get("sampling_method"),
        )
    except Exception:
        return model
    if model_provenance(candidate).get("hash") == expected_hash:
        return candidate
    return model


def _replay_sampling_from_manifest(manifest: Mapping[str, Any]) -> Any:
    sampling = manifest.get("sampling")
    method = manifest.get("sampling_method") or manifest.get("sampler")
    if method == "explicit_samples":
        raise InvalidParameterError(
            "Cannot replay a run that used explicit distribution samples."
        )
    if isinstance(sampling, Mapping) and sampling:
        if sampling.get("method") == "explicit_samples":
            raise InvalidParameterError(
                "Cannot replay a run that used explicit distribution samples."
            )
        return dict(sampling)
    if method is not None:
        return method
    return None


def _verification_for_model_mismatch(
    manifest: Mapping[str, Any],
    *,
    expected_hash: Any,
    actual_hash: Any,
    strict_environment: bool,
) -> ReplayVerification:
    expected_overall, _ = _expected_checksums(manifest)
    mismatch = {
        "kind": "model_hash",
        "expected": expected_hash,
        "actual": actual_hash,
        "message": (
            f"model hash mismatch (expected {expected_hash}, got {actual_hash})."
        ),
    }
    return ReplayVerification(
        manifest_version=manifest.get("manifest_version"),
        verified=False,
        model_hash_expected=(str(expected_hash) if expected_hash is not None else None),
        model_hash_actual=str(actual_hash) if actual_hash is not None else None,
        model_hash_matches=False,
        result_checksum_expected=expected_overall,
        result_checksum_actual=None,
        result_checksum_matches=None,
        strict_environment=strict_environment,
        mismatches=(mismatch,),
        replayed_at=_utc_now(),
    )


def replay_manifest(
    source: Any,
    *,
    model: Any = None,
    model_path: str | os.PathLike[str] | None = None,
    base_directory: str | os.PathLike[str] | None = None,
    verify: bool = True,
    strict_environment: bool = False,
) -> Any:
    """Replay a run manifest and verify deterministic reproduction.

    Parameters
    ----------
    source : mapping, path, stream or JSON text
        Full run manifest produced by :meth:`SimulationResult.run_manifest`
        or :func:`build_run_manifest`.
    model : Model, optional
        Model to execute. When omitted, the model is loaded from ``model_path``
        or from the relative ``model.path`` recorded in the manifest.
    model_path : path, optional
        Explicit portable YAML model file to load.
    base_directory : path, optional
        Base directory used to resolve relative manifest paths (defaults to
        the manifest file directory, then the current working directory).
    verify : bool, default True
        Verify model identity and result checksums. When false, the run is
        executed without raising on mismatches.
    strict_environment : bool, default False
        Treat Python/platform/package/lockfile differences as verification
        failures. By default environment differences are reported as warnings.

    Returns
    -------
    SimulationResult
        Replayed result with ``replay_verification`` attached when verification
        is enabled.

    Raises
    ------
    ReplayMismatchError
        If verification detects a model, result or strict-environment
        mismatch. The structured report is available on
        ``exception.verification`` and ``exception.diagnostics``.
    SerializationError
        If the manifest or model cannot be loaded/resolved.
    InvalidParameterError
        If the manifest records a non-replayable explicit-samples run.
    """
    manifest, manifest_path = _resolve_manifest_source(source)
    kind = manifest.get("kind")
    if kind == SCENARIO_MANIFEST_KIND or (
        isinstance(manifest.get("runs"), Mapping)
        and "scenario_names" in manifest
        and "seed" not in manifest
    ):
        raise SerializationError(
            "Scenario comparison manifests contain per-scenario run manifests "
            "under 'runs'; replay an individual scenario manifest, for example "
            "comparison_manifest['runs']['base']."
        )
    if "seed" not in manifest:
        raise SerializationError("Run manifest has no 'seed' entry.")
    started = time.monotonic()
    effective_model = _resolve_replay_model(
        manifest,
        model=model,
        model_path=model_path,
        manifest_path=manifest_path,
        base_directory=base_directory,
    )
    if manifest.get("scenario") is not None:
        effective_model = _effective_scenario_model(manifest, effective_model)
    expected_model_hash = manifest.get("model_hash")
    model_info = manifest.get("model")
    if expected_model_hash is None and isinstance(model_info, Mapping):
        expected_model_hash = model_info.get("hash")
    actual_model_hash = model_provenance(effective_model).get("hash")
    sampling = _replay_sampling_from_manifest(manifest)
    run_config = manifest.get("run_config")
    if not isinstance(run_config, Mapping):
        run_config = {}
    chunking = manifest.get("chunking")
    if not isinstance(chunking, Mapping):
        chunking = {}
    if (
        verify
        and expected_model_hash is not None
        and (actual_model_hash != expected_model_hash)
    ):
        verification = _verification_for_model_mismatch(
            manifest,
            expected_hash=expected_model_hash,
            actual_hash=actual_model_hash,
            strict_environment=strict_environment,
        )
        raise ReplayMismatchError(verification.summary(), verification=verification)
    seed = _decode_seed(manifest)
    nsim = manifest.get("nsim")
    if "requested_chunk_size" in run_config:
        chunk_size = run_config.get("requested_chunk_size")
    else:
        chunk_size = chunking.get("chunk_size", run_config.get("chunk_size"))
    memory_limit_bytes = chunking.get(
        "memory_limit_bytes", run_config.get("memory_limit_bytes")
    )
    workers = chunking.get("workers", run_config.get("workers"))
    result = effective_model.run(
        seed=seed,
        nsim=nsim,
        sampling=sampling,
        chunk_size=chunk_size,
        memory_limit_bytes=memory_limit_bytes,
        workers=workers,
    )
    if manifest.get("scenario") is not None:
        scenario_spec = copy.deepcopy(manifest["scenario"])
        result.metadata["scenario"] = copy.deepcopy(scenario_spec)
        result.run_config["scenario"] = copy.deepcopy(scenario_spec)
        scenario_name = (
            scenario_spec.get("name") if isinstance(scenario_spec, Mapping) else None
        )
        if scenario_name is not None:
            result.run_config["scenario_name"] = scenario_name
    if not verify:
        result.replay_verification = None
        return result
    verification = verify_result_against_manifest(
        manifest,
        result,
        model=effective_model,
        strict_environment=strict_environment,
        replay_duration_seconds=time.monotonic() - started,
    )
    result.replay_verification = verification
    if not verification.verified:
        raise ReplayMismatchError(verification.summary(), verification=verification)
    return result
