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
import gzip
import hashlib
import importlib
import importlib.metadata
import io
import json
import math
import numbers
import os
import platform
import re
import struct
import sys
import tarfile
import tempfile
import time
import zipfile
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
    "REPRODUCIBILITY_PACKAGE_FORMATS",
    "REPRODUCIBILITY_PACKAGE_KIND",
    "REPRODUCIBILITY_PACKAGE_VERSION",
    "RESULT_CHECKSUM_ALGORITHM",
    "RESULT_CHECKSUM_FORMAT",
    "SCENARIO_MANIFEST_KIND",
    "ReplayVerification",
    "ReproducibilityPackageArtifacts",
    "build_reproducibility_package",
    "build_run_manifest",
    "environment_snapshot",
    "export_reproducibility_package",
    "extract_reproducibility_package",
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
    "verify_reproducibility_package",
    "verify_result_against_manifest",
    "write_run_manifest",
]

MANIFEST_FORMAT_VERSION = 1
MANIFEST_KIND = "skrisk.run-manifest"
SCENARIO_MANIFEST_KIND = "skrisk.scenario-manifest"
RESULT_CHECKSUM_FORMAT = "skrisk-result-v1"
RESULT_CHECKSUM_ALGORITHM = "sha256"
ENVIRONMENT_SNAPSHOT_FORMAT = "skrisk-environment-v1"
REPRODUCIBILITY_PACKAGE_KIND = "skrisk.reproducibility-package"
REPRODUCIBILITY_PACKAGE_VERSION = 1
REPRODUCIBILITY_PACKAGE_FORMATS = ("zip", "tar", "tar.gz")
_PACKAGE_ARCHIVE_SUFFIXES = {"zip": ".zip", "tar": ".tar", "tar.gz": ".tar.gz"}
_PACKAGE_ARCHIVE_ALIASES = {
    "zip": "zip",
    "tar": "tar",
    "tar.gz": "tar.gz",
    "tar_gz": "tar.gz",
    "targz": "tar.gz",
    "tgz": "tar.gz",
    "gztar": "tar.gz",
}
_PACKAGE_CONTROL_FILES = ("package-manifest.json", "checksums.sha256")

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
    if model is not None:
        source_path = getattr(model, "_source_path", None)
        search_paths = [Path(source_path)] if source_path is not None else []
        actual_environment = environment_snapshot(search_paths=search_paths)
    else:
        actual_environment = None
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


# ---------------------------------------------------------------------------
# Academic reproducibility package export


@dataclass(frozen=True)
class ReproducibilityPackageArtifacts:
    """Paths, checksums and metadata for an exported reproducibility package.

    Attributes
    ----------
    output_dir : pathlib.Path
        Parent directory containing the archive.
    archive_path : pathlib.Path
        Path to the deterministic ``.zip``, ``.tar`` or ``.tar.gz`` archive.
    archive_format : str
        Normalized archive format: ``"zip"``, ``"tar"`` or ``"tar.gz"``.
    files : tuple of str
        Sorted relative member paths contained in the archive.
    checksums : dict of str to str
        SHA-256 digests for every archive member (including package control
        files).
    package_manifest : dict
        Parsed ``package-manifest.json`` payload with provenance, layout,
        environment and per-file checksums.
    warnings : tuple of str
        Non-fatal packaging warnings (for example skipped input copies).
    """

    output_dir: Path
    archive_path: Path
    archive_format: str
    files: tuple[str, ...]
    checksums: Mapping[str, str]
    package_manifest: Mapping[str, Any]
    warnings: tuple[str, ...] = ()

    @property
    def path(self) -> Path:
        """Alias for :attr:`archive_path`."""
        return self.archive_path

    @property
    def manifest(self) -> Mapping[str, Any]:
        """Alias for :attr:`package_manifest`."""
        return self.package_manifest

    def to_dict(self) -> dict[str, Any]:
        """Return a strict JSON-friendly description of the exported package."""
        return _strict_json_value(
            {
                "output_dir": str(self.output_dir),
                "archive": str(self.archive_path),
                "archive_path": str(self.archive_path),
                "archive_format": self.archive_format,
                "files": list(self.files),
                "checksums": dict(self.checksums),
                "package_manifest": copy.deepcopy(dict(self.package_manifest)),
                "warnings": list(self.warnings),
            }
        )


def _pkg_json_text(payload: Mapping[str, Any] | Sequence[Any] | Any) -> str:
    return (
        json.dumps(
            _strict_json_value(payload),
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )


def _pkg_sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _pkg_sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _validate_package_member_name(name: Any) -> str:
    """Validate a safe POSIX relative archive member path."""
    if not isinstance(name, str) or not name:
        raise SerializationError("Archive member paths must be non-empty strings.")
    if "\x00" in name or "\\" in name:
        raise SerializationError(f"Unsafe archive member path: {name!r}.")
    if name.startswith("/") or _WINDOWS_DRIVE_RE.match(name):
        raise SerializationError(
            f"Absolute archive member path is not allowed: {name!r}."
        )
    parts = name.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise SerializationError(f"Unsafe archive member path: {name!r}.")
    return name


def _pkg_safe_input_member_name(value: Any, *, fallback: str) -> str:
    raw = str(value or "").replace("\\", "/")
    parts: list[str] = []
    for part in raw.split("/"):
        if part in {"", ".", ".."}:
            continue
        cleaned = re.sub(r'[\x00-\x1f<>:"|?*]', "_", part).strip().rstrip(".")
        if cleaned:
            parts.append(cleaned)
    if not parts:
        parts = [fallback]
    name = "/".join(parts)
    return _validate_package_member_name(name)


def _pkg_is_safe_manifest_relative_path(value: Any) -> bool:
    if not isinstance(value, str) or not value or "\x00" in value:
        return False
    normalized = value.replace("\\", "/")
    if normalized.startswith("/") or _WINDOWS_DRIVE_RE.match(normalized):
        return False
    return all(part not in {"", ".", ".."} for part in normalized.split("/"))


def _pkg_write_text(root: Path, relative: str, text: str) -> Path:
    member = _validate_package_member_name(relative)
    target = root / Path(*member.split("/"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")
    return target


def _pkg_write_bytes(root: Path, relative: str, payload: bytes) -> Path:
    member = _validate_package_member_name(relative)
    target = root / Path(*member.split("/"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    return target


def _pkg_write_json(root: Path, relative: str, payload: Any) -> Path:
    return _pkg_write_text(root, relative, _pkg_json_text(payload))


def _pkg_normalize_archive_format(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidParameterError(
            "archive_format must be one of: zip, tar or tar.gz."
        )
    normalized = _PACKAGE_ARCHIVE_ALIASES.get(value.strip().lower())
    if normalized is None:
        raise InvalidParameterError(
            f"Unsupported archive format {value!r}; choose zip, tar or tar.gz."
        )
    return normalized


def _pkg_infer_archive_format(path: Path) -> str:
    lowered = path.name.lower()
    if lowered.endswith((".tar.gz", ".tgz")):
        return "tar.gz"
    if lowered.endswith(".tar"):
        return "tar"
    if lowered.endswith(".zip"):
        return "zip"
    return "zip"


def _pkg_suffix_archive_format(path: Path) -> str | None:
    lowered = path.name.lower()
    if lowered.endswith((".tar.gz", ".tgz")):
        return "tar.gz"
    if lowered.endswith(".tar"):
        return "tar"
    if lowered.endswith(".zip"):
        return "zip"
    return None


def _pkg_slug(value: Any) -> str:
    text = str(value or "").strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return slug[:64].rstrip("-") or "scikit-risk"


def _pkg_resolve_archive_target(
    output_path: str | Path,
    archive_format: str | None,
    *,
    slug: str,
    directory_target: bool = False,
) -> tuple[Path, str]:
    try:
        raw = os.fspath(output_path)
    except TypeError as exc:
        raise InvalidParameterError("output_path must be a filesystem path.") from exc
    if not isinstance(raw, str) or not raw.strip():
        raise InvalidParameterError("output_path must be a non-empty archive path.")
    target = Path(raw).expanduser()
    if directory_target and target.exists() and not target.is_dir():
        raise NotADirectoryError(
            f"Archive output directory is not a directory: {target}"
        )
    directory_output = directory_target or (target.exists() and target.is_dir())
    if archive_format is not None:
        normalized = _pkg_normalize_archive_format(archive_format)
    elif directory_output:
        normalized = "zip"
    else:
        normalized = _pkg_infer_archive_format(target)
    if directory_output:
        target = target / (
            f"{slug}-reproducibility{_PACKAGE_ARCHIVE_SUFFIXES[normalized]}"
        )
    else:
        suffix_format = _pkg_suffix_archive_format(target)
        if suffix_format is not None and archive_format is not None:
            if suffix_format != normalized:
                raise InvalidParameterError(
                    f"Output path suffix conflicts with archive_format "
                    f"{normalized!r}: {target}"
                )
    if target.exists() and target.is_dir():
        raise IsADirectoryError(f"Archive path is a directory: {target}")
    ancestor = target.parent
    while not ancestor.exists() and ancestor != ancestor.parent:
        ancestor = ancestor.parent
    if ancestor.exists() and not ancestor.is_dir():
        raise NotADirectoryError(
            f"Archive output path has a non-directory parent: {target}"
        )
    return target, normalized


def _pkg_parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _pkg_manifest_datetime(manifest: Mapping[str, Any]) -> datetime | None:
    timestamps = manifest.get("timestamps")
    candidates: list[Any] = [manifest.get("created_at")]
    if isinstance(timestamps, Mapping):
        candidates.extend(
            [
                timestamps.get("manifest_created_at"),
                timestamps.get("completed_at"),
                timestamps.get("started_at"),
            ]
        )
    for raw in candidates:
        parsed = _pkg_parse_datetime(raw)
        if parsed is not None:
            return parsed
    return None


def _pkg_created_at_text(manifest: Mapping[str, Any]) -> str | None:
    parsed = _pkg_manifest_datetime(manifest)
    if parsed is None:
        return None
    return parsed.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _pkg_archive_epoch(manifest: Mapping[str, Any]) -> int:
    parsed = _pkg_manifest_datetime(manifest)
    if parsed is None:
        return 0
    return max(0, int(parsed.timestamp()))


def _pkg_zip_date_time(epoch: int) -> tuple[int, int, int, int, int, int]:
    minimum = 315532800  # 1980-01-01T00:00:00Z, ZIP's minimum timestamp
    if epoch < minimum:
        return (1980, 1, 1, 0, 0, 0)
    parsed = datetime.fromtimestamp(epoch, timezone.utc)
    return (
        parsed.year,
        parsed.month,
        parsed.day,
        parsed.hour,
        parsed.minute,
        parsed.second - (parsed.second % 2),
    )


def _pkg_secret_filename(name: str) -> bool:
    lowered = str(name).replace("\\", "/").lower()
    base = lowered.rsplit("/", 1)[-1]
    if base.startswith(".env") or base in {
        ".npmrc",
        ".pypirc",
        ".netrc",
        "id_rsa",
        "id_rsa.pub",
        "id_ed25519",
        "id_ed25519.pub",
        "credentials",
        "credentials.json",
    }:
        return True
    if base.endswith(
        (
            ".pem",
            ".key",
            ".p12",
            ".pfx",
            ".jks",
            ".keystore",
            ".kdbx",
        )
    ):
        return True
    return any(
        token in lowered
        for token in (
            "secret",
            "password",
            "passwd",
            "credential",
            "private_key",
            "private-key",
            "api_key",
            "api-key",
            "apikey",
            "access_token",
            "access-token",
        )
    )


def _pkg_unique_member_name(
    candidate: str,
    used: set[str],
) -> str:
    base = _validate_package_member_name(candidate)
    if base not in used:
        used.add(base)
        return base
    stem, dot, suffix = base.rpartition(".")
    if not dot:
        stem, suffix = base, ""
    for index in range(2, 10000):
        adjusted = f"{stem}-{index}.{suffix}" if suffix else f"{stem}-{index}"
        if adjusted not in used:
            used.add(adjusted)
            return adjusted
    raise SerializationError(f"Could not generate a unique package path for {base!r}.")


def _pkg_package_version() -> str:
    return _package_version("scikit-risk", "skrisk") or "unknown"


def _pkg_locate_lockfile(
    manifest_environment: Mapping[str, Any],
    *,
    model: Any,
    manifest_path: Path | None,
    lockfile_path: str | Path | None,
    explicit: bool,
) -> Path | None:
    if explicit:
        assert lockfile_path is not None
        candidate = Path(lockfile_path).expanduser()
        if not candidate.exists():
            raise FileNotFoundError(f"Lockfile not found: {candidate}")
        if not candidate.is_file():
            raise NotADirectoryError(f"Lockfile path is not a file: {candidate}")
        return candidate.resolve()
    lockfile_info = manifest_environment.get("lockfile")
    recorded_path = (
        lockfile_info.get("path") if isinstance(lockfile_info, Mapping) else None
    )
    bases: list[Path] = []
    model_source = getattr(model, "_source_path", None)
    if model_source is not None:
        source_path = Path(model_source).expanduser()
        bases.append(source_path.parent if source_path.suffix else source_path)
    if manifest_path is not None:
        bases.append(manifest_path.parent)
    bases.append(Path.cwd())
    if isinstance(recorded_path, str) and recorded_path.strip():
        candidate_path = Path(recorded_path).expanduser()
        if candidate_path.is_absolute():
            if candidate_path.is_file():
                return candidate_path.resolve()
        else:
            for base in bases:
                candidate = (base / candidate_path).resolve(strict=False)
                try:
                    candidate.relative_to(base.resolve(strict=False))
                except ValueError:
                    continue
                if candidate.is_file():
                    return candidate
    starts = [Path(item) for item in bases if isinstance(item, Path)]
    if not starts:
        starts = [Path.cwd()]
    return _find_lockfile(starts, Path.cwd())


def _pkg_prepare_environment(
    manifest: Mapping[str, Any],
    root: Path,
    *,
    model: Any,
    manifest_path: Path | None,
    lockfile_path: str | Path | None,
    uv_executable: str,
    warnings: list[str],
) -> dict[str, Any]:
    raw_environment = manifest.get("environment")
    environment = (
        copy.deepcopy(dict(raw_environment))
        if isinstance(raw_environment, Mapping)
        else environment_snapshot(
            search_paths=[
                Path(getattr(model, "_source_path")).expanduser()
                if getattr(model, "_source_path", None) is not None
                else Path.cwd()
            ]
        )
    )
    recorded_lock_hash = None
    lockfile_info = environment.get("lockfile")
    if isinstance(lockfile_info, Mapping):
        recorded_lock_hash = lockfile_info.get("hash")
    if recorded_lock_hash is None:
        recorded_lock_hash = environment.get("uv_lock_hash")
    explicit_lockfile = lockfile_path is not None
    lockfile = _pkg_locate_lockfile(
        environment,
        model=model,
        manifest_path=manifest_path,
        lockfile_path=lockfile_path,
        explicit=explicit_lockfile,
    )
    lock_record: dict[str, Any] = {
        "archive_path": None,
        "copied": False,
        "hash": None,
        "hash_matches_manifest": None,
        "reason": None,
        "size": None,
    }
    usable_lockfile: Path | None = None
    if lockfile is None:
        lock_record["reason"] = "not_found"
        warnings.append(
            "No uv.lock file was found; the environment snapshot and manifest "
            "package versions were used for environment reproduction."
        )
    else:
        lock_hash = _pkg_sha256_file(lockfile)
        matches = (
            True if recorded_lock_hash is None else lock_hash == str(recorded_lock_hash)
        )
        lock_record["hash"] = lock_hash
        lock_record["hash_matches_manifest"] = matches
        lock_record["size"] = lockfile.stat().st_size
        if not matches and not explicit_lockfile:
            lock_record["reason"] = "hash_mismatch"
            warnings.append(
                "Found uv.lock does not match the run manifest lockfile hash; "
                "it was not copied or used for uv export."
            )
        else:
            if not matches:
                warnings.append(
                    "Explicit lockfile differs from the run manifest lockfile hash."
                )
            if lockfile.stat().st_size > 10 * 1024 * 1024:
                lock_record["reason"] = "exceeds_max_size"
                warnings.append(
                    "uv.lock exceeds 10 MiB and was not copied into the package."
                )
            else:
                lock_bytes = lockfile.read_bytes()
                _pkg_write_bytes(root, "uv.lock", lock_bytes)
                _pkg_write_bytes(root, "environment/uv.lock", lock_bytes)
                lock_record["archive_path"] = "environment/uv.lock"
                lock_record["root_archive_path"] = "uv.lock"
                lock_record["copied"] = True
                lock_info = (
                    copy.deepcopy(dict(lockfile_info))
                    if isinstance(lockfile_info, Mapping)
                    else {}
                )
                lock_info.update(
                    {
                        "present": True,
                        "path": "uv.lock",
                        "algorithm": RESULT_CHECKSUM_ALGORITHM,
                        "hash": lock_hash,
                    }
                )
                environment["lockfile"] = lock_info
                environment["uv_lock_hash"] = lock_hash
                usable_lockfile = lockfile
    uv_export: dict[str, Any] = {
        "attempted": False,
        "available": False,
        "command": None,
        "returncode": None,
        "mode": None,
        "raw_output_file": None,
        "requirements_file": "environment/requirements.txt",
        "requirements_sha256": None,
        "error": None,
        "version": None,
    }
    uv_path = str(uv_executable)
    try:
        version_completed = _pkg_run_external_command(
            [uv_path, "--version"],
            cwd=usable_lockfile.parent if usable_lockfile else Path.cwd(),
            timeout=15,
        )
        if version_completed.returncode == 0:
            version_line = version_completed.stdout.strip().splitlines()
            if version_line:
                uv_export["version"] = version_line[0].strip()
    except (OSError, ValueError):
        pass
    requirements_text: str | None = None
    if usable_lockfile is not None:
        command = [
            uv_path,
            "export",
            "--frozen",
            "--no-hashes",
            "--no-emit-project",
        ]
        uv_export["attempted"] = True
        uv_export["command"] = command
        try:
            completed = _pkg_run_external_command(
                command,
                cwd=usable_lockfile.parent,
                timeout=60,
            )
            uv_export["returncode"] = completed.returncode
            if completed.returncode == 0 and completed.stdout.strip():
                raw_export = completed.stdout.replace("\r\n", "\n")
                if not raw_export.endswith("\n"):
                    raw_export += "\n"
                _pkg_write_text(root, "environment/uv-export.txt", raw_export)
                uv_export["raw_output_file"] = "environment/uv-export.txt"
                uv_export["available"] = True
                uv_export["mode"] = "uv-export-frozen"
                requirements_text = raw_export
            else:
                detail = (completed.stderr or completed.stdout or "").strip()
                detail = _redact_string(detail)
                uv_export["error"] = (
                    detail[:1000]
                    if detail
                    else f"uv export failed with exit code {completed.returncode}."
                )
                warnings.append(
                    "uv export --frozen failed; fallback requirements were "
                    "generated from the run manifest package snapshot."
                )
        except (OSError, ValueError) as exc:
            uv_export["returncode"] = None
            uv_export["error"] = _redact_string(str(exc))[:1000]
            warnings.append(
                "uv is unavailable or could not run; fallback requirements "
                "were generated from the run manifest package snapshot."
            )
    package_version = _pkg_package_version()
    if requirements_text is None:
        packages = environment.get("packages")
        package_lines = [
            "# Fallback requirements generated from the run manifest environment snapshot."
        ]
        if isinstance(packages, Mapping):
            for name in sorted(packages, key=str):
                version = packages.get(name)
                if version is not None:
                    package_lines.append(f"{str(name)}=={version}")
        if not any(line.startswith("scikit-risk==") for line in package_lines):
            package_lines.append(f"scikit-risk=={package_version}")
        requirements_text = "\n".join(package_lines) + "\n"
        uv_export["mode"] = "manifest-packages-fallback"
        uv_export["available"] = False
    elif not re.search(r"(?m)^scikit-risk(?:\[[^\]]+\])?==", requirements_text):
        requirements_text = (
            requirements_text.rstrip("\n")
            + f"\n\n# Modeling package\nscikit-risk=={package_version}\n"
        )
    _pkg_write_text(root, "environment/requirements.txt", requirements_text)
    uv_export["requirements_sha256"] = _pkg_sha256_bytes(
        requirements_text.encode("utf-8")
    )
    environment["package_export"] = {
        "format_version": REPRODUCIBILITY_PACKAGE_VERSION,
        "scikit_risk_version": package_version,
        "lockfile_copy": lock_record,
        "uv_export": uv_export,
        "tools": {
            "python": environment.get("python_version"),
            "quarto": None,
            "uv": uv_export.get("version"),
        },
    }
    return environment


def _pkg_run_external_command(
    command: Sequence[str],
    *,
    cwd: Path,
    timeout: float,
) -> Any:
    # Kept as a tiny indirection so tests can patch subprocess behavior.
    import subprocess

    environment = os.environ.copy()
    environment.setdefault("NO_COLOR", "1")
    environment.setdefault("UV_NO_PROGRESS", "1")
    return subprocess.run(
        list(command),
        cwd=cwd,
        env=environment,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _pkg_collect_input_data(
    manifest: Mapping[str, Any],
    root: Path,
    *,
    model: Any,
    manifest_path: Path | None,
    input_data_files: Mapping[str, str | Path] | Sequence[str | Path] | None,
    include_input_files: bool,
    max_input_file_bytes: int | None,
    warnings: list[str],
) -> dict[str, Any]:
    raw_input = manifest.get("input_data")
    input_payload = (
        copy.deepcopy(dict(raw_input))
        if isinstance(raw_input, Mapping)
        else {
            "algorithm": RESULT_CHECKSUM_ALGORITHM,
            "hashes": {},
            "files": {},
        }
    )
    manifest_files = input_payload.get("files")
    if not isinstance(manifest_files, Mapping):
        manifest_files = {}
    base_dirs: list[Path] = []
    model_source = getattr(model, "_source_path", None)
    if model_source is not None:
        source_path = Path(model_source).expanduser()
        base_dirs.append(source_path.parent if source_path.suffix else source_path)
    if manifest_path is not None:
        base_dirs.append(manifest_path.parent)
    base_dirs.append(Path.cwd())
    unique_bases: list[Path] = []
    for base in base_dirs:
        try:
            resolved = base.resolve(strict=False)
        except OSError:
            continue
        if resolved not in unique_bases:
            unique_bases.append(resolved)
    records: list[dict[str, Any]] = []
    used_members: set[str] = set()
    included_sources: set[Path] = set()

    def classify_and_copy(
        *,
        source: Path | None,
        original_path: str,
        archive_candidate: str,
        fallback_name: str,
        expected_file_hash: str | None,
        manifest_key: str | None = None,
    ) -> tuple[dict[str, Any], Path | None]:
        record: dict[str, Any] = {
            "manifest_path": manifest_key
            if manifest_key is not None
            else original_path,
            "archive_path": None,
            "status": "skipped",
            "reason": None,
            "sha256": None,
            "size": None,
            "expected_file_hash": expected_file_hash,
            "file_hash_matches": None,
        }
        if not include_input_files:
            record["reason"] = "input_file_copy_disabled"
            return record, None
        if _pkg_secret_filename(original_path) or _pkg_secret_filename(
            archive_candidate
        ):
            record["reason"] = "potential_secret"
            warnings.append(
                f"Input file {original_path!r} looks secret-bearing and was not copied."
            )
            return record, None
        if source is None:
            record["status"] = "not_found"
            record["reason"] = "source_file_not_found"
            return record, None
        try:
            size = source.stat().st_size
        except OSError:
            record["status"] = "not_found"
            record["reason"] = "source_file_unreadable"
            return record, None
        record["size"] = int(size)
        if max_input_file_bytes is not None and size > max_input_file_bytes:
            record["reason"] = "exceeds_max_input_file_bytes"
            record["sha256"] = _pkg_sha256_file(source)
            warnings.append(
                f"Input file {original_path!r} exceeds max_input_file_bytes "
                f"({max_input_file_bytes}) and was not copied."
            )
            return record, None
        actual_hash = _pkg_sha256_file(source)
        record["sha256"] = actual_hash
        if expected_file_hash:
            matches = actual_hash == str(expected_file_hash)
            record["file_hash_matches"] = matches
            if not matches:
                record["reason"] = "file_hash_mismatch"
                warnings.append(
                    f"Input file {original_path!r} did not match its recorded "
                    "file_hash and was not copied."
                )
                return record, None
        member = _pkg_safe_input_member_name(
            archive_candidate,
            fallback=fallback_name,
        )
        member = _pkg_unique_member_name(f"data/files/{member}", used_members)
        _pkg_write_bytes(root, member, source.read_bytes())
        record["status"] = "included"
        record["archive_path"] = member
        included_sources.add(source.resolve())
        return record, source.resolve()

    for key in sorted(manifest_files, key=str):
        key_text = str(key)
        entry = manifest_files.get(key)
        entry_mapping = entry if isinstance(entry, Mapping) else {}
        raw_path = str(entry_mapping.get("path") or key_text)
        expected_file_hash = entry_mapping.get("file_hash")
        expected_file_hash_text = (
            str(expected_file_hash) if isinstance(expected_file_hash, str) else None
        )
        source: Path | None = None
        if include_input_files:
            if _pkg_is_safe_manifest_relative_path(raw_path):
                for base in unique_bases:
                    candidate = (base / raw_path).resolve(strict=False)
                    try:
                        candidate.relative_to(base)
                    except ValueError:
                        continue
                    if candidate.is_file():
                        source = candidate
                        break
            else:
                record = {
                    "manifest_path": key_text,
                    "archive_path": None,
                    "status": "skipped",
                    "reason": "unsafe_path",
                    "sha256": None,
                    "size": None,
                    "expected_file_hash": expected_file_hash_text,
                    "file_hash_matches": None,
                }
                records.append(record)
                warnings.append(
                    f"Input file path {raw_path!r} is not a safe relative path "
                    "and was not copied."
                )
                continue
        record, _source = classify_and_copy(
            source=source,
            original_path=raw_path,
            archive_candidate=raw_path,
            fallback_name=f"input-{len(records) + 1}.dat",
            expected_file_hash=expected_file_hash_text,
            manifest_key=key_text,
        )
        if (
            source is None
            and include_input_files
            and record.get("reason") != "unsafe_path"
        ):
            warnings.append(
                f"Input file {raw_path!r} recorded in the manifest was not found "
                "under the current/model/manifest directories."
            )
        records.append(record)

    explicit_entries: list[tuple[str, Path]] = []
    if input_data_files is not None:
        if isinstance(input_data_files, Mapping):
            for key, value in input_data_files.items():
                key_text = str(key)
                value_text = str(value)
                value_path = Path(value_text).expanduser()
                key_path = Path(key_text).expanduser()
                if value_path.is_file():
                    explicit_entries.append((key_text, value_path))
                elif key_path.is_file():
                    explicit_entries.append((value_text, key_path))
                else:
                    raise FileNotFoundError(
                        f"Input data file not found for explicit mapping {key!r}: "
                        f"{value!r}"
                    )
        elif isinstance(input_data_files, Sequence) and not isinstance(
            input_data_files, (str, bytes, bytearray)
        ):
            for item in input_data_files:
                source = Path(os.fspath(item)).expanduser()
                if not source.exists():
                    raise FileNotFoundError(f"Input data file not found: {source}")
                if not source.is_file():
                    raise NotADirectoryError(f"Input data path is not a file: {source}")
                explicit_entries.append((source.name, source))
        else:
            raise InvalidParameterError(
                "input_data_files must be a mapping or a sequence of file paths."
            )
    for archive_name, source in explicit_entries:
        resolved_source = source.resolve()
        if resolved_source in included_sources:
            continue
        expected_hash = None
        for key in manifest_files:
            entry = manifest_files.get(key)
            if not isinstance(entry, Mapping):
                continue
            entry_path = str(entry.get("path") or key)
            if (
                Path(entry_path).name == resolved_source.name
                or Path(str(key)).name == resolved_source.name
            ):
                candidate_hash = entry.get("file_hash")
                if isinstance(candidate_hash, str):
                    expected_hash = candidate_hash
                break
        record, _source = classify_and_copy(
            source=resolved_source,
            original_path=resolved_source.name,
            archive_candidate=archive_name,
            fallback_name=f"input-{len(records) + 1}.dat",
            expected_file_hash=expected_hash,
            manifest_key=None,
        )
        records.append(record)
    records.sort(
        key=lambda item: (
            str(item.get("manifest_path") or ""),
            str(item.get("archive_path") or ""),
            str(item.get("status") or ""),
        )
    )
    input_payload["package_export"] = {
        "include_input_files": bool(include_input_files),
        "max_input_file_bytes": max_input_file_bytes,
        "files": records,
        "copied_files": sorted(
            str(item["archive_path"])
            for item in records
            if item.get("status") == "included" and item.get("archive_path")
        ),
        "skipped_files": sorted(
            str(item.get("manifest_path") or item.get("archive_path") or "")
            for item in records
            if item.get("status") != "included"
        ),
    }
    _pkg_write_json(root, "data/input-data.json", input_payload)
    return _strict_json_value(input_payload)


def _pkg_cff_author(
    details: Mapping[str, Any], names: Sequence[str]
) -> list[dict[str, Any]]:
    authors: list[dict[str, Any]] = []
    if details:
        for raw in details:
            if not isinstance(raw, Mapping):
                continue
            name = str(raw.get("name") or "").strip()
            if not name:
                continue
            tokens = name.split()
            entry: dict[str, Any] = {}
            if len(tokens) >= 2:
                entry["family-names"] = tokens[-1]
                entry["given-names"] = " ".join(tokens[:-1])
            else:
                entry["family-names"] = name
            for source_key, target_key in (
                ("affiliation", "affiliation"),
                ("email", "email"),
                ("orcid", "orcid"),
            ):
                value = raw.get(source_key)
                if value is not None and str(value).strip():
                    entry[target_key] = str(value).strip()
            authors.append(entry)
    if not authors:
        for name in names:
            text = str(name).strip()
            if not text:
                continue
            tokens = text.split()
            if len(tokens) >= 2:
                authors.append(
                    {"family-names": tokens[-1], "given-names": " ".join(tokens[:-1])}
                )
            else:
                authors.append({"family-names": text})
    return authors


def _pkg_build_citations(
    model: Any,
    result: Any,
    *,
    metadata: Mapping[str, Any] | None,
    bibliography: Any | None,
    manifest: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], str, str, dict[str, Any]]:
    from .reporting import (
        _bibtex_from_bibliography,
        _build_bibliography,
        _normalize_metadata,
    )

    try:
        import yaml
    except Exception as exc:  # pragma: no cover - PyYAML is a core dependency
        raise RuntimeError("PyYAML is required to write CITATION.cff.") from exc
    manifest_metadata = manifest.get("metadata")
    normalized = _normalize_metadata(
        model,
        result,
        metadata=metadata,
        assumptions=None,
        manifest_metadata=(
            manifest_metadata if isinstance(manifest_metadata, Mapping) else None
        ),
    )
    safe_metadata = sanitize_manifest_data(_strict_json_value(normalized))
    bibliography_section = sanitize_manifest_data(
        _strict_json_value(_build_bibliography(normalized, bibliography))
    )
    entries = bibliography_section.get("entries")
    if not isinstance(entries, list):
        entries = []
    package_version = _pkg_package_version()
    title = str(
        safe_metadata.get("title")
        or (manifest.get("metadata") or {}).get("title")
        or "scikit-risk reproducibility package"
    )
    description = str(safe_metadata.get("description") or "").strip()
    authors = safe_metadata.get("authors") or []
    details = safe_metadata.get("author_details") or []
    if not isinstance(authors, list):
        authors = []
    if not isinstance(details, list):
        details = []
    cff_authors = _pkg_cff_author(details, authors)
    if not cff_authors:
        organization = safe_metadata.get("organization")
        cff_authors = [
            {"name": str(organization) if organization else "scikit-risk contributors"}
        ]
    created_date = _pkg_created_at_text(manifest)
    raw_date = str(safe_metadata.get("date") or "").strip()
    date_released = (
        raw_date
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date)
        else (created_date[:10] if created_date else None)
    )
    cff: dict[str, Any] = {
        "cff-version": "1.2.0",
        "message": (
            "If you use this model, its results or this reproducibility package, "
            "please cite it using the metadata below."
        ),
        "type": "software",
        "title": title,
        "authors": cff_authors,
        "version": str(safe_metadata.get("version") or package_version),
    }
    if description:
        cff["abstract"] = description
    organization = safe_metadata.get("organization")
    if organization:
        cff["publisher"] = {"name": str(organization)}
    if date_released:
        cff["date-released"] = date_released
    license_value = safe_metadata.get("license")
    if license_value:
        cff["license"] = str(license_value)
    keywords = safe_metadata.get("keywords") or []
    if keywords:
        cff["keywords"] = [str(item) for item in keywords]
    cff["identifiers"] = [
        {
            "type": "other",
            "value": str(manifest.get("model_hash") or "unavailable"),
            "description": "scikit-risk model SHA-256 hash",
        },
        {
            "type": "other",
            "value": str(manifest.get("result_checksum") or "unavailable"),
            "description": "scikit-risk simulation result checksum",
        },
    ]
    cff_text = yaml.safe_dump(
        _strict_json_value(cff),
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    )
    if not cff_text.endswith("\n"):
        cff_text += "\n"
    model_bibtex = _bibtex_from_bibliography(bibliography_section).strip()
    software_bibtex = (
        "@software{scikit_risk,\n"
        f"  title = {{scikit-risk}},\n"
        f"  author = {{qu4nt}},\n"
        f"  version = {{{package_version}}},\n"
        "  url = {https://github.com/qu4nt/scikit-risk}\n"
        "}\n"
    )
    bibtex_text = (
        f"{model_bibtex}\n\n{software_bibtex}" if model_bibtex else software_bibtex
    )
    year = date_released[:4] if date_released else ""
    author_text = "; ".join(str(item) for item in authors)
    if not author_text and organization:
        author_text = str(organization)
    recommended = (
        f"{author_text} ({year}). {title}"
        if author_text and year
        else (f"{author_text}. {title}" if author_text else title)
    )
    recommended += f" (Version {safe_metadata.get('version') or package_version})."
    recommended += " scikit-risk. https://github.com/qu4nt/scikit-risk"
    citations_payload = {
        "model": {
            "title": title,
            "description": description,
            "authors": [str(item) for item in authors],
            "author_details": sanitize_manifest_data(_strict_json_value(details)),
            "organization": organization,
            "version": safe_metadata.get("version"),
            "date": safe_metadata.get("date"),
            "license": safe_metadata.get("license"),
            "keywords": [str(item) for item in keywords],
            "model_hash": manifest.get("model_hash"),
            "result_checksum": manifest.get("result_checksum"),
        },
        "software": {
            "name": "scikit-risk",
            "version": package_version,
            "url": "https://github.com/qu4nt/scikit-risk",
            "authors": ["qu4nt"],
        },
        "recommended_citation": recommended,
        "citations": entries,
    }
    return (
        safe_metadata,
        bibliography_section,
        citations_payload,
        cff_text,
        bibtex_text,
        {
            "cff": cff,
            "recommended_citation": recommended,
            "citations": entries,
            "bibtex": bibtex_text,
        },
    )


def _pkg_format_cli_seed(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return json.dumps(_strict_json_value(value), sort_keys=True, ensure_ascii=False)


def _pkg_report_commands(
    *,
    manifest: Mapping[str, Any],
    archive_format: str,
    report_formats: Sequence[str],
    slug: str,
    include_report: bool = True,
) -> list[str]:
    run_command = "uv run skrisk run model/model.yaml --output reproduced/run"
    seed = manifest.get("seed")
    if seed is not None:
        run_command += f" --seed {_pkg_format_cli_seed(seed)}"
    nsim = manifest.get("nsim")
    if nsim is not None:
        run_command += f" --nsim {nsim}"
    sampler = manifest.get("sampling_method") or manifest.get("sampler")
    if sampler:
        run_command += f" --sampler {sampler}"
    run_config = manifest.get("run_config")
    if isinstance(run_config, Mapping) and run_config.get("chunk_size") is not None:
        run_command += f" --chunk-size {run_config['chunk_size']}"
    chunking = manifest.get("chunking")
    if isinstance(chunking, Mapping) and chunking.get("workers") not in (None, 1):
        run_command += f" --workers {chunking['workers']}"
    report_command = "uv run skrisk report model/model.yaml --output reproduced/report"
    if seed is not None:
        report_command += f" --seed {_pkg_format_cli_seed(seed)}"
    if nsim is not None:
        report_command += f" --nsim {nsim}"
    if sampler:
        report_command += f" --sampler {sampler}"
    if report_formats:
        report_command += f" --format {','.join(report_formats)}"
    export_command = (
        f"uv run skrisk export model/model.yaml --output "
        f"reproduced/{slug}-reproducibility"
        f"{_PACKAGE_ARCHIVE_SUFFIXES[archive_format]}"
    )
    if seed is not None:
        export_command += f" --seed {_pkg_format_cli_seed(seed)}"
    if nsim is not None:
        export_command += f" --nsim {nsim}"
    if sampler:
        export_command += f" --sampler {sampler}"
    export_command += f" --archive-format {archive_format}"
    if report_formats:
        export_command += f" --format {','.join(report_formats)}"
    if not include_report:
        export_command += " --no-report"
    export_command += " --overwrite"
    return [run_command, report_command, export_command]


def _pkg_render_readme(
    *,
    metadata: Mapping[str, Any],
    manifest: Mapping[str, Any],
    environment: Mapping[str, Any],
    input_payload: Mapping[str, Any],
    citations: Mapping[str, Any],
    archive_format: str,
    report_formats: Sequence[str],
    include_report: bool,
    report_rendered: Sequence[str],
    report_quarto_version: str | None,
    warnings: Sequence[str],
    slug: str,
    template_present: bool,
    model_dag: Mapping[str, Any] | None = None,
) -> str:
    safe_metadata = sanitize_manifest_data(_strict_json_value(metadata))
    title = str(safe_metadata.get("title") or "scikit-risk reproducibility package")
    description = str(safe_metadata.get("description") or "").strip()
    model_hash = str(manifest.get("model_hash") or "")
    result_checksum = str(manifest.get("result_checksum") or "")
    seed = manifest.get("seed")
    nsim = manifest.get("nsim")
    sampler = (
        manifest.get("sampling_method") or manifest.get("sampler") or "monte_carlo"
    )
    created_at = _pkg_created_at_text(manifest) or "unknown"
    package_version = _pkg_package_version()
    commands = _pkg_report_commands(
        manifest=manifest,
        archive_format=archive_format,
        report_formats=report_formats if include_report else (),
        slug=slug,
        include_report=include_report,
    )
    lines = [
        f"# Reproducibility package: {title}",
        "",
        "This archive is a self-contained, path-safe reproducibility package "
        "generated by scikit-risk. It contains the canonical portable model, "
        "run manifest, environment snapshot, input-data provenance, result "
        "tables/samples, Quarto report source and rendered report when "
        "requested, citation metadata and checksums.",
        "",
        "## Package identity",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Package | `{slug}` |",
        f"| Model hash | `{model_hash}` |",
        f"| Result checksum | `{result_checksum}` |",
        f"| Seed | `{_pkg_format_cli_seed(seed) or 'none'}` |",
        f"| Simulations (nsim) | `{nsim if nsim is not None else 'unknown'}` |",
        f"| Sampling method | `{sampler}` |",
        f"| Created (manifest) | `{created_at}` |",
        f"| scikit-risk version | `{package_version}` |",
        f"| Archive format | `{archive_format}` |",
        "",
    ]
    if description:
        lines.extend(["## Summary", "", description, ""])
    lines.extend(
        [
            "## Package layout",
            "",
            "All paths are relative to the extracted archive root.",
            "",
            "| Path | Contents |",
            "| --- | --- |",
            "| `README.md` | This reproduction guide. |",
            "| `package-manifest.json` | Package metadata, provenance and SHA-256 checksums for content files. |",
            "| `checksums.sha256` | SHA-256 checksum file covering every archive member except itself. |",
            "| `model/model.yaml` | Canonical portable model definition (the exact model used for replay). |",
            "| `manifest/run-manifest.json` | Versioned run manifest with seed, sampling, model hash, result checksums and provenance. |",
            "| `environment/environment.json` | Environment snapshot from the run manifest plus uv export metadata. |",
            "| `environment/requirements.txt` | Pinned requirements snapshot for a clean environment. |",
        ]
    )
    lock_copy = (environment.get("package_export") or {}).get("lockfile_copy") or {}
    if isinstance(lock_copy, Mapping) and lock_copy.get("copied"):
        lines.append(
            "| `uv.lock` | Pinned uv lockfile at the package root so strict replay discovers the recorded lock hash. |"
        )
        lines.append(
            "| `environment/uv.lock` | Copy of the pinned uv lockfile in the environment directory. |"
        )
    if (
        (environment.get("package_export") or {})
        .get("uv_export", {})
        .get("raw_output_file")
    ):
        lines.append(
            "| `environment/uv-export.txt` | Raw output of `uv export --frozen --no-hashes --no-emit-project`. |"
        )
    lines.extend(
        [
            "| `data/input-data.json` | Input node hashes, external file hashes and copy decisions. |",
            "| `results/summary.csv` | Summary statistics table. |",
            "| `results/risk_metrics.csv` | VaR/CVaR risk metrics table. |",
            "| `results/results.json` | JSON result summary, metadata and checksums. |",
        ]
    )
    if input_payload.get("package_export", {}).get("copied_files"):
        lines.append(
            "| `data/files/` | Copies of permitted external input data files. |"
        )
    if include_report:
        rendered = ", ".join(f"`report/report.{fmt}`" for fmt in report_formats)
        lines.extend(
            [
                f"| `report/` | Rendered report files: {rendered}. |",
                "| `report/report.json` | Versioned report data contract. |",
                "| `report/manifest.json` | Copy of the run manifest used by the report bundle. |",
                "| `report/references.bib` | BibTeX bibliography used by the report. |",
            ]
        )
    if isinstance(model_dag, Mapping) and model_dag.get("included"):
        lines.extend(
            [
                "| `report/model_dag.svg` | Print-friendly model DAG vector diagram (also `quarto-source` copy). |",
                "| `report/model_dag.png` | Deterministic raster fallback of the model DAG. |",
                "| `report/figures/model_dag.*` | Duplicate model DAG assets under the report figures directory. |",
            ]
        )
    if template_present:
        lines.append(
            "| `report/quarto-source/` | Complete Quarto project source, branding, sections, figures and bibliography. |"
        )
    lines.extend(
        [
            "| `CITATION.cff` | Citation File Format metadata for the model/package. |",
            "| `CITATION.bib` | BibTeX citations for the model and scikit-risk. |",
            "| `citations.json` | Structured citation metadata and recommended citation. |",
            "",
            "## Reproduce in a clean environment",
            "",
            "Extract the archive into an empty directory and run the commands below "
            "from the extracted package root. The environment snapshot records "
            "Python, platform, package versions and the `uv.lock` SHA-256 digest.",
            "",
            "### 1. Recreate the environment",
            "",
            "```bash",
            "uv venv .venv-repro",
            "uv pip install --python .venv-repro/bin/python -r environment/requirements.txt",
            "```",
            "",
            "If you have the original source checkout, the environment was also "
            "exported with:",
            "",
            "```bash",
            "uv export --frozen --no-hashes --no-emit-project",
            "```",
            "",
            "Environment snapshot: "
            f"Python `{(environment.get('python') or {}).get('version')}`, "
            f"platform `{environment.get('platform_string')}`, "
            f"uv lock hash `{environment.get('uv_lock_hash')}`.",
            "",
            "### 2. Verify deterministic replay",
            "",
            "With the currently installed scikit-risk environment:",
            "",
            "```bash",
            "uv run skrisk replay manifest/run-manifest.json --strict-environment",
            "```",
            "",
            "Or using the clean virtual environment created above:",
            "",
            "```bash",
            ".venv-repro/bin/skrisk replay manifest/run-manifest.json --strict-environment",
            "```",
            "",
            "The manifest records the packaged model path (`../model/model.yaml`) "
            "relative to its directory, so replay resolves `model/model.yaml` "
            "automatically. An explicit alternative is:",
            "",
            "```bash",
            "uv run skrisk replay manifest/run-manifest.json --model model/model.yaml --strict-environment",
            "```",
            "",
            "Expected output:",
            "",
            "```text",
            f"Replay verified: result checksum matches {result_checksum}.",
            "```",
            "",
            "For machine-readable verification:",
            "",
            "```bash",
            "uv run skrisk replay manifest/run-manifest.json --json",
            "```",
            "",
            'Expected JSON includes `"verified": true`, '
            f'`"model_hash_matches": true` and '
            f'`"result_checksum_actual": "{result_checksum}"`.',
            "",
            "### 3. Reproduce the simulation and tables",
            "",
            "```bash",
            commands[0],
            "```",
            "",
            "Expected outputs under `reproduced/run/`: `manifest.json` with "
            f"`result_checksum` `{result_checksum}`, `results.json`, "
            "`summary.csv` and `samples.csv`.",
            "",
        ]
    )
    archive_step = 5
    if include_report:
        lines.extend(
            [
                "### 4. Reproduce the Quarto report",
                "",
                "```bash",
                commands[1],
                "```",
                "",
                "Expected outputs under `reproduced/report/`: `report."
                + "`, `report.".join(report_formats)
                + "`, `report.json`, `manifest.json`, `model_dag.svg`, "
                "`model_dag.png`, `references.bib` and figures."
                + (
                    f" Quarto version recorded during export: `{report_quarto_version}`."
                    if report_quarto_version
                    else ""
                ),
                "",
            ]
        )
    else:
        archive_step = 4
    lines.extend(
        [
            f"### {archive_step}. Recreate this reproducibility archive",
            "",
            "```bash",
            commands[2],
            "```",
            "",
            "Expected output: a new archive whose `package-manifest.json` records "
            "the same model hash and result checksum. Use `--no-overwrite` "
            "(the default) to protect existing archives; pass `--overwrite` only "
            "when explicitly replacing a previous package.",
            "",
            "## Environment snapshot",
            "",
            f"- Python: `{(environment.get('python') or {}).get('implementation')} "
            f"{(environment.get('python') or {}).get('version')}`",
            f"- Platform: `{environment.get('platform_string')}`",
            f"- Lockfile SHA-256: `{environment.get('uv_lock_hash')}`",
            "- uv export command: `uv export --frozen --no-hashes --no-emit-project`",
            f"- uv export mode: `{((environment.get('package_export') or {}).get('uv_export') or {}).get('mode')}`",
            "",
            "The complete environment document is `environment/environment.json`; "
            "the exact dependency pins are in `environment/requirements.txt`.",
            "",
            "## Input data provenance",
            "",
        ]
    )
    package_export = input_payload.get("package_export")
    package_files = (
        package_export.get("files") if isinstance(package_export, Mapping) else None
    )
    if isinstance(package_files, list) and package_files:
        lines.extend(
            [
                "| Manifest path | Status | Archive path | SHA-256 |",
                "| --- | --- | --- | --- |",
            ]
        )
        for item in package_files:
            if not isinstance(item, Mapping):
                continue
            lines.append(
                "| `{}` | `{}` | `{}` | `{}` |".format(
                    item.get("manifest_path") or "",
                    item.get("status") or "",
                    item.get("archive_path") or "-",
                    item.get("sha256") or "-",
                )
            )
        lines.append("")
    else:
        lines.extend(
            [
                "No external input files were recorded in the manifest. Deterministic "
                "model input and distribution hashes are recorded in "
                "`data/input-data.json` and in `manifest/run-manifest.json`.",
                "",
            ]
        )
    lines.extend(
        [
            "## Citation metadata",
            "",
            f"Recommended citation: {citations.get('recommended_citation')}",
            "",
            "Citation metadata is provided in `CITATION.cff`, `CITATION.bib` and "
            "`citations.json`. The report bibliography is in "
            "`report/references.bib` when a report was rendered.",
            "",
        ]
    )
    if warnings:
        lines.extend(["## Packaging warnings", ""])
        lines.extend(f"- {warning}" for warning in warnings)
        lines.append("")
    lines.extend(
        [
            "## Academic appendix and consulting handover",
            "",
            f"- Cite model hash `{model_hash}` and result checksum `{result_checksum}` in manuscripts and engagement files.",
            "- Archive the package manifest and `checksums.sha256` alongside this README; verify members with `sha256sum -c checksums.sha256`.",
            "- The package never contains environment variables; secret-looking input filenames and oversized input files are skipped and recorded in `data/input-data.json`.",
            "- Files under `report/quarto-source/` can be opened directly in Quarto to restyle or re-render the deliverable without rerunning the simulation.",
            "",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def _pkg_walk_files(root: Path) -> dict[str, Path]:
    files: dict[str, Path] = {}
    for path in sorted(
        root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()
    ):
        if path.is_dir():
            continue
        relative = path.relative_to(root).as_posix()
        member = _validate_package_member_name(relative)
        if path.is_symlink() or not path.is_file():
            raise SerializationError(
                f"Refusing to package non-regular file or symlink: {relative!r}."
            )
        if member in files:
            raise SerializationError(f"Duplicate package member path: {member!r}.")
        files[member] = path
    return files


def _pkg_write_archive(
    root: Path,
    target: Path,
    *,
    archive_format: str,
    epoch: int,
) -> dict[str, str]:
    files = _pkg_walk_files(root)
    payloads = {member: files[member].read_bytes() for member in sorted(files)}
    temp_target = target.with_name(f".{target.name}.tmp")
    if temp_target.exists():
        temp_target.unlink()
    try:
        if archive_format == "zip":
            with zipfile.ZipFile(
                temp_target,
                mode="w",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            ) as archive:
                date_time = _pkg_zip_date_time(epoch)
                for member in sorted(payloads):
                    info = zipfile.ZipInfo(member, date_time=date_time)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.create_system = 3
                    info.external_attr = (0o100644 & 0xFFFF) << 16
                    archive.writestr(
                        info,
                        payloads[member],
                        compress_type=zipfile.ZIP_DEFLATED,
                        compresslevel=9,
                    )
        else:
            with temp_target.open("wb") as raw:
                if archive_format == "tar.gz":
                    gzip_handle = gzip.GzipFile(
                        filename="",
                        mode="wb",
                        fileobj=raw,
                        mtime=0,
                    )
                    tar_handle = tarfile.open(
                        fileobj=gzip_handle,
                        mode="w",
                        format=tarfile.PAX_FORMAT,
                    )
                else:
                    gzip_handle = None
                    tar_handle = tarfile.open(
                        fileobj=raw,
                        mode="w",
                        format=tarfile.PAX_FORMAT,
                    )
                try:
                    for member in sorted(payloads):
                        data = payloads[member]
                        info = tarfile.TarInfo(member)
                        info.size = len(data)
                        info.mtime = epoch
                        info.mode = 0o644
                        info.uid = 0
                        info.gid = 0
                        info.uname = ""
                        info.gname = ""
                        info.type = tarfile.REGTYPE
                        tar_handle.addfile(info, io.BytesIO(data))
                finally:
                    tar_handle.close()
                    if gzip_handle is not None:
                        gzip_handle.close()
        os.chmod(temp_target, 0o644)
        os.replace(temp_target, target)
    except Exception:
        if temp_target.exists():
            temp_target.unlink()
        raise
    final_checksums = {
        member: _pkg_sha256_file(root / Path(*member.split("/")))
        for member in sorted(payloads)
    }
    return final_checksums


def _pkg_finalize_package(
    root: Path,
    *,
    package_manifest: Mapping[str, Any],
    manifest: Mapping[str, Any],
) -> dict[str, Any]:
    files = _pkg_walk_files(root)
    content_entries = [
        {
            "path": member,
            "sha256": _pkg_sha256_file(path),
            "size": path.stat().st_size,
        }
        for member, path in sorted(files.items())
    ]
    content_checksums = {entry["path"]: entry["sha256"] for entry in content_entries}
    manifest_payload = {
        **package_manifest,
        "checksums_algorithm": "sha256",
        "excluded_from_checksums": list(_PACKAGE_CONTROL_FILES),
        "checksums": content_checksums,
        "files": content_entries,
    }
    _pkg_write_json(root, "package-manifest.json", manifest_payload)
    all_files = _pkg_walk_files(root)
    checksum_lines = [
        f"{_pkg_sha256_file(path)}  {member}"
        for member, path in sorted(all_files.items())
        if member != "checksums.sha256"
    ]
    _pkg_write_text(
        root,
        "checksums.sha256",
        "\n".join(checksum_lines) + "\n",
    )
    return _strict_json_value(manifest_payload)


def _pkg_read_archive(
    path: Path,
) -> tuple[str, dict[str, bytes], list[str]]:
    errors: list[str] = []
    members: dict[str, bytes] = {}
    archive_format = "zip"
    if zipfile.is_zipfile(path):
        import stat

        with zipfile.ZipFile(path, mode="r") as archive:
            for info in archive.infolist():
                raw_name = info.filename
                if raw_name.endswith("/") and info.is_dir():
                    name_for_check = raw_name.rstrip("/")
                    try:
                        _validate_package_member_name(name_for_check)
                    except SerializationError as exc:
                        errors.append(str(exc))
                    continue
                try:
                    name = _validate_package_member_name(raw_name)
                except SerializationError as exc:
                    errors.append(str(exc))
                    continue
                if name in members:
                    errors.append(f"Duplicate archive member: {name!r}.")
                    continue
                mode = (info.external_attr >> 16) & 0xFFFF
                if mode and stat.S_ISLNK(mode):
                    errors.append(f"Symlink archive member is not allowed: {name!r}.")
                    continue
                try:
                    members[name] = archive.read(info)
                except Exception as exc:
                    errors.append(f"Cannot read archive member {name!r}: {exc}")
    elif tarfile.is_tarfile(path):
        with path.open("rb") as raw:
            magic = raw.read(2)
        archive_format = "tar.gz" if magic == b"\x1f\x8b" else "tar"
        with tarfile.open(path, mode="r:*") as archive:
            for member in archive.getmembers():
                try:
                    name = _validate_package_member_name(member.name)
                except SerializationError as exc:
                    errors.append(str(exc))
                    continue
                if member.isdir():
                    continue
                if not member.isfile():
                    errors.append(
                        f"Non-regular or link archive member is not allowed: {name!r}."
                    )
                    continue
                if name in members:
                    errors.append(f"Duplicate archive member: {name!r}.")
                    continue
                extracted = archive.extractfile(member)
                if extracted is None:
                    errors.append(f"Cannot read archive member {name!r}.")
                    continue
                members[name] = extracted.read()
    else:
        raise SerializationError(
            f"Unsupported or corrupt reproducibility archive: {path}"
        )
    return archive_format, members, errors


def verify_reproducibility_package(archive_path: str | Path) -> dict[str, Any]:
    """Verify member path safety, control files and SHA-256 checksums.

    Parameters
    ----------
    archive_path : str or pathlib.Path
        Explicit ``.zip``, ``.tar`` or ``.tar.gz`` reproducibility package.

    Returns
    -------
    dict
        JSON-friendly verification report with ``valid``, ``errors``,
        ``files``, computed ``checksums`` and parsed ``package_manifest``.
        Unsafe paths, duplicate members, symlinks, missing control files and
        checksum mismatches are reported as errors.
    """
    path = Path(archive_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Reproducibility package not found: {path}")
    try:
        archive_format, members, errors = _pkg_read_archive(path)
    except (SerializationError, OSError, tarfile.TarError, zipfile.BadZipFile) as exc:
        return _strict_json_value(
            {
                "valid": False,
                "archive": str(path),
                "archive_format": _pkg_infer_archive_format(path),
                "files": [],
                "checksums": {},
                "package_manifest": None,
                "errors": [str(exc)],
            }
        )
    package_manifest: dict[str, Any] | None = None
    manifest_bytes = members.get("package-manifest.json")
    if manifest_bytes is None:
        errors.append("Missing package-manifest.json.")
    else:
        try:
            loaded = json.loads(manifest_bytes.decode("utf-8"))
            if isinstance(loaded, Mapping):
                package_manifest = dict(loaded)
            else:
                errors.append("package-manifest.json must contain a JSON object.")
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append(f"Invalid package-manifest.json: {exc}")
    checksums = {
        name: _pkg_sha256_bytes(payload) for name, payload in sorted(members.items())
    }
    content_names = set(members) - set(_PACKAGE_CONTROL_FILES)
    if package_manifest is not None:
        recorded = package_manifest.get("checksums")
        if not isinstance(recorded, Mapping):
            errors.append("package-manifest.json is missing a checksums mapping.")
        else:
            recorded_names = {str(name) for name in recorded}
            for missing in sorted(content_names - recorded_names):
                errors.append(
                    f"package-manifest.json does not list checksum for {missing!r}."
                )
            for extra in sorted(recorded_names - content_names):
                errors.append(f"package-manifest.json lists unknown member {extra!r}.")
            for name in sorted(content_names & recorded_names):
                if str(recorded.get(name)) != checksums.get(name):
                    errors.append(f"Checksum mismatch for {name!r}.")
    checksum_bytes = members.get("checksums.sha256")
    if checksum_bytes is None:
        errors.append("Missing checksums.sha256.")
    else:
        try:
            checksum_text = checksum_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"Invalid checksums.sha256 encoding: {exc}")
            checksum_text = ""
        checksum_entries: dict[str, str] = {}
        for line_number, line in enumerate(checksum_text.splitlines(), start=1):
            if not line.strip():
                continue
            match = re.match(r"^([0-9a-fA-F]{64})\s{2}(.+)$", line)
            if match is None:
                errors.append(
                    f"Malformed checksums.sha256 line {line_number}: {line!r}."
                )
                continue
            digest, raw_name = match.groups()
            try:
                member_name = _validate_package_member_name(raw_name)
            except SerializationError as exc:
                errors.append(str(exc))
                continue
            checksum_entries[member_name] = digest.lower()
        expected_checksum_names = set(members) - {"checksums.sha256"}
        for missing in sorted(expected_checksum_names - set(checksum_entries)):
            errors.append(f"checksums.sha256 does not list {missing!r}.")
        for extra in sorted(set(checksum_entries) - expected_checksum_names):
            errors.append(f"checksums.sha256 lists unknown member {extra!r}.")
        for name in sorted(expected_checksum_names & set(checksum_entries)):
            if checksum_entries[name] != checksums.get(name):
                errors.append(f"checksums.sha256 mismatch for {name!r}.")
    return _strict_json_value(
        {
            "valid": not errors,
            "archive": str(path),
            "archive_format": archive_format,
            "files": sorted(members),
            "checksums": checksums,
            "package_manifest": package_manifest,
            "errors": errors,
        }
    )


def extract_reproducibility_package(
    archive_path: str | Path,
    destination: str | Path,
    *,
    overwrite: bool = False,
) -> Path:
    """Safely extract a verified reproducibility package.

    Archive members are validated against absolute paths, ``..`` traversal,
    backslashes, duplicate names, links and checksum mismatches before any
    file is written. Existing non-empty destinations are protected unless
    ``overwrite=True`` is passed explicitly.

    Parameters
    ----------
    archive_path : str or pathlib.Path
        Explicit reproducibility archive path.
    destination : str or pathlib.Path
        Explicit extraction directory.
    overwrite : bool, default False
        Allow writing into a non-empty existing directory and replacing files.

    Returns
    -------
    pathlib.Path
        The extraction directory.
    """
    verification = verify_reproducibility_package(archive_path)
    if not verification.get("valid"):
        errors = verification.get("errors") or []
        raise SerializationError(
            "Refusing to extract unsafe or corrupt reproducibility package: "
            + "; ".join(str(item) for item in errors[:5])
        )
    source = Path(archive_path).expanduser()
    target_root = Path(destination).expanduser()
    if target_root.exists():
        if not target_root.is_dir():
            raise NotADirectoryError(
                f"Extraction destination is not a directory: {target_root}"
            )
        if any(target_root.iterdir()) and not overwrite:
            raise FileExistsError(
                f"Extraction destination is not empty: {target_root}; pass "
                "overwrite=True to replace files explicitly."
            )
    _archive_format, members, errors = _pkg_read_archive(source)
    if errors:
        raise SerializationError(
            "Refusing to extract archive with unsafe members: " + "; ".join(errors[:5])
        )
    target_root.mkdir(parents=True, exist_ok=True)
    resolved_root = target_root.resolve()
    for name in sorted(members):
        member = _validate_package_member_name(name)
        target = resolved_root / Path(*member.split("/"))
        resolved_target = target.resolve(strict=False)
        try:
            resolved_target.relative_to(resolved_root)
        except ValueError as exc:
            raise SerializationError(
                f"Archive member escapes extraction directory: {name!r}."
            ) from exc
        if resolved_target.exists() and not overwrite:
            raise FileExistsError(
                f"Extraction would overwrite existing file: {resolved_target}"
            )
        resolved_target.parent.mkdir(parents=True, exist_ok=True)
        resolved_target.write_bytes(members[name])
    return target_root


def _pkg_parse_format_arguments(
    *,
    format_value: str | None,
    formats_value: str | Sequence[str] | None,
    archive_format: str | None,
    report_formats: str | Sequence[str] | None,
) -> tuple[str | None, tuple[str, ...]]:
    from .reporting import _normalize_report_formats

    if format_value is not None and formats_value is not None:
        raise InvalidParameterError("Specify either format or formats, not both.")
    if format_value is not None and report_formats is not None:
        raise InvalidParameterError(
            "Specify either format/formats or report_formats, not both."
        )
    selected_format = formats_value if formats_value is not None else format_value
    report_tokens: list[str] = []
    selected_archive: str | None = None
    if selected_format is not None:
        if isinstance(selected_format, str):
            raw_tokens = [selected_format]
        elif isinstance(selected_format, Sequence) and not isinstance(
            selected_format, (bytes, bytearray)
        ):
            raw_tokens = [str(item) for item in selected_format]
        else:
            raise InvalidParameterError(
                "format/formats must be a string or a sequence of strings."
            )
        for item in raw_tokens:
            for raw_token in str(item).split(","):
                token = raw_token.strip().lower()
                if not token:
                    continue
                archive_token = _PACKAGE_ARCHIVE_ALIASES.get(token)
                if archive_token is not None:
                    if (
                        selected_archive is not None
                        and selected_archive != archive_token
                    ):
                        raise InvalidParameterError(
                            "Multiple archive formats were specified."
                        )
                    selected_archive = archive_token
                else:
                    report_tokens.append(token)
    if selected_archive is not None:
        if (
            archive_format is not None
            and _pkg_normalize_archive_format(archive_format) != selected_archive
        ):
            raise InvalidParameterError(
                "archive_format conflicts with a format/formats archive token."
            )
        if archive_format is None:
            archive_format = selected_archive
    normalized_archive = (
        _pkg_normalize_archive_format(archive_format)
        if archive_format is not None
        else None
    )
    if report_tokens:
        normalized_report = _normalize_report_formats(tuple(report_tokens))
    else:
        normalized_report = _normalize_report_formats(report_formats)
    if not normalized_report:
        raise InvalidParameterError("At least one report format is required.")
    return normalized_archive, normalized_report


def _pkg_copy_tree(source: Path, destination: Path) -> None:
    for path in sorted(
        source.rglob("*"),
        key=lambda item: item.relative_to(source).as_posix(),
    ):
        if path.is_dir():
            continue
        if path.is_symlink() or not path.is_file():
            raise SerializationError(
                f"Refusing to package non-regular report source file: {path}"
            )
        relative = path.relative_to(source).as_posix()
        _pkg_write_bytes(destination, relative, path.read_bytes())


def export_reproducibility_package(
    model: Any,
    result: Any,
    output_path: str | Path | None = None,
    *,
    output_dir: str | Path | None = None,
    manifest: Mapping[str, Any] | Any | None = None,
    metadata: Mapping[str, Any] | None = None,
    bibliography: Any | None = None,
    input_data_files: Mapping[str, str | Path] | Sequence[str | Path] | None = None,
    include_input_files: bool = True,
    max_input_file_bytes: int | None = 50 * 1024 * 1024,
    include_report: bool = True,
    report_formats: str | Sequence[str] | None = None,
    template_dir: str | Path | None = None,
    brand_file: str | Path | Mapping[str, Any] | None = None,
    pdf_engine: str | None = None,
    quarto: str | Path | None = None,
    timeout: float = 300.0,
    audience: str | None = None,
    sections: Sequence[str] | str | None = None,
    outputs: str | Sequence[str] | None = None,
    branding: Mapping[str, Any] | None = None,
    stoplight_thresholds: Sequence[float] | float | None = None,
    stoplight_tail: str | None = None,
    stoplight_labels: Sequence[str] | Mapping[str, str] | None = None,
    include_sensitivity: bool = True,
    include_figures: bool = True,
    include_model_dag: bool | None = None,
    model_dag: Mapping[str, Any] | bool | None = None,
    include_samples: bool = True,
    confidence_levels: Sequence[float] | float = (0.95,),
    risk_tail: str = "upper",
    labels: Mapping[str, str] | None = None,
    units: Mapping[str, str] | None = None,
    lockfile_path: str | Path | None = None,
    archive_format: str | None = None,
    format: str | None = None,
    formats: str | Sequence[str] | None = None,
    uv_executable: str = "uv",
    overwrite: bool = False,
) -> ReproducibilityPackageArtifacts:
    """Export a self-contained academic reproducibility package archive.

    The archive contains a canonical model YAML, run manifest, environment
    snapshot and ``uv export --frozen`` requirements/lockfile, input-data
    hashes and permitted input copies, result summary/sample/risk tables,
    Quarto report source and rendered report, README with exact reproduction
    commands, citation metadata and a checksummed package manifest. All
    members use safe relative paths; secrets/oversized input copies and
    overwrites are handled explicitly. Exporting the same precomputed
    ``result`` repeatedly produces deterministic metadata and archive bytes
    for fixed artifacts.

    Parameters
    ----------
    model : skrisk.model.Model
        Portable model that produced ``result``.
    result : skrisk.results.SimulationResult
        Precomputed simulation result; no simulation is run implicitly.
    output_path : str or pathlib.Path, optional
        Explicit archive file path (``.zip``, ``.tar`` or ``.tar.gz``). If an
        existing directory is supplied, an archive named
        ``<model-slug>-reproducibility.<ext>`` is created inside it.
    output_dir : str or pathlib.Path, optional
        Alias for ``output_path``. When supplied as a directory, the archive
        is created inside it.
    manifest : mapping or path, optional
        Run manifest to package. Defaults to ``result.run_manifest()``. The
        packaged copy records the model path ``../model/model.yaml`` so replay
        resolves the included model.
    metadata : mapping, optional
        Metadata overrides for report rendering and citation metadata.
    bibliography : path, mapping or sequence, optional
        Bibliography source used by the report and ``CITATION.bib``.
    input_data_files : mapping or sequence, optional
        Explicit external input files to copy when manifest paths cannot be
        resolved (or to map archive names to source paths).
    include_input_files : bool, default True
        Copy resolvable external input files matching manifest hashes. Missing,
        secret-looking, unsafe or oversized files are skipped with warnings.
    max_input_file_bytes : int or None, default 50 MiB
        Maximum input-file size to copy; None removes the limit.
    include_report : bool, default True
        Render a Quarto report and package its source. When False, only the
        packaged Quarto template source is included without rendering.
    report_formats : str or sequence of str, optional
        Rendered report formats (``html``, ``pdf``, ``docx``, ``all``;
        default ``html``). PDF uses Quarto's Typst engine unless
        ``pdf_engine`` selects LaTeX.
    template_dir, brand_file, pdf_engine, quarto, timeout
        Forwarded to :func:`skrisk.reporting.render_report`.
    audience, sections, outputs, branding, stoplight_thresholds,
    stoplight_tail, stoplight_labels, include_sensitivity, include_figures,
    include_model_dag, model_dag, confidence_levels, risk_tail, labels, units
        Forwarded to report/result generation. ``include_model_dag`` and
        ``model_dag`` also control packaged model DAG asset generation.
    include_samples : bool, default True
        Include ``results/samples.csv``; set False for very large runs.
    lockfile_path : str or pathlib.Path, optional
        Explicit ``uv.lock`` to copy/use for ``uv export --frozen``.
    archive_format : {"zip", "tar", "tar.gz"}, optional
        Archive format; inferred from ``output_path`` suffix or defaults to
        ``zip``.
    format, formats
        Optional convenience aliases accepting report formats and/or archive
        tokens (for example ``"zip"`` or ``"html,pdf"``).
    uv_executable : str, default "uv"
        uv executable used for environment export.
    overwrite : bool, default False
        Existing archives are protected unless explicitly set to True.

    Returns
    -------
    ReproducibilityPackageArtifacts
        Archive path, format, sorted members, checksums, package manifest and
        warnings.
    """
    if output_path is not None and output_dir is not None:
        raise InvalidParameterError(
            "Specify either output_path or output_dir, not both."
        )
    selected_output = output_path if output_path is not None else output_dir
    if selected_output is None:
        raise InvalidParameterError(
            "An explicit output_path or output_dir is required."
        )
    if output_dir is not None:
        raw_output = Path(os.fspath(output_dir)).expanduser()
        if raw_output.exists() and not raw_output.is_dir():
            raise NotADirectoryError(
                f"Archive output directory is not a directory: {raw_output}"
            )
        selected_output = raw_output
    if not isinstance(getattr(model, "_nodes", None), Mapping):
        raise InvalidParameterError(
            "export_reproducibility_package expects a Model as its first argument."
        )
    if not hasattr(result, "_values") or not callable(getattr(result, "summary", None)):
        raise InvalidParameterError(
            "export_reproducibility_package expects a SimulationResult as its second argument."
        )
    if max_input_file_bytes is not None and (
        isinstance(max_input_file_bytes, bool)
        or not isinstance(max_input_file_bytes, int)
        or max_input_file_bytes < 0
    ):
        raise InvalidParameterError(
            "max_input_file_bytes must be a non-negative integer or None."
        )
    if not isinstance(include_report, bool):
        raise InvalidParameterError("include_report must be a boolean.")
    if not isinstance(include_samples, bool):
        raise InvalidParameterError("include_samples must be a boolean.")
    if not isinstance(include_input_files, bool):
        raise InvalidParameterError("include_input_files must be a boolean.")
    if not isinstance(overwrite, bool):
        raise InvalidParameterError("overwrite must be a boolean.")
    if lockfile_path is not None and not isinstance(lockfile_path, (str, os.PathLike)):
        raise InvalidParameterError("lockfile_path must be a filesystem path.")
    if not isinstance(uv_executable, str) or not uv_executable.strip():
        raise InvalidParameterError("uv_executable must be a non-empty string.")
    manifest_source_path: Path | None = None
    if manifest is None:
        manifest_data = result.run_manifest()
    elif isinstance(manifest, (str, os.PathLike)):
        candidate = Path(os.fspath(manifest)).expanduser()
        if candidate.is_file():
            manifest_source_path = candidate.resolve()
        manifest_data = load_run_manifest(candidate)
    else:
        manifest_data = load_run_manifest(manifest)
    manifest_data = copy.deepcopy(manifest_data)
    if not isinstance(manifest_data.get("model"), Mapping):
        manifest_data["model"] = {
            "hash": manifest_data.get("model_hash"),
            "hash_algorithm": RESULT_CHECKSUM_ALGORITHM,
            "hash_kind": "unknown",
            "schema_version": manifest_data.get("schema_version"),
            "format_version": manifest_data.get("model_format_version"),
            "portable": False,
            "path": None,
        }
    model_hash = model_provenance(model).get("hash")
    expected_model_hash = manifest_data.get("model_hash")
    if expected_model_hash is None and isinstance(manifest_data.get("model"), Mapping):
        expected_model_hash = manifest_data["model"].get("hash")
    if (
        expected_model_hash is not None
        and model_hash is not None
        and str(expected_model_hash) != str(model_hash)
    ):
        raise InvalidParameterError(
            "Model hash does not match the run manifest; cannot build a "
            "reproducible package."
        )
    manifest_data["model"]["path"] = "../model/model.yaml"
    model_section = manifest_data.get("model")
    if isinstance(model_section, Mapping) and "model_hash" in manifest_data:
        manifest_data["model_hash"] = manifest_data.get("model_hash") or model_hash
    normalized_archive_format, normalized_report_formats = _pkg_parse_format_arguments(
        format_value=format,
        formats_value=formats,
        archive_format=archive_format,
        report_formats=report_formats,
    )
    try:
        model_metadata = (
            metadata
            if isinstance(metadata, Mapping)
            else (
                result.metadata
                if isinstance(getattr(result, "metadata", None), Mapping)
                else {}
            )
        )
    except Exception:
        model_metadata = {}
    source_metadata = dict(model_metadata)
    model_obj_metadata = getattr(model, "metadata", None)
    if isinstance(model_obj_metadata, Mapping):
        source_metadata = {**dict(model_obj_metadata), **source_metadata}
    slug = _pkg_slug(
        source_metadata.get("name") or source_metadata.get("title") or "scikit-risk"
    )
    target_archive, normalized_archive_format = _pkg_resolve_archive_target(
        selected_output,
        normalized_archive_format,
        slug=slug,
        directory_target=output_dir is not None,
    )
    if target_archive.exists() and not overwrite:
        raise FileExistsError(
            f"Reproducibility package already exists: {target_archive}; pass "
            "overwrite=True (or --overwrite) to replace it explicitly."
        )
    warnings: list[str] = []
    with tempfile.TemporaryDirectory(prefix="skrisk-repackage-") as temporary:
        temporary_root = Path(temporary)
        package_root = temporary_root / "package"
        package_root.mkdir(parents=True, exist_ok=True)
        report_stage = temporary_root / "report-stage"
        try:
            model_text = model.to_yaml()
        except Exception as exc:
            raise InvalidParameterError(
                f"Model cannot be serialized as portable YAML for a "
                f"reproducibility package: {exc}"
            ) from exc
        if not isinstance(model_text, str) or not model_text.strip():
            raise InvalidParameterError(
                "Model serialization produced empty YAML; cannot export package."
            )
        if not model_text.endswith("\n"):
            model_text += "\n"
        _pkg_write_text(package_root, "model/model.yaml", model_text)
        environment = _pkg_prepare_environment(
            manifest_data,
            package_root,
            model=model,
            manifest_path=manifest_source_path,
            lockfile_path=lockfile_path,
            uv_executable=uv_executable,
            warnings=warnings,
        )
        manifest_environment = copy.deepcopy(environment)
        manifest_environment.pop("package_export", None)
        manifest_data["environment"] = manifest_environment
        if manifest_environment.get("uv_lock_hash") is not None:
            manifest_data["uv_lock_hash"] = manifest_environment.get("uv_lock_hash")
        manifest_data["python_version"] = manifest_environment.get("python_version")
        manifest_data["packages"] = copy.deepcopy(
            manifest_environment.get("packages", {})
        )
        _pkg_write_json(
            package_root,
            "manifest/run-manifest.json",
            manifest_data,
        )
        input_payload = _pkg_collect_input_data(
            manifest_data,
            package_root,
            model=model,
            manifest_path=manifest_source_path,
            input_data_files=input_data_files,
            include_input_files=include_input_files,
            max_input_file_bytes=max_input_file_bytes,
            warnings=warnings,
        )
        from .export import export_results

        results_root = package_root / "results"
        exported = export_results(
            result,
            results_root,
            formats=("csv",),
            include_samples=include_samples,
            include_summary=True,
            include_risk_metrics=True,
            include_metadata=True,
            include_manifest=False,
            confidence_levels=confidence_levels,
            tail=risk_tail,
            labels=labels,
            units=units,
            overwrite=True,
        )
        metadata_path = exported.files.get("metadata.json")
        if metadata_path is not None and metadata_path.is_file():
            try:
                metadata_payload = json.loads(metadata_path.read_text(encoding="utf-8"))
                _pkg_write_json(
                    results_root,
                    "metadata.json",
                    sanitize_manifest_data(metadata_payload),
                )
            except (OSError, json.JSONDecodeError):
                pass
        summary_records = _strict_json_value(result.summary().to_records())
        risk_records = _strict_json_value(
            result.risk_metrics(
                confidence_levels=confidence_levels,
                tail=risk_tail,
                labels=labels,
                units=units,
            ).to_records()
        )
        results_payload = {
            "model_hash": manifest_data.get("model_hash") or model_hash,
            "result_checksum": manifest_data.get("result_checksum")
            or getattr(result, "result_checksum", None),
            "seed": manifest_data.get("seed"),
            "nsim": manifest_data.get("nsim"),
            "sampling_method": manifest_data.get("sampling_method"),
            "outputs": list(getattr(result, "output_names", ()) or ()),
            "nodes": list(result.keys()),
            "checksums": copy.deepcopy(manifest_data.get("result_checksums")),
            "metadata": sanitize_manifest_data(
                _strict_json_value(getattr(result, "metadata", {}) or {})
            ),
            "summary": summary_records,
            "risk_metrics": risk_records,
        }
        _pkg_write_json(package_root, "results/results.json", results_payload)
        report_artifacts = None
        report_quarto_version: str | None = None
        rendered_report_formats: tuple[str, ...] = ()
        template_present = False
        if include_report:
            from .reporting import render_report

            normalized_report_formats = tuple(normalized_report_formats)
            report_artifacts = render_report(
                model,
                result,
                report_stage,
                manifest=manifest_data,
                metadata=metadata,
                bibliography=bibliography,
                formats=normalized_report_formats,
                template_dir=template_dir,
                brand_file=brand_file,
                pdf_engine=pdf_engine,
                quarto=quarto,
                timeout=timeout,
                overwrite=True,
                keep_source=True,
                include_sensitivity=include_sensitivity,
                include_figures=include_figures,
                include_model_dag=include_model_dag,
                model_dag=model_dag,
                confidence_levels=confidence_levels,
                risk_tail=risk_tail,
                labels=labels,
                units=units,
                audience=audience,
                sections=sections,
                outputs=outputs,
                branding=branding,
                stoplight_thresholds=stoplight_thresholds,
                stoplight_tail=stoplight_tail,
                stoplight_labels=stoplight_labels,
            )
            rendered_report_formats = tuple(report_artifacts.rendered)
            report_quarto_version = report_artifacts.quarto_version
            for format_name, rendered_path in sorted(report_artifacts.rendered.items()):
                _pkg_write_bytes(
                    package_root,
                    f"report/{rendered_path.name}",
                    rendered_path.read_bytes(),
                )
            for source_path, member in (
                (report_artifacts.report_json, "report/report.json"),
                (report_artifacts.manifest_path, "report/manifest.json"),
                (report_artifacts.bibliography_path, "report/references.bib"),
            ):
                if source_path.is_file():
                    _pkg_write_bytes(
                        package_root,
                        member,
                        source_path.read_bytes(),
                    )
            figures_source = report_stage / "figures"
            if figures_source.is_dir():
                _pkg_copy_tree(figures_source, package_root / "report" / "figures")
            if (
                report_artifacts.project_dir is not None
                and report_artifacts.project_dir.is_dir()
            ):
                _pkg_copy_tree(
                    report_artifacts.project_dir,
                    package_root / "report" / "quarto-source",
                )
                template_present = True
        else:
            from .reporting import copy_report_template

            copy_report_template(
                package_root / "report" / "quarto-source",
                overwrite=True,
            )
            template_present = True
        model_dag_descriptor: dict[str, Any] | None = None
        model_dag_svg_bytes: bytes | None = None
        model_dag_png_bytes: bytes | None = None
        if report_artifacts is not None:
            try:
                report_contract_payload = json.loads(
                    report_artifacts.report_json.read_text(encoding="utf-8")
                )
            except (OSError, json.JSONDecodeError):
                report_contract_payload = {}
            descriptor = report_contract_payload.get("model_dag")
            if isinstance(descriptor, Mapping):
                model_dag_descriptor = copy.deepcopy(dict(descriptor))
            if (
                report_artifacts.model_dag_svg is not None
                and report_artifacts.model_dag_svg.is_file()
            ):
                model_dag_svg_bytes = report_artifacts.model_dag_svg.read_bytes()
            if (
                report_artifacts.model_dag_png is not None
                and report_artifacts.model_dag_png.is_file()
            ):
                model_dag_png_bytes = report_artifacts.model_dag_png.read_bytes()
        if model_dag_svg_bytes is None or model_dag_png_bytes is None:
            from .dag import build_model_dag, render_model_dag
            from .reporting import (
                _build_model_dag_descriptor,
                _parse_brand_document,
                _resolve_model_dag_config,
            )

            merged_for_dag = copy.deepcopy(dict(getattr(model, "metadata", {}) or {}))
            if isinstance(metadata, Mapping):
                merged_for_dag.update(copy.deepcopy(dict(metadata)))
            dag_branding: dict[str, Any] = (
                copy.deepcopy(dict(branding)) if isinstance(branding, Mapping) else {}
            )
            if brand_file is not None:
                _brand_quarto, brand_report_options, _brand_base = (
                    _parse_brand_document(brand_file)
                )
                dag_branding.update(brand_report_options)
            config = _resolve_model_dag_config(
                model,
                {"title": merged_for_dag.get("title"), "raw": merged_for_dag},
                dag_branding,
                include_model_dag=include_model_dag,
                model_dag=model_dag,
            )
            if model_dag_descriptor is None:
                model_dag_descriptor = _build_model_dag_descriptor(
                    model,
                    merged_for_dag,
                    config,
                    manifest_data=manifest_data,
                )
            if bool((model_dag_descriptor or {}).get("enabled", True)):
                dag_title = str(
                    (model_dag_descriptor or {}).get("title")
                    or merged_for_dag.get("title")
                    or "Model DAG"
                )
                dag = build_model_dag(
                    model,
                    report=model.validate(),
                    title=dag_title,
                )
                theme = str((model_dag_descriptor or {}).get("theme") or "light")
                show_params = bool(
                    (model_dag_descriptor or {}).get("show_params", True)
                )
                compact = bool((model_dag_descriptor or {}).get("compact", False))
                include_validation = bool(
                    (model_dag_descriptor or {}).get("include_validation", True)
                )
                if model_dag_svg_bytes is None:
                    rendered_svg = render_model_dag(
                        dag,
                        format="svg",
                        theme=theme,
                        show_params=show_params,
                        compact=compact,
                        include_validation=include_validation,
                    )
                    model_dag_svg_bytes = (
                        rendered_svg.encode("utf-8")
                        if isinstance(rendered_svg, str)
                        else rendered_svg
                    )
                if model_dag_png_bytes is None:
                    rendered_png = render_model_dag(
                        dag,
                        format="png",
                        theme=theme,
                        show_params=show_params,
                        compact=compact,
                        include_validation=include_validation,
                    )
                    model_dag_png_bytes = (
                        rendered_png.encode("utf-8")
                        if isinstance(rendered_png, str)
                        else rendered_png
                    )
        model_dag_included = bool(
            isinstance(model_dag_descriptor, Mapping)
            and bool(model_dag_descriptor.get("enabled", True))
            and model_dag_svg_bytes is not None
            and model_dag_png_bytes is not None
        )
        if model_dag_included:
            assert model_dag_svg_bytes is not None
            assert model_dag_png_bytes is not None
            _pkg_write_bytes(
                package_root,
                "report/model_dag.svg",
                model_dag_svg_bytes,
            )
            _pkg_write_bytes(
                package_root,
                "report/model_dag.png",
                model_dag_png_bytes,
            )
            _pkg_write_bytes(
                package_root,
                "report/figures/model_dag.svg",
                model_dag_svg_bytes,
            )
            _pkg_write_bytes(
                package_root,
                "report/figures/model_dag.png",
                model_dag_png_bytes,
            )
            if template_present:
                _pkg_write_bytes(
                    package_root,
                    "report/quarto-source/model_dag.svg",
                    model_dag_svg_bytes,
                )
                _pkg_write_bytes(
                    package_root,
                    "report/quarto-source/model_dag.png",
                    model_dag_png_bytes,
                )
        model_dag_summary: dict[str, Any] = {
            "included": model_dag_included,
            "svg": "report/model_dag.svg" if model_dag_included else None,
            "png": "report/model_dag.png" if model_dag_included else None,
            "title": (model_dag_descriptor or {}).get("title"),
            "caption": (model_dag_descriptor or {}).get("caption"),
            "alt_text": (model_dag_descriptor or {}).get("alt_text"),
            "node_count": (model_dag_descriptor or {}).get("node_count"),
            "edge_count": (model_dag_descriptor or {}).get("edge_count"),
            "legend": copy.deepcopy(
                list((model_dag_descriptor or {}).get("legend") or [])
            ),
        }
        environment["package_export"]["tools"]["quarto"] = report_quarto_version
        _pkg_write_json(
            package_root,
            "environment/environment.json",
            environment,
        )
        (
            safe_metadata,
            _bibliography_section,
            citations_payload,
            cff_text,
            bibtex_text,
            _citation_summary,
        ) = _pkg_build_citations(
            model,
            result,
            metadata=metadata,
            bibliography=bibliography,
            manifest=manifest_data,
        )
        _pkg_write_text(package_root, "CITATION.cff", cff_text)
        _pkg_write_text(package_root, "CITATION.bib", bibtex_text)
        _pkg_write_json(package_root, "citations.json", citations_payload)
        readme_text = _pkg_render_readme(
            metadata=safe_metadata,
            manifest=manifest_data,
            environment=environment,
            input_payload=input_payload,
            citations=citations_payload,
            archive_format=normalized_archive_format,
            report_formats=normalized_report_formats if include_report else (),
            include_report=include_report,
            report_rendered=rendered_report_formats,
            report_quarto_version=report_quarto_version,
            warnings=warnings,
            slug=slug,
            template_present=template_present,
            model_dag=model_dag_summary,
        )
        _pkg_write_text(package_root, "README.md", readme_text)
        environment_summary = {
            "python_version": environment.get("python_version"),
            "platform_string": environment.get("platform_string"),
            "uv_lock_hash": environment.get("uv_lock_hash"),
            "uv_export_mode": (
                (environment.get("package_export") or {}).get("uv_export") or {}
            ).get("mode"),
        }
        report_summary = {
            "included": bool(include_report),
            "rendered": bool(report_artifacts is not None),
            "formats": (list(normalized_report_formats) if include_report else []),
            "rendered_formats": list(rendered_report_formats),
            "quarto_version": report_quarto_version,
            "source_template": "report/quarto-source" if template_present else None,
            "model_dag": model_dag_summary,
        }
        package_manifest_base = {
            "kind": REPRODUCIBILITY_PACKAGE_KIND,
            "format_version": REPRODUCIBILITY_PACKAGE_VERSION,
            "generated_by": {
                "package": "scikit-risk",
                "version": _pkg_package_version(),
            },
            "package": {
                "name": slug,
                "title": safe_metadata.get("title"),
                "description": safe_metadata.get("description"),
                "authors": safe_metadata.get("authors"),
                "organization": safe_metadata.get("organization"),
                "version": safe_metadata.get("version"),
                "date": safe_metadata.get("date"),
                "created_at": _pkg_created_at_text(manifest_data),
            },
            "model": {
                "hash": manifest_data.get("model_hash") or model_hash,
                "format_version": manifest_data.get("model_format_version"),
                "schema_version": manifest_data.get("schema_version"),
                "path": "model/model.yaml",
            },
            "run": {
                "manifest": "manifest/run-manifest.json",
                "seed": manifest_data.get("seed"),
                "nsim": manifest_data.get("nsim"),
                "sampling_method": manifest_data.get("sampling_method"),
                "result_checksum": manifest_data.get("result_checksum"),
                "rng_scheme_version": manifest_data.get("rng_scheme_version"),
            },
            "environment": environment_summary,
            "input_data": {
                "file": "data/input-data.json",
                "included_files": (input_payload.get("package_export") or {}).get(
                    "copied_files", []
                ),
                "skipped_files": (input_payload.get("package_export") or {}).get(
                    "skipped_files", []
                ),
                "hash_count": len(
                    (
                        input_payload.get("hashes")
                        if isinstance(input_payload.get("hashes"), Mapping)
                        else {}
                    )
                ),
            },
            "results": {
                "summary": "results/summary.csv",
                "samples": "results/samples.csv" if include_samples else None,
                "risk_metrics": "results/risk_metrics.csv",
                "metadata": "results/metadata.json",
                "results_json": "results/results.json",
            },
            "report": report_summary,
            "citations": {
                "cff": "CITATION.cff",
                "bibtex": "CITATION.bib",
                "json": "citations.json",
                "recommended_citation": citations_payload.get("recommended_citation"),
            },
            "archive": {
                "format": normalized_archive_format,
                "source_date_epoch": _pkg_archive_epoch(manifest_data),
            },
            "warnings": list(warnings),
        }
        finalized_manifest = _pkg_finalize_package(
            package_root,
            package_manifest=package_manifest_base,
            manifest=manifest_data,
        )
        target_archive.parent.mkdir(parents=True, exist_ok=True)
        if target_archive.exists() and not overwrite:
            raise FileExistsError(
                f"Reproducibility package already exists: {target_archive}; pass "
                "overwrite=True (or --overwrite) to replace it explicitly."
            )
        epoch = _pkg_archive_epoch(manifest_data)
        _pkg_write_archive(
            package_root,
            target_archive,
            archive_format=normalized_archive_format,
            epoch=epoch,
        )
        files_map = _pkg_walk_files(package_root)
        final_checksums = {
            member: _pkg_sha256_file(path) for member, path in sorted(files_map.items())
        }
        return ReproducibilityPackageArtifacts(
            output_dir=target_archive.parent,
            archive_path=target_archive,
            archive_format=normalized_archive_format,
            files=tuple(sorted(final_checksums)),
            checksums=final_checksums,
            package_manifest=finalized_manifest,
            warnings=tuple(warnings),
        )


build_reproducibility_package = export_reproducibility_package
