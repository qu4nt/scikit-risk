"""Optional local-first NiceGUI application shell for scikit-risk.

The UI package is an optional presentation layer. Importing :mod:`skrisk.ui`
does not require NiceGUI until the application or launcher is used; install
the optional dependencies with ``uv sync --extra ui``.
"""

from __future__ import annotations

import importlib.util
import ipaddress
from pathlib import Path
from typing import Any

from ..exceptions import InvalidParameterError
from .branding import UI_LOGO_PATH

__all__ = [
    "DEFAULT_UI_HOST",
    "DEFAULT_UI_PORT",
    "UiBindingError",
    "UiDependencyError",
    "build_ui",
    "ensure_available",
    "is_available",
    "is_loopback_host",
    "launch_ui",
    "resolve_bind_address",
]

DEFAULT_UI_HOST = "127.0.0.1"
DEFAULT_UI_PORT = 8080

_NICEGUI_GUIDANCE = (
    "NiceGUI is required for `skrisk ui`. Install the optional UI extra with "
    "`uv sync --extra ui` (or `pip install 'scikit-risk[ui]'`) and try again."
)
_NATIVE_GUIDANCE = (
    "Native window mode requires the optional pywebview dependency. "
    "Install it in the project environment with `uv add pywebview` "
    "(or `pip install pywebview`) and try again."
)


class UiDependencyError(RuntimeError):
    """Raised when the optional NiceGUI UI dependencies are unavailable."""


class UiBindingError(InvalidParameterError):
    """Raised when a UI server host binding is invalid or unsafe."""


def is_available() -> bool:
    """Return whether the optional NiceGUI dependency is importable."""
    return importlib.util.find_spec("nicegui") is not None


def ensure_available() -> None:
    """Raise :class:`UiDependencyError` with install guidance if NiceGUI is absent."""
    if not is_available():
        raise UiDependencyError(_NICEGUI_GUIDANCE)


def _require_nicegui() -> None:
    ensure_available()


def is_loopback_host(host: str) -> bool:
    """Return whether ``host`` is a local loopback address or hostname."""
    if not isinstance(host, str):
        return False
    candidate = host.strip()
    if not candidate:
        return False
    if candidate.lower() == "localhost":
        return True
    if candidate.startswith("[") and candidate.endswith("]"):
        candidate = candidate[1:-1]
    try:
        return ipaddress.ip_address(candidate).is_loopback
    except ValueError:
        return False


def resolve_bind_address(
    host: str | None = None,
    *,
    allow_remote: bool = False,
) -> str:
    """Validate a UI bind host, defaulting to local loopback only.

    Parameters
    ----------
    host : str, optional
        Bind host name or IP address. Defaults to ``"127.0.0.1"``.
    allow_remote : bool, default False
        Explicit opt-in required for non-loopback bind addresses such as
        ``0.0.0.0`` or a LAN interface address.

    Returns
    -------
    str
        Normalized host string suitable for ``ui.run(host=...)``.

    Raises
    ------
    UiBindingError
        If ``host`` is malformed or non-loopback without ``allow_remote=True``.
    """
    candidate = DEFAULT_UI_HOST if host is None else str(host).strip()
    if not candidate:
        raise UiBindingError("UI bind host must be a non-empty hostname or IP address.")
    if any(character.isspace() for character in candidate) or any(
        token in candidate for token in ("://", "/", "\\")
    ):
        raise UiBindingError(f"Invalid UI bind host {host!r}.")
    if candidate.startswith("[") and candidate.endswith("]"):
        bracketed = candidate[1:-1]
        try:
            ipaddress.ip_address(bracketed)
        except ValueError as exc:
            raise UiBindingError(f"Invalid UI bind host {host!r}.") from exc
        candidate = bracketed
    if is_loopback_host(candidate):
        return candidate
    if not allow_remote:
        raise UiBindingError(
            f"Refusing to bind the UI to non-loopback host {candidate!r}. "
            "Localhost (127.0.0.1) is the default; pass --allow-remote explicitly "
            "to expose the app on the network."
        )
    try:
        ipaddress.ip_address(candidate)
    except ValueError as exc:
        raise UiBindingError(
            f"Remote UI bind host must be an explicit IP address; got {host!r}."
        ) from exc
    return candidate


def build_ui(
    workspace_root: str | Path | None = None,
    *,
    service: Any | None = None,
    state: Any | None = None,
) -> Any:
    """Build and register the NiceGUI application shell pages.

    Parameters
    ----------
    workspace_root : str or pathlib.Path, optional
        Workspace directory confining model/input/output paths. Defaults to
        the current working directory.
    service : ApplicationService, optional
        Preconfigured application service instance. When omitted a service is
        created for ``workspace_root``.
    state : UIState, optional
        Prebuilt shell state object (primarily for tests/embedding).

    Returns
    -------
    UIState
        Shared application shell state.
    """
    _require_nicegui()
    try:
        from .app import build_ui as _build_nicegui_ui
    except ImportError as exc:  # pragma: no cover - broken optional install
        raise UiDependencyError(_NICEGUI_GUIDANCE) from exc
    return _build_nicegui_ui(workspace_root, service=service, state=state)


def launch_ui(
    *,
    host: str | None = None,
    port: int = DEFAULT_UI_PORT,
    allow_remote: bool = False,
    workspace_root: str | Path | None = None,
    service: Any | None = None,
    show: bool = True,
    reload: bool = False,
    title: str = "scikit-risk · Monte Carlo workbench",
    native: bool = False,
    window_size: tuple[int, int] | None = None,
) -> Any:
    """Launch the local NiceGUI application shell.

    The server binds to ``127.0.0.1`` by default. Non-loopback hosts require
    ``allow_remote=True`` explicitly.

    Parameters
    ----------
    host : str, optional
        Bind host; defaults to ``"127.0.0.1"``.
    port : int, default 8080
        TCP port in the range 1–65535.
    allow_remote : bool, default False
        Explicit opt-in for exposing the app on non-loopback interfaces.
    workspace_root : str or pathlib.Path, optional
        Workspace directory confining UI file operations.
    service : ApplicationService, optional
        Optional prebuilt application service instance.
    show : bool, default True
        Automatically open the default browser tab.
    reload : bool, default False
        Enable NiceGUI auto-reload (normally disabled for the CLI).
    title : str
        Browser/page title prefix.
    native : bool, default False
        Open the UI in an optional native desktop window using NiceGUI native
        mode and pywebview. Requires a loopback host and pywebview installed.
    window_size : tuple of int, optional
        Native window ``(width, height)`` in pixels; implies ``native=True``.

    Returns
    -------
    UIState
        The shell state after server shutdown (useful for embedding/tests).
    """
    normalized_host = resolve_bind_address(host, allow_remote=allow_remote)
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise InvalidParameterError("UI port must be an integer between 1 and 65535.")
    if window_size is not None:
        if (
            not isinstance(window_size, (tuple, list))
            or len(window_size) != 2
            or any(
                isinstance(item, bool) or not isinstance(item, int) or item <= 0
                for item in window_size
            )
        ):
            raise InvalidParameterError(
                "window_size must be a pair of positive integers (width, height)."
            )
        window_size = (int(window_size[0]), int(window_size[1]))
        native = True
    if native and not is_loopback_host(normalized_host):
        raise UiBindingError(
            "Native window mode requires a loopback host such as 127.0.0.1."
        )
    _require_nicegui()
    if native and importlib.util.find_spec("webview") is None:
        raise UiDependencyError(_NATIVE_GUIDANCE)
    try:
        from nicegui import ui
    except ImportError as exc:  # pragma: no cover - broken optional install
        raise UiDependencyError(_NICEGUI_GUIDANCE) from exc
    state = build_ui(workspace_root, service=service)
    try:
        run_options: dict[str, Any] = {
            "root": state.root_page,
            "host": normalized_host,
            "port": port,
            "title": title,
            "favicon": str(UI_LOGO_PATH),
            "show": bool(show),
            "reload": bool(reload),
            "dark": False,
            "show_welcome_message": False,
            "uvicorn_logging_level": "warning",
        }
        if native:
            run_options["native"] = True
            if window_size is not None:
                run_options["window_size"] = window_size
        ui.run(**run_options)
    except KeyboardInterrupt:
        pass
    return state
