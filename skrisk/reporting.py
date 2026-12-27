"""Versioned report data bundle and Quarto report rendering.

The reporting layer converts a :class:`~skrisk.model.Model`, an already
computed :class:`~skrisk.results.SimulationResult` and a run manifest into a
versioned, JSON-safe report data contract.  It never re-runs simulations:
summary, risk, sensitivity and figure data are derived from the supplied
result values and manifest, and scenario tables must be supplied as a
precomputed scenario comparison.

Rendering copies the packaged Quarto project template into a temporary staging
directory, materializes the bundle (JSON, manifest, figures and bibliography)
there, invokes the external ``quarto`` CLI headlessly, and publishes artifacts
to an explicit output directory.  The current working directory is never
modified implicitly.  Quarto is an external binary, not a uv-managed Python
package.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as distribution_version
from importlib.resources import files as resource_files
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from .dag import ModelDAG, build_model_dag, render_model_dag
from .distributions import Distribution
from .exceptions import InvalidParameterError, SerializationError
from .reproducibility import _strict_json_value, load_run_manifest

__all__ = [
    "ACADEMIC_REPORT_SECTION_IDS",
    "MIN_QUARTO_VERSION",
    "REPORT_AUDIENCE_PRESETS",
    "REPORT_BUNDLE_FILENAME",
    "REPORT_BUNDLE_KIND",
    "REPORT_BUNDLE_VERSION",
    "REPORT_SECTION_IDS",
    "REPORT_TEMPLATE_NAMES",
    "SUPPORTED_REPORT_FORMATS",
    "ReportArtifacts",
    "ReportBundle",
    "build_report_bundle",
    "copy_report_template",
    "find_quarto",
    "load_report_bundle",
    "quarto_version",
    "render_report",
    "render_report_bundle",
    "write_report_bundle",
]

REPORT_BUNDLE_KIND = "skrisk.report-bundle"
REPORT_BUNDLE_VERSION = 1
REPORT_BUNDLE_FILENAME = "report.json"
_REPORT_MANIFEST_FILENAME = "manifest.json"
_REPORT_BIBLIOGRAPHY_FILENAME = "references.bib"
_REPORT_CSL_FILENAME = "citation-style.csl"
_MODEL_DAG_SVG_FILENAME = "model_dag.svg"
_MODEL_DAG_PNG_FILENAME = "model_dag.png"
_MODEL_DAG_SVG_PATH = _MODEL_DAG_SVG_FILENAME
_MODEL_DAG_PNG_PATH = _MODEL_DAG_PNG_FILENAME
_MODEL_DAG_FIGURE_SVG_PATH = f"figures/{_MODEL_DAG_SVG_FILENAME}"
_MODEL_DAG_FIGURE_PNG_PATH = f"figures/{_MODEL_DAG_PNG_FILENAME}"
_DEFAULT_MODEL_DAG_CONFIG: dict[str, Any] = {
    "enabled": True,
    "theme": "light",
    "show_params": True,
    "compact": False,
    "include_validation": True,
    "title": None,
    "caption": None,
    "alt_text": None,
}
_MODEL_DAG_NODE_COLOR_NAMES = {
    "input": "blue",
    "distribution": "purple",
    "formula": "teal",
    "operation": "indigo",
    "output": "orange",
    "missing": "red",
}
_TEMPLATE_RESOURCES = {
    "report": ("templates", "quarto", "report"),
    "academic": ("templates", "quarto", "academic"),
}
REPORT_TEMPLATE_NAMES = ("report", "academic")
_REQUIRED_CONTRACT_SECTIONS = (
    "kind",
    "format_version",
    "generated_by",
    "metadata",
    "model",
    "run",
    "tables",
    "figures",
    "bibliography",
    "provenance",
)
SUPPORTED_REPORT_FORMATS = ("html", "pdf", "docx")
MIN_QUARTO_VERSION = "1.6.0"
REPORT_SECTION_IDS = (
    "cover",
    "executive_summary",
    "scope_methodology",
    "assumptions",
    "data_provenance",
    "model_dag",
    "distributions",
    "correlations",
    "convergence",
    "summary",
    "risk_metrics",
    "sensitivity",
    "scenarios",
    "figures",
    "provenance",
    "appendices",
    "bibliography",
)
ACADEMIC_REPORT_SECTION_IDS = (
    "introduction",
    "methods",
    "model_dag",
    "results",
    "discussion",
    "conclusions",
    "appendices",
    "bibliography",
)
REPORT_AUDIENCE_PRESETS = {
    "consulting": REPORT_SECTION_IDS,
    "technical": tuple(
        section for section in REPORT_SECTION_IDS if section != "executive_summary"
    ),
    "academic": ACADEMIC_REPORT_SECTION_IDS,
}
_SECTION_FILES = {
    "cover": "cover.qmd",
    "executive_summary": "executive_summary.qmd",
    "scope_methodology": "scope_methodology.qmd",
    "assumptions": "assumptions.qmd",
    "data_provenance": "data_provenance.qmd",
    "model_dag": "model_dag.qmd",
    "distributions": "distributions.qmd",
    "correlations": "correlations.qmd",
    "convergence": "convergence.qmd",
    "summary": "summary.qmd",
    "risk_metrics": "risk_metrics.qmd",
    "sensitivity": "sensitivity.qmd",
    "scenarios": "scenarios.qmd",
    "figures": "figures.qmd",
    "provenance": "provenance.qmd",
    "appendices": "appendices.qmd",
    "bibliography": "bibliography.qmd",
    "introduction": "introduction.qmd",
    "methods": "methods.qmd",
    "results": "results.qmd",
    "discussion": "discussion.qmd",
    "conclusions": "conclusions.qmd",
}
_SECTION_ALIASES = {
    "cover": "cover",
    "title": "cover",
    "executive_summary": "executive_summary",
    "executive": "executive_summary",
    "summary_executive": "executive_summary",
    "scope_methodology": "scope_methodology",
    "scope": "scope_methodology",
    "methodology": "scope_methodology",
    "assumptions": "assumptions",
    "limitations": "assumptions",
    "data_provenance": "data_provenance",
    "data": "data_provenance",
    "provenance_data": "data_provenance",
    "model_dag": "model_dag",
    "dag": "model_dag",
    "model_graph": "model_dag",
    "model_structure": "model_dag",
    "structure": "model_dag",
    "distributions": "distributions",
    "model_specification": "distributions",
    "correlations": "correlations",
    "convergence": "convergence",
    "summary": "summary",
    "results": "summary",
    "results_summary": "summary",
    "risk_metrics": "risk_metrics",
    "risk": "risk_metrics",
    "stoplight": "risk_metrics",
    "sensitivity": "sensitivity",
    "tornado": "sensitivity",
    "scenarios": "scenarios",
    "figures": "figures",
    "plots": "figures",
    "provenance": "provenance",
    "reproducibility": "provenance",
    "appendices": "appendices",
    "appendix": "appendices",
    "bibliography": "bibliography",
    "references": "bibliography",
    "citations": "bibliography",
}
_ACADEMIC_SECTION_ALIASES = {
    **_SECTION_ALIASES,
    "introduction": "introduction",
    "intro": "introduction",
    "background": "introduction",
    "methods": "methods",
    "methodology": "methods",
    "method": "methods",
    "results": "results",
    "result": "results",
    "findings": "results",
    "discussion": "discussion",
    "conclusions": "conclusions",
    "conclusion": "conclusions",
}
_QUARTO_BRAND_KEYS = {"meta", "logo", "color", "typography", "defaults"}
_DEFAULT_BRANDING: dict[str, Any] = {
    "name": "scikit-risk",
    "logo": None,
    "logo_alt": "scikit-risk logo",
    "logo_width": "18%",
    "colors": {
        "primary": "#ef3332",
        "secondary": "#fe9506",
        "accent": "#05071e",
        "muted": "#6c757d",
    },
    "typography": {},
    "contact": {},
    "footer": None,
    "classification": None,
}
_PACKAGED_TEMPLATE_REPORT_DEFAULTS: dict[str, Any] = {
    "logo": "logo.png",
    "logo_alt": "scikit-risk logo",
    "logo_width": "18%",
    "footer": "Generated with scikit-risk.",
}
_MIN_QUARTO_VERSION_TUPLE = (1, 6, 0)
_SUPPORTED_FORMATS = {"html": ".html", "pdf": ".pdf", "docx": ".docx"}
_PDF_ENGINE_ALIASES = {
    "typst": "typst",
    "latex": "latex",
    "xelatex": "xelatex",
    "lualatex": "lualatex",
    "tectonic": "tectonic",
    "pdflatex": "pdflatex",
}
_QUARTO_INSTALL_GUIDANCE = (
    "Quarto is an external binary and is not installed by uv or pip. "
    "Install it from https://quarto.org/docs/get-started/ and ensure the "
    "'quarto' executable is on PATH (or pass quarto='/path/to/quarto')."
)
_TYPST_INSTALL_GUIDANCE = (
    "PDF rendering with Quarto's Typst engine requires the external 'typst' "
    "CLI, which is not installed by uv or pip. Install Typst from "
    "https://github.com/typst/typst/releases and ensure 'typst' is on PATH, "
    "or pass pdf_engine='latex' with a LaTeX installation."
)
_JUPYTER_INSTALL_GUIDANCE = (
    "Executable academic manuscript rendering requires a Jupyter kernel in the "
    "active project Python environment (ipykernel and the jupyter executable). "
    "Install the opt-in extra with 'uv sync --extra execute' (or 'uv add "
    "ipykernel') and run the render from 'uv run ...'."
)


def _package_version() -> str:
    try:
        return distribution_version("scikit-risk")
    except PackageNotFoundError:  # pragma: no cover - source tree fallback
        return "0.1.0"


@dataclass(frozen=True)
class ReportBundle:
    """Versioned report data contract.

    Parameters
    ----------
    data : dict
        JSON-safe contract mapping. Use :func:`build_report_bundle` to create
        a populated contract; use :meth:`from_dict`, :meth:`from_json` or
        :func:`load_report_bundle` to validate an existing contract.

    Attributes
    ----------
    data : dict
        Deep-copied contract content. The top-level sections are ``kind``,
        ``format_version``, ``generated_by``, ``metadata``, ``model``, ``run``,
        ``tables``, ``figures``, ``bibliography`` and ``provenance``.
    """

    data: dict[str, Any]
    _runtime: dict[str, Any] = field(
        default_factory=dict,
        init=False,
        repr=False,
        compare=False,
    )
    _source_path: Path | None = field(
        default=None,
        init=False,
        repr=False,
        compare=False,
    )

    @property
    def kind(self) -> str:
        """Contract kind identifier (``"skrisk.report-bundle"``)."""
        return str(self.data.get("kind", ""))

    @property
    def format_version(self) -> int:
        """Contract format version."""
        value = self.data.get("format_version")
        return (
            int(value) if isinstance(value, int) and not isinstance(value, bool) else 0
        )

    @property
    def metadata(self) -> dict[str, Any]:
        """Normalized report metadata and assumptions."""
        return copy.deepcopy(dict(self.data.get("metadata") or {}))

    @property
    def tables(self) -> dict[str, Any]:
        """Structured report tables (distributions, correlations, summaries, ...)."""
        return copy.deepcopy(dict(self.data.get("tables") or {}))

    @property
    def figures(self) -> tuple[dict[str, Any], ...]:
        """Figure descriptors in deterministic contract order."""
        values = self.data.get("figures") or []
        return tuple(copy.deepcopy(dict(item)) for item in values)

    @property
    def model_dag(self) -> dict[str, Any] | None:
        """Optional model-DAG diagram descriptor, when present."""
        value = self.data.get("model_dag")
        if not isinstance(value, Mapping):
            return None
        return copy.deepcopy(dict(value))

    @property
    def bibliography(self) -> dict[str, Any]:
        """Bibliography metadata and entries."""
        return copy.deepcopy(dict(self.data.get("bibliography") or {}))

    @property
    def provenance(self) -> dict[str, Any]:
        """Model, result, manifest and environment provenance."""
        return copy.deepcopy(dict(self.data.get("provenance") or {}))

    @property
    def layout(self) -> dict[str, Any]:
        """Selected audience, preset and ordered report sections."""
        return copy.deepcopy(dict(self.data.get("layout") or {}))

    @property
    def branding(self) -> dict[str, Any]:
        """Branding configuration (logo, colors, typography, contact, footer)."""
        return copy.deepcopy(dict(self.data.get("branding") or {}))

    def to_dict(self) -> dict[str, Any]:
        """Return a deep copy of the JSON-safe contract mapping."""
        return copy.deepcopy(self.data)

    def to_json(
        self,
        *,
        indent: int | None = 2,
        sort_keys: bool = True,
    ) -> str:
        """Serialize the contract to deterministic strict JSON text."""
        text = json.dumps(
            _strict_json_value(self.data),
            indent=indent,
            sort_keys=sort_keys,
            ensure_ascii=False,
            allow_nan=False,
        )
        return text + "\n"

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ReportBundle:
        """Validate and construct a report bundle from a mapping."""
        if not isinstance(data, Mapping):
            raise SerializationError("Report bundle data must be a JSON object.")
        normalized = _strict_json_value(copy.deepcopy(dict(data)))
        if not isinstance(normalized, dict):
            raise SerializationError("Report bundle data must be a JSON object.")
        missing = [key for key in _REQUIRED_CONTRACT_SECTIONS if key not in normalized]
        if missing:
            raise SerializationError(
                "Report bundle is missing required section(s): "
                + ", ".join(missing)
                + "."
            )
        if normalized.get("kind") != REPORT_BUNDLE_KIND:
            raise SerializationError(
                f"Unsupported report bundle kind {normalized.get('kind')!r}; "
                f"expected {REPORT_BUNDLE_KIND!r}."
            )
        version = normalized.get("format_version")
        if isinstance(version, bool) or not isinstance(version, int):
            raise SerializationError(
                "Report bundle requires an integer format_version."
            )
        if version != REPORT_BUNDLE_VERSION:
            raise SerializationError(
                f"Unsupported report bundle format_version {version}; "
                f"expected {REPORT_BUNDLE_VERSION}."
            )
        if not isinstance(normalized.get("tables"), Mapping):
            raise SerializationError("Report bundle 'tables' must be an object.")
        if not isinstance(normalized.get("figures"), list):
            raise SerializationError("Report bundle 'figures' must be a list.")
        if "model_dag" in normalized and not isinstance(
            normalized.get("model_dag"), Mapping
        ):
            raise SerializationError(
                "Report bundle 'model_dag' must be an object when present."
            )
        if not isinstance(normalized.get("bibliography"), Mapping):
            raise SerializationError("Report bundle 'bibliography' must be an object.")
        if not isinstance(normalized.get("provenance"), Mapping):
            raise SerializationError("Report bundle 'provenance' must be an object.")
        return cls(normalized)

    @classmethod
    def from_json(cls, text: str | bytes) -> ReportBundle:
        """Parse and validate a report bundle from JSON text."""
        if isinstance(text, bytes):
            try:
                text = text.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise SerializationError(
                    f"Invalid report bundle UTF-8 text: {exc}"
                ) from exc
        if not isinstance(text, str):
            raise SerializationError("Report bundle JSON must be text or bytes.")
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as exc:
            raise SerializationError(f"Invalid report bundle JSON: {exc}") from exc
        return cls.from_dict(raw)


def _normalize_string_list(value: Any, *, name: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, Mapping):
        raise InvalidParameterError(f"{name} must be a string or sequence of strings.")
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        items: list[str] = []
        for item in value:
            if item is None:
                continue
            if isinstance(item, Mapping):
                items.append(json.dumps(_strict_json_value(item), sort_keys=True))
            else:
                text = str(item)
                if text.strip():
                    items.append(text)
        return items
    return [str(value)]


def _normalize_authors(value: Any) -> tuple[list[str], list[dict[str, Any]]]:
    if value is None:
        return [], []
    if isinstance(value, str):
        raw_items: list[Any] = [value] if value.strip() else []
    elif isinstance(value, Mapping):
        raw_items = [value]
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        raw_items = list(value)
    else:
        raw_items = [value]
    names: list[str] = []
    details: list[dict[str, Any]] = []
    for item in raw_items:
        if item is None:
            continue
        if isinstance(item, Mapping):
            raw = dict(item)
            name = str(
                raw.get("name") or raw.get("full_name") or raw.get("author") or ""
            ).strip()
            if not name:
                name = json.dumps(_strict_json_value(raw), sort_keys=True)
            entry = {
                "name": name,
                "affiliation": raw.get("affiliation")
                or raw.get("organization")
                or raw.get("institution"),
                "email": raw.get("email"),
                "orcid": raw.get("orcid"),
            }
            names.append(name)
            details.append(_strict_json_value(entry))
        else:
            text = str(item).strip()
            if text:
                names.append(text)
                details.append(
                    {"name": text, "affiliation": None, "email": None, "orcid": None}
                )
    return names, details


def _string_or_none(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_metadata(
    model: Any,
    result: Any,
    *,
    metadata: Mapping[str, Any] | None,
    assumptions: Sequence[str] | str | None,
    manifest_metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    if isinstance(manifest_metadata, Mapping):
        merged.update(copy.deepcopy(dict(manifest_metadata)))
    model_metadata = getattr(model, "metadata", None)
    if isinstance(model_metadata, Mapping):
        merged.update(copy.deepcopy(dict(model_metadata)))
    result_metadata = getattr(result, "metadata", None)
    if isinstance(result_metadata, Mapping):
        merged.update(copy.deepcopy(dict(result_metadata)))
    if metadata is not None:
        if not isinstance(metadata, Mapping):
            raise InvalidParameterError("metadata must be a mapping.")
        merged.update(copy.deepcopy(dict(metadata)))
    title = _string_or_none(merged.get("title")) or _string_or_none(merged.get("name"))
    if title is None:
        title = "Scikit-Risk Report"
    subtitle = _string_or_none(merged.get("subtitle")) or ""
    description = _string_or_none(merged.get("description")) or ""
    authors, author_details = _normalize_authors(
        merged.get("authors", merged.get("author"))
    )
    organization = _string_or_none(
        merged.get("organization") or merged.get("company") or merged.get("institution")
    )
    client = _string_or_none(merged.get("client"))
    date = _string_or_none(merged.get("date"))
    report_version = _string_or_none(merged.get("version"))
    language = _string_or_none(merged.get("language")) or "en"
    keywords = _normalize_string_list(
        merged.get("keywords", merged.get("tags")),
        name="keywords",
    )
    if assumptions is not None:
        normalized_assumptions = _normalize_string_list(assumptions, name="assumptions")
    else:
        normalized_assumptions = _normalize_string_list(
            merged.get("assumptions"),
            name="assumptions",
        )
    limitations = _normalize_string_list(
        merged.get("limitations"),
        name="limitations",
    )
    citations = _normalize_string_list(
        merged.get("citations"),
        name="citations",
    )
    objective = _string_or_none(merged.get("objective") or merged.get("purpose"))
    scope = _string_or_none(merged.get("scope"))
    methodology = _string_or_none(merged.get("methodology"))
    executive_summary = _string_or_none(merged.get("executive_summary"))
    prepared_for = _string_or_none(merged.get("prepared_for") or client)
    raw = _strict_json_value(merged)
    return {
        "title": title,
        "subtitle": subtitle,
        "description": description,
        "authors": authors,
        "author_details": author_details,
        "organization": organization,
        "client": client,
        "prepared_for": prepared_for,
        "date": date,
        "version": report_version,
        "language": language,
        "keywords": keywords,
        "objective": objective,
        "scope": scope,
        "methodology": methodology,
        "executive_summary": executive_summary,
        "assumptions": normalized_assumptions,
        "limitations": limitations,
        "citations": citations,
        "raw": raw,
    }


def _normalize_contact(value: Any) -> dict[str, str]:
    if value is None:
        return {}
    if isinstance(value, str):
        text = value.strip()
        return {"contact": text} if text else {}
    if isinstance(value, Mapping):
        normalized: dict[str, str] = {}
        for key, item in value.items():
            if item is None:
                continue
            if isinstance(item, Sequence) and not isinstance(
                item, (str, bytes, bytearray)
            ):
                text = "; ".join(
                    str(part).strip() for part in item if str(part).strip()
                )
            else:
                text = str(item).strip()
            if text:
                normalized[str(key)] = text
        return normalized
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        items = [str(item).strip() for item in value if str(item).strip()]
        return {"contact": "; ".join(items)} if items else {}
    text = str(value).strip()
    return {"contact": text} if text else {}


def _extract_brand_colors(
    quarto_brand: Mapping[str, Any],
    report_options: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    colors: dict[str, str] = {}
    if isinstance(report_options, Mapping):
        report_colors = report_options.get("colors")
        if isinstance(report_colors, Mapping):
            for key, value in report_colors.items():
                if isinstance(value, str) and value.strip():
                    colors[str(key)] = value.strip()
    color = quarto_brand.get("color")
    if isinstance(color, Mapping):
        palette = color.get("palette")
        for key in (
            "primary",
            "secondary",
            "accent",
            "muted",
            "background",
            "foreground",
            "text",
            "link",
        ):
            value = color.get(key)
            if not isinstance(value, str) and isinstance(palette, Mapping):
                value = palette.get(key)
            if isinstance(value, str) and value.strip():
                colors[key] = value.strip()
    return colors


def _apply_branding_options(
    target: dict[str, Any],
    options: Mapping[str, Any] | None,
    *,
    skip_none: bool = False,
) -> None:
    if not isinstance(options, Mapping):
        return
    for key in ("name", "logo", "logo_alt", "logo_width", "footer", "classification"):
        if key in options:
            value = options[key]
            if value is None:
                if skip_none:
                    continue
                if key in {"logo", "footer", "classification"}:
                    target[key] = None
                continue
            text = str(value).strip()
            if text or key in {"logo", "footer", "classification"}:
                target[key] = text or None
    if "contact" in options:
        normalized_contact = _normalize_contact(options.get("contact"))
        if normalized_contact:
            target.setdefault("contact", {})
            if isinstance(target.get("contact"), Mapping):
                target["contact"].update(normalized_contact)
            else:
                target["contact"] = normalized_contact
    if "colors" in options and isinstance(options.get("colors"), Mapping):
        target.setdefault("colors", {})
        for key, value in options["colors"].items():
            if isinstance(value, str) and value.strip():
                target["colors"][str(key)] = value.strip()
    if "color" in options and isinstance(options.get("color"), Mapping):
        target.setdefault("colors", {})
        target["colors"].update(_extract_brand_colors({"color": options["color"]}, {}))
    if "typography" in options and isinstance(options.get("typography"), Mapping):
        if options["typography"]:
            target["typography"] = _strict_json_value(
                copy.deepcopy(dict(options["typography"]))
            )
    for model_dag_key in ("model_dag", "include_model_dag"):
        if model_dag_key in options:
            target[model_dag_key] = _strict_json_value(
                copy.deepcopy(options[model_dag_key])
            )


def _branding_from_mapping(
    value: Mapping[str, Any] | None,
    *,
    base: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    merged = copy.deepcopy(dict(base if base is not None else _DEFAULT_BRANDING))
    if value is None:
        return merged
    if not isinstance(value, Mapping):
        raise InvalidParameterError("branding must be a mapping.")
    _apply_branding_options(merged, value)
    return merged


def _normalize_contract_branding(
    model: Any,
    metadata: Mapping[str, Any],
    branding: Mapping[str, Any] | None,
) -> dict[str, Any]:
    defaults = copy.deepcopy(_DEFAULT_BRANDING)
    organization = metadata.get("organization")
    if organization:
        defaults["name"] = str(organization)
        defaults.setdefault("contact", {})["organization"] = str(organization)
    raw_metadata = (
        metadata.get("raw") if isinstance(metadata.get("raw"), Mapping) else {}
    )
    combined: dict[str, Any] = {}
    report_settings = getattr(model, "report_settings", None)
    if isinstance(report_settings, Mapping) and isinstance(
        report_settings.get("branding"), Mapping
    ):
        combined.update(copy.deepcopy(dict(report_settings["branding"])))
    if isinstance(raw_metadata.get("branding"), Mapping):
        combined.update(copy.deepcopy(dict(raw_metadata["branding"])))
    for key in ("contact", "footer", "logo", "classification"):
        if raw_metadata.get(key) is not None and key not in combined:
            combined[key] = copy.deepcopy(raw_metadata[key])
    if branding is not None:
        if not isinstance(branding, Mapping):
            raise InvalidParameterError("branding must be a mapping.")
        combined.update(copy.deepcopy(dict(branding)))
    merged = _branding_from_mapping(combined, base=defaults)
    return _strict_json_value(merged)


def _model_dag_bool(value: Any, *, field: str) -> bool:
    if not isinstance(value, bool):
        raise InvalidParameterError(f"{field} must be a boolean.")
    return value


def _apply_model_dag_override(
    config: dict[str, Any],
    value: Any,
    *,
    context: str,
) -> None:
    if value is None:
        return
    if isinstance(value, bool):
        config["enabled"] = value
        return
    if not isinstance(value, Mapping):
        raise InvalidParameterError(
            f"{context} must be a boolean or mapping of model DAG options."
        )
    if "enabled" in value:
        config["enabled"] = _model_dag_bool(
            value["enabled"], field=f"{context}.enabled"
        )
    if "include_model_dag" in value:
        config["enabled"] = _model_dag_bool(
            value["include_model_dag"], field=f"{context}.include_model_dag"
        )
    for key in ("show_params", "compact", "include_validation"):
        if key in value:
            config[key] = _model_dag_bool(value[key], field=f"{context}.{key}")
    if "theme" in value:
        theme_value = value["theme"]
        if not isinstance(theme_value, str) or theme_value.strip().lower() not in {
            "light",
            "dark",
            "brand",
        }:
            raise InvalidParameterError(
                f"{context}.theme must be 'light', 'dark' or 'brand'."
            )
        config["theme"] = theme_value.strip().lower()
    for key in ("title", "caption", "alt_text"):
        if key in value:
            raw = value[key]
            config[key] = None if raw is None else str(raw).strip() or None


def _resolve_model_dag_config(
    model: Any,
    metadata: Mapping[str, Any],
    branding: Mapping[str, Any] | None,
    *,
    include_model_dag: bool | None = None,
    model_dag: Mapping[str, Any] | bool | None = None,
) -> dict[str, Any]:
    config = copy.deepcopy(_DEFAULT_MODEL_DAG_CONFIG)
    raw_metadata = (
        metadata.get("raw") if isinstance(metadata.get("raw"), Mapping) else {}
    )
    report_settings = getattr(model, "report_settings", None)
    sources: list[tuple[str, Mapping[str, Any]]] = [("metadata", raw_metadata)]
    if isinstance(report_settings, Mapping):
        sources.append(("report_settings", report_settings))
        report_branding = report_settings.get("branding")
        if isinstance(report_branding, Mapping):
            sources.append(("report_settings.branding", report_branding))
    if isinstance(branding, Mapping):
        sources.append(("branding", branding))
    for source_name, source in sources:
        if not isinstance(source, Mapping):
            continue
        if "include_model_dag" in source:
            config["enabled"] = _model_dag_bool(
                source["include_model_dag"],
                field=f"{source_name}.include_model_dag",
            )
        if "model_dag" in source:
            _apply_model_dag_override(
                config,
                source["model_dag"],
                context=f"{source_name}.model_dag",
            )
    if model_dag is not None:
        _apply_model_dag_override(config, model_dag, context="model_dag")
    if include_model_dag is not None:
        config["enabled"] = _model_dag_bool(
            include_model_dag, field="include_model_dag"
        )
    return config


def _model_dag_asset_descriptors(
    enabled: bool,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    if not enabled:
        return {}, {}
    assets = {
        "svg": {
            "format": "svg",
            "path": _MODEL_DAG_SVG_PATH,
            "media_type": "image/svg+xml",
        },
        "png": {
            "format": "png",
            "path": _MODEL_DAG_PNG_PATH,
            "media_type": "image/png",
        },
    }
    figure_assets = {
        "svg": {
            "format": "svg",
            "path": _MODEL_DAG_FIGURE_SVG_PATH,
            "media_type": "image/svg+xml",
        },
        "png": {
            "format": "png",
            "path": _MODEL_DAG_FIGURE_PNG_PATH,
            "media_type": "image/png",
        },
    }
    return assets, figure_assets


def _model_dag_legend(dag: ModelDAG) -> list[dict[str, Any]]:
    legend: list[dict[str, Any]] = []
    for item in dag.legend:
        if not isinstance(item, Mapping):
            continue
        entry = copy.deepcopy(dict(item))
        group = str(entry.get("group") or "node")
        key = str(entry.get("key") or "")
        label = str(entry.get("label") or key)
        if group == "node":
            shape = str(entry.get("shape") or "rectangle").replace("_", " ")
            color_name = _MODEL_DAG_NODE_COLOR_NAMES.get(key, "colored")
            entry["encoding"] = f"{shape} ({color_name})"
        elif group == "badge":
            entry["encoding"] = "badge on node"
        else:
            entry["encoding"] = "dashed red arrow"
        entry["label"] = label
        legend.append(_strict_json_value(entry))
    return legend


def _build_model_dag_descriptor(
    model: Any,
    metadata: Mapping[str, Any],
    config: Mapping[str, Any],
    *,
    model_provenance: Mapping[str, Any] | None = None,
    manifest_data: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    model_provenance = model_provenance or {}
    manifest_data = manifest_data or {}
    model_title = (
        str(config.get("title") or "").strip()
        or str(metadata.get("title") or "").strip()
        or None
    )
    try:
        validation_report = model.validate()
    except Exception:  # pragma: no cover - defensive for unusual model objects
        validation_report = None
    dag = build_model_dag(model, report=validation_report, title=model_title)
    diagram_title = (
        str(config.get("title") or "").strip()
        or str(metadata.get("title") or "").strip()
        or dag.title
        or "Model DAG"
    )
    if diagram_title != dag.title:
        dag = build_model_dag(model, report=validation_report, title=diagram_title)
    node_count = len(dag.nodes)
    edge_count = len(dag.edges)
    node_type_counts: dict[str, int] = {}
    for node in dag.nodes:
        node_type_counts[node.node_type] = node_type_counts.get(node.node_type, 0) + 1
    node_type_counts = dict(sorted(node_type_counts.items()))
    type_breakdown = ", ".join(
        f"{count} {kind}" for kind, count in node_type_counts.items()
    )
    validation = _strict_json_value(
        {
            "valid": dag.valid,
            "error_count": dag.error_count,
            "warning_count": dag.warning_count,
            "has_cycle": dag.has_cycle,
            "errors": [
                copy.deepcopy(item) for item in (dag.validation.get("errors") or [])
            ],
            "warnings": [
                copy.deepcopy(item) for item in (dag.validation.get("warnings") or [])
            ],
        }
    )
    validation_text = (
        "valid"
        if dag.valid and dag.warning_count == 0
        else (
            f"{dag.error_count} error(s), {dag.warning_count} warning(s)"
            + ("; cycle detected" if dag.has_cycle else "")
        )
    )
    title = diagram_title
    caption = config.get("caption") or (
        f"Model DAG for {title}: {node_count} nodes and {edge_count} edges."
    )
    alt_text = config.get("alt_text") or (
        f"Directed acyclic graph for {title} with {node_count} nodes "
        f"({type_breakdown or 'no nodes'}) and {edge_count} edges; validation "
        f"state: {validation_text}. Node kinds use distinct shapes and colors "
        "with labels for inputs, distributions, formulas, operations, outputs, "
        "row-wise flags, validation badges and edge labels."
    )
    model_hash = (
        model_provenance.get("hash")
        or manifest_data.get("model_hash")
        or getattr(model, "model_hash", None)
    )
    model_format_version = getattr(model, "format_version", None) or manifest_data.get(
        "model_format_version"
    )
    enabled = bool(config.get("enabled", True))
    assets, figure_assets = _model_dag_asset_descriptors(enabled)
    asset_paths: list[str] = []
    if enabled:
        asset_paths = [
            _MODEL_DAG_SVG_PATH,
            _MODEL_DAG_PNG_PATH,
            _MODEL_DAG_FIGURE_SVG_PATH,
            _MODEL_DAG_FIGURE_PNG_PATH,
        ]
    provenance_note = (
        "Generated deterministically from model "
        f"{model_hash or 'unknown'}"
        + (
            f" (format version {model_format_version})"
            if model_format_version is not None
            else ""
        )
        + " using the shared skrisk.dag layered layout and renderers."
    )
    legend = _model_dag_legend(dag)
    return _strict_json_value(
        {
            "id": "model_dag",
            "enabled": enabled,
            "title": title,
            "caption": str(caption),
            "alt_text": str(alt_text),
            "legend": legend,
            "legend_text": " ".join(
                f"{item.get('label')}: {item.get('encoding')};" for item in legend
            ).strip(),
            "node_count": node_count,
            "edge_count": edge_count,
            "node_type_counts": node_type_counts,
            "outputs": list(dag.output_names),
            "validation": validation,
            "nodes": [
                {
                    "name": node.name,
                    "node_type": node.node_type,
                    "rowwise": node.rowwise,
                    "is_output": node.is_output,
                    "summary": node.summary,
                }
                for node in dag.nodes
            ],
            "edges": [
                {
                    "source": edge.source,
                    "target": edge.target,
                    "label": edge.label,
                    "invalid": edge.invalid,
                    "cycle": edge.cycle,
                }
                for edge in dag.edges
            ],
            "theme": str(config.get("theme") or "light"),
            "show_params": bool(config.get("show_params", True)),
            "compact": bool(config.get("compact", False)),
            "include_validation": bool(config.get("include_validation", True)),
            "model_hash": model_hash,
            "model_format_version": model_format_version,
            "provenance": provenance_note,
            "source": "Model definition and shared skrisk.dag renderer",
            "path": _MODEL_DAG_SVG_PATH if enabled else None,
            "svg_path": _MODEL_DAG_SVG_PATH if enabled else None,
            "png_path": _MODEL_DAG_PNG_PATH if enabled else None,
            "vector_path": _MODEL_DAG_SVG_PATH if enabled else None,
            "raster_path": _MODEL_DAG_PNG_PATH if enabled else None,
            "raster_fallback": _MODEL_DAG_PNG_PATH if enabled else None,
            "figure_svg_path": _MODEL_DAG_FIGURE_SVG_PATH if enabled else None,
            "figure_png_path": _MODEL_DAG_FIGURE_PNG_PATH if enabled else None,
            "assets": assets,
            "figure_assets": figure_assets,
            "asset_paths": asset_paths,
        }
    )


def _apply_model_dag_override_to_descriptor(
    descriptor: Mapping[str, Any],
    *,
    include_model_dag: bool | None = None,
    model_dag: Mapping[str, Any] | bool | None = None,
) -> dict[str, Any]:
    updated = copy.deepcopy(dict(descriptor))
    mapping_override = model_dag if isinstance(model_dag, Mapping) else {}
    config = {
        key: updated.get(key, default)
        for key, default in _DEFAULT_MODEL_DAG_CONFIG.items()
    }
    if model_dag is not None:
        _apply_model_dag_override(config, model_dag, context="model_dag")
    if include_model_dag is not None:
        config["enabled"] = _model_dag_bool(
            include_model_dag, field="include_model_dag"
        )
    for key in (
        "enabled",
        "theme",
        "show_params",
        "compact",
        "include_validation",
    ):
        updated[key] = config[key]
    title_overridden = "title" in mapping_override
    title = str(config.get("title") or updated.get("title") or "Model DAG")
    if config.get("title") is not None:
        updated["title"] = title
    node_count = int(updated.get("node_count") or 0)
    edge_count = int(updated.get("edge_count") or 0)
    if "caption" in mapping_override:
        updated["caption"] = config.get("caption") or (
            f"Model DAG for {title}: {node_count} nodes and {edge_count} edges."
        )
    elif title_overridden:
        updated["caption"] = (
            f"Model DAG for {title}: {node_count} nodes and {edge_count} edges."
        )
    if "alt_text" in mapping_override:
        updated["alt_text"] = config.get("alt_text") or (
            f"Model DAG for {title} with {node_count} nodes and {edge_count} edges."
        )
    elif title_overridden:
        existing_alt = str(updated.get("alt_text") or "")
        updated["alt_text"] = (
            f"Model DAG for {title} with {node_count} nodes and {edge_count} edges."
            + (" " + existing_alt.split(". ", 1)[-1] if ". " in existing_alt else "")
        ).strip()
    if not updated.get("enabled", True):
        updated.update(
            {
                "enabled": False,
                "path": None,
                "svg_path": None,
                "png_path": None,
                "vector_path": None,
                "raster_path": None,
                "raster_fallback": None,
                "figure_svg_path": None,
                "figure_png_path": None,
                "assets": {},
                "figure_assets": {},
                "asset_paths": [],
            }
        )
    elif not updated.get("assets"):
        assets, figure_assets = _model_dag_asset_descriptors(True)
        updated.update(
            {
                "enabled": True,
                "path": _MODEL_DAG_SVG_PATH,
                "svg_path": _MODEL_DAG_SVG_PATH,
                "png_path": _MODEL_DAG_PNG_PATH,
                "vector_path": _MODEL_DAG_SVG_PATH,
                "raster_path": _MODEL_DAG_PNG_PATH,
                "raster_fallback": _MODEL_DAG_PNG_PATH,
                "figure_svg_path": _MODEL_DAG_FIGURE_SVG_PATH,
                "figure_png_path": _MODEL_DAG_FIGURE_PNG_PATH,
                "assets": assets,
                "figure_assets": figure_assets,
                "asset_paths": [
                    _MODEL_DAG_SVG_PATH,
                    _MODEL_DAG_PNG_PATH,
                    _MODEL_DAG_FIGURE_SVG_PATH,
                    _MODEL_DAG_FIGURE_PNG_PATH,
                ],
            }
        )
    return _strict_json_value(updated)


def _apply_branding_model_dag_config(
    data: dict[str, Any],
    branding: Mapping[str, Any] | None,
) -> None:
    descriptor = data.get("model_dag")
    if not isinstance(descriptor, Mapping) or not isinstance(branding, Mapping):
        return
    if "include_model_dag" not in branding and "model_dag" not in branding:
        return
    data["model_dag"] = _apply_model_dag_override_to_descriptor(
        descriptor,
        include_model_dag=(
            branding.get("include_model_dag")
            if "include_model_dag" in branding
            else None
        ),
        model_dag=branding.get("model_dag") if "model_dag" in branding else None,
    )


def _normalize_template_name(template: str | None) -> str:
    if template is None:
        return "report"
    if not isinstance(template, str) or not template.strip():
        raise InvalidParameterError("template must be 'report' or 'academic'.")
    normalized = template.strip().lower()
    aliases = {
        "default": "report",
        "consulting": "report",
        "report": "report",
        "academic": "academic",
        "manuscript": "academic",
    }
    resolved = aliases.get(normalized)
    if resolved is None:
        raise InvalidParameterError(
            f"Unsupported report template {template!r}; choose from report or academic."
        )
    return resolved


def _resolve_template_selection(
    template: str | None,
    audience: str | None,
) -> tuple[str, str | None]:
    if template is None:
        if isinstance(audience, str) and audience.strip().lower() == "academic":
            return "academic", audience
        return "report", audience
    template_kind = _normalize_template_name(template)
    if template_kind == "academic" and audience is None:
        return template_kind, "academic"
    return template_kind, audience


def _normalize_audience(audience: str | None) -> str:
    if audience is None:
        return "consulting"
    if not isinstance(audience, str) or not audience.strip():
        raise InvalidParameterError(
            "audience must be 'consulting', 'technical' or 'academic'."
        )
    normalized = audience.strip().lower()
    if normalized not in REPORT_AUDIENCE_PRESETS:
        raise InvalidParameterError(
            f"Unknown report audience {audience!r}; choose from consulting, "
            "technical or academic."
        )
    return normalized


def _normalize_sections(
    sections: Sequence[str] | str | None,
    *,
    audience: str = "consulting",
) -> tuple[str, ...]:
    if sections is None:
        return REPORT_AUDIENCE_PRESETS[audience]
    if isinstance(sections, str):
        raw_items = [sections]
    elif isinstance(sections, Sequence) and not isinstance(
        sections, (bytes, bytearray)
    ):
        raw_items = [str(item) for item in sections]
    else:
        raise InvalidParameterError(
            "sections must be a string or sequence of section names."
        )
    aliases = _ACADEMIC_SECTION_ALIASES if audience == "academic" else _SECTION_ALIASES
    available = (
        ACADEMIC_REPORT_SECTION_IDS
        if audience == "academic"
        else tuple(dict.fromkeys((*REPORT_SECTION_IDS, *ACADEMIC_REPORT_SECTION_IDS)))
    )
    selected: list[str] = []
    for item in raw_items:
        for token in str(item).split(","):
            normalized = token.strip().lower().replace("-", "_").replace(" ", "_")
            if not normalized:
                continue
            if normalized in {"all", "*"}:
                for section in REPORT_AUDIENCE_PRESETS[audience]:
                    if section not in selected:
                        selected.append(section)
                continue
            canonical = aliases.get(normalized)
            if canonical is None:
                raise InvalidParameterError(
                    f"Unknown report section {token.strip()!r}; available sections: "
                    + ", ".join(available)
                )
            if canonical not in selected:
                selected.append(canonical)
    if not selected:
        raise InvalidParameterError("At least one report section is required.")
    return tuple(selected)


def _normalize_layout(
    audience: str | None,
    sections: Sequence[str] | str | None,
) -> dict[str, Any]:
    normalized_audience = _normalize_audience(audience)
    normalized_sections = _normalize_sections(sections, audience=normalized_audience)
    available_sections = (
        ACADEMIC_REPORT_SECTION_IDS
        if normalized_audience == "academic"
        else REPORT_SECTION_IDS
    )
    return {
        "audience": normalized_audience,
        "preset": normalized_audience if sections is None else None,
        "sections": list(normalized_sections),
        "available_sections": list(available_sections),
    }


def _resolve_report_outputs(
    result: Any,
    outputs: str | Sequence[str] | None,
) -> tuple[str, ...]:
    available = tuple(str(name) for name in result.keys())
    if outputs is None:
        declared = tuple(
            str(name) for name in getattr(result, "output_names", ()) or ()
        )
        return declared or available
    if isinstance(outputs, str):
        raw = [outputs]
    elif isinstance(outputs, Sequence) and not isinstance(outputs, (bytes, bytearray)):
        raw = [str(item) for item in outputs if str(item).strip()]
    else:
        raise InvalidParameterError(
            "outputs must be an output node name or sequence of node names."
        )
    selected: list[str] = []
    missing: list[str] = []
    for item in raw:
        for token in item.split(","):
            name = token.strip()
            if not name:
                continue
            if name not in available:
                missing.append(name)
            elif name not in selected:
                selected.append(name)
    if missing:
        raise InvalidParameterError(
            "Unknown report output node(s): "
            + ", ".join(missing)
            + "; available nodes: "
            + ", ".join(available)
        )
    if not selected:
        raise InvalidParameterError("At least one report output is required.")
    return tuple(selected)


def _deep_merge_mapping(
    base: Mapping[str, Any],
    override: Mapping[str, Any],
) -> dict[str, Any]:
    merged = copy.deepcopy(dict(base))
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = _deep_merge_mapping(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _parse_brand_document(
    source: str | Path | Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], Path | None]:
    base_dir: Path | None = None
    if isinstance(source, Mapping):
        doc = copy.deepcopy(dict(source))
    else:
        path = Path(source).expanduser()
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise InvalidParameterError(
                f"Cannot read report brand file {path}: {exc}"
            ) from exc
        try:
            loaded = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise InvalidParameterError(
                f"Invalid report brand YAML {path}: {exc}"
            ) from exc
        if loaded is None:
            loaded = {}
        if not isinstance(loaded, Mapping):
            raise InvalidParameterError("Report brand file must contain a mapping.")
        doc = copy.deepcopy(dict(loaded))
        base_dir = path.parent
    if isinstance(doc.get("brand"), Mapping):
        quarto_brand = copy.deepcopy(dict(doc["brand"]))
        report_raw = doc.get("report")
        report_options = (
            copy.deepcopy(dict(report_raw)) if isinstance(report_raw, Mapping) else {}
        )
    else:
        quarto_brand = copy.deepcopy(doc)
        report_raw = quarto_brand.pop("report", None)
        report_options = (
            copy.deepcopy(dict(report_raw)) if isinstance(report_raw, Mapping) else {}
        )
    for key in (
        "contact",
        "footer",
        "logo_alt",
        "logo_width",
        "classification",
        "confidentiality",
        "name",
    ):
        if key in quarto_brand:
            value = quarto_brand.pop(key)
            if value is not None:
                report_options.setdefault(key, value)
    if "confidentiality" in report_options and "classification" not in report_options:
        report_options["classification"] = report_options["confidentiality"]
    if "colors" in quarto_brand:
        value = quarto_brand.pop("colors")
        if isinstance(value, Mapping) and "color" not in quarto_brand:
            quarto_brand["color"] = copy.deepcopy(dict(value))
    if isinstance(quarto_brand.get("logo"), str):
        report_options.setdefault("logo", quarto_brand.pop("logo"))
    cleaned = {
        key: _strict_json_value(copy.deepcopy(value))
        for key, value in quarto_brand.items()
        if key in _QUARTO_BRAND_KEYS
    }
    return cleaned, _strict_json_value(report_options), base_dir


def _copy_staged_logo(
    value: Any,
    *,
    base_dir: Path | None,
    project_dir: Path,
    search_dirs: Sequence[Path],
) -> str:
    if not isinstance(value, (str, os.PathLike)):
        raise InvalidParameterError("Report brand logo path must be a string.")
    raw = os.fspath(value).strip()
    if not raw:
        raise InvalidParameterError("Report brand logo path must be non-empty.")
    if raw.startswith(("http://", "https://", "data:")):
        return raw
    candidate = Path(raw).expanduser()
    candidates: list[Path] = []
    if candidate.is_absolute():
        candidates.append(candidate)
    else:
        if base_dir is not None:
            candidates.append(base_dir / candidate)
        candidates.extend(directory / candidate for directory in search_dirs)
        candidates.append(project_dir / candidate)
    found: Path | None = None
    for option in candidates:
        if option.is_file():
            found = option
            break
    if found is None:
        raise FileNotFoundError(f"Report brand logo not found: {raw}")
    resolved = found.resolve()
    try:
        relative = resolved.relative_to(project_dir.resolve())
        return relative.as_posix()
    except ValueError:
        pass
    target_dir = project_dir / "branding"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / found.name
    if target.resolve() != resolved:
        shutil.copyfile(found, target)
    return target.relative_to(project_dir).as_posix()


def _stage_brand_logo_value(
    value: Any,
    *,
    base_dir: Path | None,
    project_dir: Path,
    search_dirs: Sequence[Path],
) -> tuple[Any, str | None]:
    if isinstance(value, str):
        if value.startswith(("http://", "https://", "data:")):
            return value, None
        staged = _copy_staged_logo(
            value,
            base_dir=base_dir,
            project_dir=project_dir,
            search_dirs=search_dirs,
        )
        return staged, staged
    if isinstance(value, Mapping):
        staged_mapping: dict[str, Any] = {}
        first: str | None = None
        for key, item in value.items():
            if isinstance(item, (str, Mapping)):
                staged_item, staged_first = _stage_brand_logo_value(
                    item,
                    base_dir=base_dir,
                    project_dir=project_dir,
                    search_dirs=search_dirs,
                )
                staged_mapping[str(key)] = staged_item
                if first is None and staged_first is not None:
                    first = staged_first
            else:
                staged_mapping[str(key)] = copy.deepcopy(item)
        return staged_mapping, first
    return copy.deepcopy(value), None


def _apply_quarto_brand_colors(
    quarto_brand: dict[str, Any],
    colors: Mapping[str, Any] | None,
) -> None:
    if not isinstance(colors, Mapping):
        return
    color_section = quarto_brand.get("color")
    if not isinstance(color_section, Mapping):
        color_section = {}
    else:
        color_section = copy.deepcopy(dict(color_section))
    palette = color_section.get("palette")
    palette_mapping = (
        copy.deepcopy(dict(palette)) if isinstance(palette, Mapping) else {}
    )
    for key, value in colors.items():
        if not isinstance(value, str) or not value.strip():
            continue
        color = value.strip()
        name = str(key)
        if name in {
            "primary",
            "secondary",
            "tertiary",
            "foreground",
            "background",
            "link",
        }:
            color_section[name] = color
            if name in {"primary", "secondary", "tertiary"}:
                palette_mapping[name] = color
        else:
            palette_mapping[name] = color
    if palette_mapping:
        color_section["palette"] = palette_mapping
    quarto_brand["color"] = color_section


def _custom_template_report_options(
    template_report: Mapping[str, Any],
) -> dict[str, Any]:
    custom: dict[str, Any] = {}
    for key, value in template_report.items():
        if key in {"contact", "colors", "typography"}:
            if value:
                custom[key] = copy.deepcopy(value)
        elif (
            key not in _PACKAGED_TEMPLATE_REPORT_DEFAULTS
            or value != _PACKAGED_TEMPLATE_REPORT_DEFAULTS.get(key)
        ):
            custom[key] = copy.deepcopy(value)
    return custom


def _prepare_branding(
    bundle: ReportBundle,
    brand_source: Path | Mapping[str, Any] | None,
    project_dir: Path,
) -> dict[str, Any]:
    template_brand_path = project_dir / "brand.yml"
    template_quarto: dict[str, Any] = {}
    template_report: dict[str, Any] = {}
    if template_brand_path.is_file():
        template_quarto, template_report, _ = _parse_brand_document(template_brand_path)
    user_quarto: dict[str, Any] = {}
    user_report: dict[str, Any] = {}
    user_base: Path | None = None
    if brand_source is not None:
        user_quarto, user_report, user_base = _parse_brand_document(brand_source)
    quarto_brand = (
        _deep_merge_mapping(template_quarto, user_quarto)
        if brand_source is not None
        else copy.deepcopy(template_quarto)
    )
    effective = copy.deepcopy(_DEFAULT_BRANDING)
    _apply_branding_options(effective, template_report)
    bundle_branding = bundle.data.get("branding")
    if isinstance(bundle_branding, Mapping):
        _apply_branding_options(effective, bundle_branding, skip_none=True)
    custom_template_report = _custom_template_report_options(template_report)
    if custom_template_report:
        _apply_branding_options(effective, custom_template_report)
    user_has_logo = "logo" in user_report or "logo" in user_quarto
    if brand_source is not None:
        if user_has_logo:
            effective["logo"] = None
        _apply_branding_options(effective, user_report)
    meta = quarto_brand.get("meta")
    template_meta = template_quarto.get("meta")
    template_name = (
        str(template_meta.get("name"))
        if isinstance(template_meta, Mapping) and template_meta.get("name")
        else None
    )
    user_meta = user_quarto.get("meta")
    user_name = (
        str(user_meta.get("name"))
        if isinstance(user_meta, Mapping) and user_meta.get("name")
        else None
    )
    if isinstance(meta, Mapping) and meta.get("name"):
        if user_name is not None or (
            template_name is not None and template_name != "scikit-risk"
        ):
            effective["name"] = str(meta["name"])
    user_explicit_colors = _extract_brand_colors(
        {"color": user_quarto.get("color")},
        user_report,
    )
    template_report_colors = (
        custom_template_report.get("colors")
        if isinstance(custom_template_report.get("colors"), Mapping)
        else None
    )
    if template_report_colors:
        _apply_quarto_brand_colors(
            quarto_brand,
            {
                key: value
                for key, value in template_report_colors.items()
                if key not in user_explicit_colors
            },
        )
    bundle_branding_colors = (
        bundle_branding.get("colors")
        if isinstance(bundle_branding, Mapping)
        and isinstance(bundle_branding.get("colors"), Mapping)
        else None
    )
    if bundle_branding_colors:
        defaults_colors = _DEFAULT_BRANDING["colors"]
        _apply_quarto_brand_colors(
            quarto_brand,
            {
                key: value
                for key, value in bundle_branding_colors.items()
                if isinstance(value, str)
                and value != defaults_colors.get(str(key))
                and str(key) not in user_explicit_colors
            },
        )
    user_report_colors = (
        user_report.get("colors")
        if isinstance(user_report.get("colors"), Mapping)
        else None
    )
    if user_report_colors:
        _apply_quarto_brand_colors(quarto_brand, user_report_colors)
    template_report_typography = custom_template_report.get("typography")
    if isinstance(template_report_typography, Mapping):
        quarto_brand["typography"] = copy.deepcopy(dict(template_report_typography))
    bundle_typography = (
        bundle_branding.get("typography")
        if isinstance(bundle_branding, Mapping)
        and isinstance(bundle_branding.get("typography"), Mapping)
        else None
    )
    if (
        bundle_typography
        and not isinstance(user_quarto.get("typography"), Mapping)
        and not isinstance(user_report.get("typography"), Mapping)
    ):
        quarto_brand["typography"] = copy.deepcopy(dict(bundle_typography))
    user_report_typography = user_report.get("typography")
    if isinstance(user_report_typography, Mapping) and user_report_typography:
        quarto_brand["typography"] = copy.deepcopy(dict(user_report_typography))
    effective.setdefault("colors", {})
    if isinstance(effective.get("colors"), Mapping):
        effective["colors"].update(_extract_brand_colors(quarto_brand))
    if isinstance(quarto_brand.get("typography"), Mapping):
        effective["typography"] = copy.deepcopy(dict(quarto_brand["typography"]))
    search_roots: list[Path] = [project_dir]
    bundle_source = getattr(bundle, "_source_path", None)
    if bundle_source is not None:
        source_dir = Path(bundle_source).parent
        if source_dir not in search_roots:
            search_roots.append(source_dir)
    search_roots.append(Path.cwd())
    search_dirs = tuple(search_roots)
    if isinstance(quarto_brand.get("logo"), (str, Mapping)):
        logo_base = user_base if brand_source is not None else project_dir
        staged_logo, staged_first = _stage_brand_logo_value(
            quarto_brand["logo"],
            base_dir=logo_base,
            project_dir=project_dir,
            search_dirs=search_dirs,
        )
        quarto_brand["logo"] = staged_logo
        if effective.get("logo") is None and staged_first is not None:
            effective["logo"] = staged_first
    if effective.get("logo") is not None:
        logo_base = (
            user_base if brand_source is not None and "logo" in user_report else None
        )
        effective["logo"] = _copy_staged_logo(
            effective["logo"],
            base_dir=logo_base,
            project_dir=project_dir,
            search_dirs=search_dirs,
        )
    else:
        effective["logo"] = None
    if not isinstance(effective.get("contact"), Mapping):
        effective["contact"] = _normalize_contact(effective.get("contact"))
    target_brand = project_dir / "brand.yml"
    text = yaml.safe_dump(
        _strict_json_value(quarto_brand),
        sort_keys=True,
        allow_unicode=True,
        default_flow_style=False,
    )
    target_brand.write_text(text, encoding="utf-8", newline="\n")
    return _strict_json_value(effective)


def _bib_escape(text: Any) -> str:
    return str(text).replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _parse_bibtex_entries(text: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    cursor = 0
    header_pattern = re.compile(r"@(?P<type>[A-Za-z]+)\s*\{\s*(?P<id>[^,\s]+)\s*,")
    while True:
        at = text.find("@", cursor)
        if at < 0:
            break
        header = header_pattern.match(text, at)
        if header is None:
            cursor = at + 1
            continue
        open_brace = text.find("{", at)
        depth = 0
        end = len(text)
        for position in range(open_brace, len(text)):
            char = text[position]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    end = position
                    break
        if depth != 0:
            break
        raw_entry = text[at : end + 1].strip()
        body_start = header.end()
        body = text[body_start:end]
        cursor = end + 1
        entry_type = header.group("type").lower()
        entry_id = header.group("id").strip()

        def field(name: str) -> str | None:
            field_pattern = re.compile(
                rf"\b{name}\s*=\s*(\{{[^{{}}]*\}}|\"[^\"]*\"|[^,\n]+)",
                re.S,
            )
            found = field_pattern.search(body)
            if found is None:
                return None
            value = found.group(1).strip()
            if value.startswith("{") and value.endswith("}"):
                value = value[1:-1].strip()
            elif value.startswith('"') and value.endswith('"'):
                value = value[1:-1].strip()
            return value or None

        title = field("title")
        author = field("author")
        year = field("year")
        authors = (
            [item.strip() for item in re.split(r"\s+and\s+", author) if item.strip()]
            if author
            else []
        )
        entries.append(
            _strict_json_value(
                {
                    "id": entry_id or f"reference{len(entries) + 1}",
                    "type": entry_type,
                    "title": title,
                    "authors": authors,
                    "year": year,
                    "raw": raw_entry,
                }
            )
        )
    return entries


def _normalize_bibliography_entry(
    value: Any,
    *,
    index: int,
) -> dict[str, Any]:
    if isinstance(value, Mapping):
        raw = copy.deepcopy(dict(value))
        entry_id = (
            _string_or_none(raw.get("id") or raw.get("key")) or f"reference{index}"
        )
        entry_type = _string_or_none(raw.get("type")) or "misc"
        title = raw.get("title")
        authors = raw.get("authors", raw.get("author"))
        if isinstance(authors, str):
            author_list = [
                item.strip() for item in re.split(r"\s+and\s+", authors) if item.strip()
            ]
        else:
            author_list = _normalize_string_list(authors, name="bibliography.authors")
        year = _string_or_none(raw.get("year"))
        raw_entry = raw.get("raw")
        if not isinstance(raw_entry, str) or not raw_entry.strip():
            fields = [f"  title = {{{_bib_escape(title or entry_id)}}}"]
            if author_list:
                fields.append(
                    f"  author = {{{_bib_escape(' and '.join(author_list))}}}"
                )
            if year:
                fields.append(f"  year = {{{_bib_escape(year)}}}")
            raw_entry = f"@{entry_type}{{{entry_id},\n" + ",\n".join(fields) + "\n}"
        return _strict_json_value(
            {
                "id": entry_id,
                "type": entry_type,
                "title": _string_or_none(title),
                "authors": author_list,
                "year": year,
                "raw": raw_entry.strip(),
            }
        )
    text = str(value).strip()
    entry_id = f"reference{index}"
    return _strict_json_value(
        {
            "id": entry_id,
            "type": "misc",
            "title": text,
            "authors": [],
            "year": None,
            "raw": f"@misc{{{entry_id},\n  title = {{{_bib_escape(text)}}}\n}}",
        }
    )


def _build_bibliography(
    metadata: Mapping[str, Any],
    bibliography: Any,
) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    if bibliography is None:
        for citation in metadata.get("citations") or []:
            entries.append(
                _normalize_bibliography_entry(citation, index=len(entries) + 1)
            )
    elif isinstance(bibliography, (str, os.PathLike)):
        text = os.fspath(bibliography)
        candidate = Path(text).expanduser()
        if candidate.is_file():
            try:
                content = candidate.read_text(encoding="utf-8")
            except OSError as exc:
                raise InvalidParameterError(
                    f"Cannot read bibliography file {candidate}: {exc}"
                ) from exc
            entries = _parse_bibtex_entries(content)
        elif candidate.suffix.lower() == ".bib":
            raise FileNotFoundError(f"Bibliography file not found: {candidate}")
        else:
            entries = [_normalize_bibliography_entry(text, index=1)]
    elif isinstance(bibliography, Mapping):
        if isinstance(bibliography.get("entries"), Sequence) and not isinstance(
            bibliography.get("entries"), (str, bytes)
        ):
            for index, item in enumerate(bibliography["entries"], start=1):
                entries.append(_normalize_bibliography_entry(item, index=index))
        elif "content" in bibliography or "bibtex" in bibliography:
            content = str(bibliography.get("content", bibliography.get("bibtex", "")))
            entries = _parse_bibtex_entries(content)
        elif any(
            key in bibliography for key in ("id", "key", "title", "author", "authors")
        ):
            entries.append(_normalize_bibliography_entry(bibliography, index=1))
        else:
            for index, (key, value) in enumerate(bibliography.items(), start=1):
                if isinstance(value, Mapping):
                    item = {"id": str(key), **value}
                else:
                    item = {"id": str(key), "title": str(value)}
                entries.append(_normalize_bibliography_entry(item, index=index))
    elif isinstance(bibliography, Sequence) and not isinstance(
        bibliography, (bytes, bytearray)
    ):
        for index, item in enumerate(bibliography, start=1):
            entries.append(_normalize_bibliography_entry(item, index=index))
    else:
        raise InvalidParameterError(
            "bibliography must be a .bib path, citation string, mapping or sequence."
        )
    return {
        "file": _REPORT_BIBLIOGRAPHY_FILENAME,
        "format": "bibtex",
        "entries": entries,
    }


def _load_csl(
    source: str | os.PathLike[str] | Mapping[str, Any] | None,
) -> dict[str, str] | None:
    if source is None:
        return None
    if isinstance(source, Mapping):
        content = source.get("content")
        if content is None:
            content = source.get("csl")
        if not isinstance(content, str) or not content.strip():
            raise InvalidParameterError(
                "CSL mapping must provide non-empty 'content' text."
            )
        filename = source.get("file") or _REPORT_CSL_FILENAME
        if not isinstance(filename, str) or not filename.strip():
            raise InvalidParameterError("CSL mapping 'file' must be a non-empty name.")
        if Path(filename).suffix.lower() != ".csl":
            filename = _REPORT_CSL_FILENAME
        return {"file": Path(filename).name, "content": content}
    if isinstance(source, (str, os.PathLike)):
        raw = os.fspath(source)
        if not isinstance(raw, str) or not raw.strip():
            raise InvalidParameterError("csl path must be non-empty.")
        candidate = Path(raw).expanduser()
        if not candidate.is_file():
            raise FileNotFoundError(f"CSL style file not found: {candidate}")
        if candidate.suffix.lower() != ".csl":
            raise InvalidParameterError(
                f"CSL style file must use the .csl extension: {candidate}"
            )
        return {
            "file": _REPORT_CSL_FILENAME,
            "content": candidate.read_text(encoding="utf-8"),
        }
    raise InvalidParameterError(
        "csl must be a .csl file path or mapping with 'content'."
    )


def _bibtex_from_bibliography(bibliography: Mapping[str, Any]) -> str:
    entries = bibliography.get("entries") or []
    chunks = [
        str(entry.get("raw", "")).strip()
        for entry in entries
        if isinstance(entry, Mapping) and str(entry.get("raw", "")).strip()
    ]
    return "\n\n".join(chunks) + ("\n" if chunks else "")


def _manifest_from_result_or_input(
    result: Any,
    manifest: Mapping[str, Any] | Any | None,
) -> dict[str, Any]:
    if manifest is None:
        if not callable(getattr(result, "run_manifest", None)):
            raise InvalidParameterError(
                "manifest is required when the result does not provide run_manifest()."
            )
        return _strict_json_value(result.run_manifest())
    try:
        loaded = load_run_manifest(manifest)
    except TypeError as exc:
        raise InvalidParameterError(str(exc)) from exc
    return _strict_json_value(loaded)


def _normalize_correlations(model: Any) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    raw_groups = getattr(model, "_correlations", None) or []
    for entry in raw_groups:
        try:
            node_names, matrix = entry
        except (TypeError, ValueError):
            continue
        groups.append(
            _strict_json_value(
                {
                    "nodes": [str(name) for name in node_names],
                    "matrix": np.asarray(matrix, dtype=float).tolist(),
                }
            )
        )
    return groups


def _distribution_record(
    model: Any,
    result: Any,
    name: str,
    *,
    labels: Mapping[str, str] | None,
    units: Mapping[str, str] | None,
) -> dict[str, Any]:
    nodes = getattr(model, "_nodes", {})
    spec = nodes.get(name) if isinstance(nodes, Mapping) else None
    node_metadata = getattr(result, "node_metadata", None)
    node_meta: dict[str, Any] = {}
    if isinstance(node_metadata, Mapping):
        entry = node_metadata.get(name)
        if isinstance(entry, Mapping):
            node_meta = dict(entry)
    model_metadata = getattr(result, "metadata", None)
    distribution_data: dict[str, Any] = {}
    if spec is not None and isinstance(
        getattr(spec, "distribution", None), Distribution
    ):
        distribution_data = spec.distribution.to_dict()
    elif spec is not None:
        distribution_data = {
            "type": getattr(spec, "distribution", None),
            "parameters": copy.deepcopy(getattr(spec, "parameters", {}) or {}),
        }
    if not distribution_data.get("type"):
        distribution_data["type"] = node_meta.get("distribution")
    if not distribution_data.get("parameters") and node_meta.get("parameters"):
        distribution_data["parameters"] = copy.deepcopy(node_meta["parameters"])
    truncation = (
        distribution_data.get("truncation") or node_meta.get("truncation") or {}
    )
    unit = None
    if isinstance(units, Mapping) and name in units and units[name] is not None:
        unit = str(units[name])
    elif isinstance(model_metadata, Mapping):
        model_units = model_metadata.get("units")
        if isinstance(model_units, Mapping) and name in model_units:
            if model_units[name] is not None:
                unit = str(model_units[name])
    description = ""
    if spec is not None:
        description = str(
            getattr(spec, "description", "") or node_meta.get("description", "") or ""
        )
    else:
        description = str(node_meta.get("description", "") or "")
    label = name
    if isinstance(labels, Mapping) and name in labels and labels[name] is not None:
        label = str(labels[name])
    elif isinstance(model_metadata, Mapping):
        model_labels = model_metadata.get("labels")
        if isinstance(model_labels, Mapping) and name in model_labels:
            if model_labels[name] is not None:
                label = str(model_labels[name])
    return _strict_json_value(
        {
            "node": name,
            "distribution": distribution_data.get("type"),
            "parameters": copy.deepcopy(distribution_data.get("parameters") or {}),
            "truncation": {
                "lower": truncation.get("lower"),
                "upper": truncation.get("upper"),
            },
            "description": description,
            "label": label,
            "unit": unit,
        }
    )


def _node_records(
    model: Any, result: Any
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    inputs: list[dict[str, Any]] = []
    node_rows: list[dict[str, Any]] = []
    nodes = getattr(model, "_nodes", {})
    if not isinstance(nodes, Mapping):
        return inputs, node_rows
    result_metadata = getattr(result, "node_metadata", {})
    for name, spec in nodes.items():
        node_type = str(getattr(spec, "node_type", ""))
        description = str(getattr(spec, "description", "") or "")
        row: dict[str, Any] = {
            "node": str(name),
            "node_type": node_type,
            "description": description,
        }
        if isinstance(result_metadata, Mapping):
            meta = result_metadata.get(name)
            if isinstance(meta, Mapping):
                for key in ("operation", "expression", "incoming_nodes", "rowwise"):
                    if meta.get(key) is not None:
                        row[key] = meta[key]
        if node_type == "input":
            inputs.append(
                _strict_json_value(
                    {
                        "node": str(name),
                        "value": copy.deepcopy(getattr(spec, "value", None)),
                        "description": description,
                    }
                )
            )
            row["value"] = copy.deepcopy(getattr(spec, "value", None))
        elif node_type == "distribution":
            # Filled by the distribution table builder.
            row["distribution"] = None
        elif node_type in {"operation", "output"}:
            expression = getattr(spec, "expression_source", None)
            if expression is not None:
                row["expression"] = expression
            operation = getattr(spec, "operation_name", None)
            if operation is not None:
                row["operation"] = operation
            incoming = getattr(spec, "incoming_nodes", None)
            if incoming is not None:
                row["incoming_nodes"] = copy.deepcopy(incoming)
            row["rowwise"] = bool(getattr(spec, "rowwise", False))
        node_rows.append(_strict_json_value(row))
    return inputs, node_rows


def _normalize_sensitivity(
    result: Any,
    sensitivity: Any | None,
    *,
    include_sensitivity: bool,
    outputs: Sequence[str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    records: list[dict[str, Any]] = []
    runtime: dict[str, Any] = {}
    warnings: list[str] = []

    def add_result(item: Any) -> None:
        if not callable(getattr(item, "to_records", None)):
            raise InvalidParameterError(
                "sensitivity entries must provide to_records()."
            )
        output = getattr(item, "output", None)
        if output is not None:
            runtime[str(output)] = item
        records.extend(item.to_records())

    if sensitivity is not None:
        if callable(getattr(sensitivity, "to_records", None)):
            add_result(sensitivity)
        elif isinstance(sensitivity, Mapping):
            for value in sensitivity.values():
                if isinstance(value, Sequence) and not isinstance(
                    value, (str, bytes, bytearray)
                ):
                    for item in value:
                        if isinstance(item, Mapping):
                            records.append(copy.deepcopy(dict(item)))
                        else:
                            add_result(item)
                elif isinstance(value, Mapping):
                    records.append(copy.deepcopy(dict(value)))
                else:
                    add_result(value)
        elif isinstance(sensitivity, Sequence) and not isinstance(
            sensitivity, (str, bytes, bytearray)
        ):
            for item in sensitivity:
                if isinstance(item, Mapping):
                    records.append(copy.deepcopy(dict(item)))
                else:
                    add_result(item)
        else:
            add_result(sensitivity)
    elif include_sensitivity:
        from .sensitivity import sensitivity_analysis

        if outputs is not None:
            targets = tuple(outputs)
        else:
            targets = tuple(getattr(result, "output_names", ()) or ())
            if not targets:
                targets = tuple(getattr(result, "keys", lambda: ())())
        for output in targets:
            try:
                item = sensitivity_analysis(result, output)
            except Exception as exc:  # noqa: BLE001 - optional table degrades gracefully
                warnings.append(f"Sensitivity analysis skipped for {output!r}: {exc}")
                continue
            add_result(item)
    return _strict_json_value(records), runtime, warnings


def _normalize_scenarios(scenarios: Any | None) -> list[dict[str, Any]]:
    if scenarios is None:
        return []
    if callable(getattr(scenarios, "to_records", None)):
        records = scenarios.to_records()
    elif isinstance(scenarios, Mapping):
        raw_records = scenarios.get("records")
        if isinstance(raw_records, Sequence) and not isinstance(
            raw_records, (str, bytes, bytearray)
        ):
            records = list(raw_records)
        else:
            raise InvalidParameterError(
                "scenarios mapping must contain a 'records' sequence; pass a "
                "ScenarioComparison returned by run_scenarios()."
            )
    elif isinstance(scenarios, Sequence) and not isinstance(
        scenarios, (str, bytes, bytearray)
    ):
        records = list(scenarios)
        if not all(isinstance(item, Mapping) for item in records):
            raise InvalidParameterError(
                "scenarios sequence entries must be record mappings."
            )
    else:
        raise InvalidParameterError(
            "scenarios must be a precomputed ScenarioComparison or a sequence "
            "of record mappings."
        )
    return _strict_json_value([dict(item) for item in records])


def _build_figures(
    result: Any,
    summary_records: Sequence[Mapping[str, Any]],
    sensitivity_runtime: Mapping[str, Any],
    *,
    include_figures: bool,
    figure_format: str,
    outputs: Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    if not include_figures:
        return []
    if figure_format not in {"png", "svg", "pdf"}:
        raise InvalidParameterError("figure_format must be 'png', 'svg' or 'pdf'.")
    kind_by_node = {
        str(record.get("node")): str(record.get("kind") or "")
        for record in summary_records
        if isinstance(record, Mapping)
    }
    if outputs is None:
        selected_outputs = tuple(getattr(result, "output_names", ()) or ())
        if not selected_outputs:
            selected_outputs = tuple(kind_by_node)
    else:
        selected_outputs = tuple(str(node) for node in outputs)
    figures: list[dict[str, Any]] = []
    seen: set[str] = set()
    for node in selected_outputs:
        kind = kind_by_node.get(node, "")
        if kind not in {"continuous", "discrete", "boolean"}:
            continue
        figure_id = re.sub(r"[^A-Za-z0-9_]+", "_", f"{node}_histogram").strip("_")
        while figure_id in seen:
            figure_id += "_"
        seen.add(figure_id)
        path = f"figures/{figure_id}.{figure_format}"
        title = f"{node} distribution"
        caption = (
            f"Simulated distribution of {node!r} from "
            f"{getattr(result, 'nsim', None)} observations."
        )
        figures.append(
            _strict_json_value(
                {
                    "id": figure_id,
                    "kind": "histogram",
                    "node": str(node),
                    "output": str(node),
                    "title": title,
                    "caption": caption,
                    "alt_text": caption,
                    "path": path,
                    "format": figure_format,
                    "source": "SimulationResult values",
                }
            )
        )
    selected_set = set(selected_outputs)
    for output in sorted(
        str(name) for name in sensitivity_runtime if str(name) in selected_set
    ):
        figure_id = re.sub(r"[^A-Za-z0-9_]+", "_", f"{output}_tornado").strip("_")
        while figure_id in seen:
            figure_id += "_"
        seen.add(figure_id)
        path = f"figures/{figure_id}.{figure_format}"
        title = f"{output} sensitivity"
        caption = f"Sensitivity tornado chart for {output!r}."
        figures.append(
            _strict_json_value(
                {
                    "id": figure_id,
                    "kind": "tornado",
                    "node": output,
                    "output": output,
                    "title": title,
                    "caption": caption,
                    "alt_text": caption,
                    "path": path,
                    "format": figure_format,
                    "source": "SensitivityResult from SimulationResult values",
                }
            )
        )
    return figures


def _convergence_records(
    summary_records: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for record in summary_records:
        if not isinstance(record, Mapping):
            continue
        convergence = record.get("convergence")
        if not isinstance(convergence, Mapping):
            convergence = {
                key: record.get(key)
                for key in (
                    "method",
                    "valid_count",
                    "n_batches",
                    "batch_size",
                    "mean_std_error",
                    "ci_half_width",
                    "relative_ci_half_width",
                    "effective_sample_size",
                    "converged",
                    "convergence_tolerance",
                    "warnings",
                )
            }
        records.append(
            _strict_json_value(
                {
                    "node": record.get("node"),
                    "node_type": record.get("node_type"),
                    "method": convergence.get("method")
                    or record.get("method")
                    or "batch_means",
                    "valid_count": convergence.get("n_valid")
                    or record.get("valid_count"),
                    "n_batches": convergence.get("n_batches")
                    or record.get("n_batches"),
                    "batch_size": convergence.get("batch_size")
                    or record.get("batch_size"),
                    "mean_std_error": convergence.get("mean_std_error"),
                    "ci_half_width": convergence.get("ci_half_width"),
                    "relative_ci_half_width": convergence.get("relative_ci_half_width"),
                    "effective_sample_size": convergence.get("effective_sample_size"),
                    "converged": convergence.get("converged"),
                    "tolerance": convergence.get("tolerance")
                    or record.get("convergence_tolerance"),
                    "warnings": list(convergence.get("warnings") or []),
                }
            )
        )
    return records


def build_report_bundle(
    model: Any,
    result: Any,
    *,
    manifest: Mapping[str, Any] | Any | None = None,
    metadata: Mapping[str, Any] | None = None,
    assumptions: Sequence[str] | str | None = None,
    bibliography: Any | None = None,
    csl: str | os.PathLike[str] | Mapping[str, Any] | None = None,
    sensitivity: Any | None = None,
    scenarios: Any | None = None,
    include_sensitivity: bool = True,
    include_figures: bool = True,
    include_model_dag: bool | None = None,
    model_dag: Mapping[str, Any] | bool | None = None,
    confidence_levels: Sequence[float] | float = (0.95,),
    risk_tail: str = "upper",
    labels: Mapping[str, str] | None = None,
    units: Mapping[str, str] | None = None,
    summary_options: Mapping[str, Any] | None = None,
    figure_format: str = "png",
    audience: str | None = None,
    sections: Sequence[str] | str | None = None,
    outputs: str | Sequence[str] | None = None,
    branding: Mapping[str, Any] | None = None,
    stoplight_thresholds: Sequence[float] | float | None = None,
    stoplight_tail: str | None = None,
    stoplight_labels: Sequence[str] | Mapping[str, str] | None = None,
) -> ReportBundle:
    """Build a versioned, JSON-safe report data bundle without running simulations.

    Parameters
    ----------
    model : skrisk.model.Model
        Model that produced ``result``. Used for node/distribution/correlation
        tables, metadata and assumptions.
    result : skrisk.results.SimulationResult
        Precomputed simulation result. Summary, risk, sensitivity and figure
        data are derived from its stored values only.
    manifest : mapping or path, optional
        Run manifest to record in provenance. Defaults to
        ``result.run_manifest()``.
    metadata : mapping, optional
        Metadata overrides merged over model/result metadata (title,
        subtitle, description, authors, organization, client, date, version,
        keywords, assumptions, limitations, citations, ...).
    assumptions : str or sequence of str, optional
        Explicit assumptions overriding model metadata.
    bibliography : path, str, mapping or sequence, optional
        Bibliography source. A ``.bib`` file is parsed and retained, strings
        become citation entries, mappings/sequences provide structured entries
        or entries with ``id``, ``title``, ``authors`` and ``year`` fields.
        Defaults to citations merged from the model, result and run-manifest
        metadata.
    csl : path-like or mapping, optional
        Optional Citation Style Language (``.csl``) style file staged as
        ``citation-style.csl`` and recorded in the bibliography contract.
    sensitivity : SensitivityResult, sequence or mapping, optional
        Precomputed local sensitivity results. When omitted and
        ``include_sensitivity=True``, local sensitivity is derived from the
        precomputed result values for each output (never by re-running a
        simulation).
    scenarios : ScenarioComparison or sequence, optional
        Precomputed scenario comparison (for example from
        :func:`skrisk.scenarios.run_scenarios`). Scenario comparisons are
        never executed implicitly.
    include_sensitivity : bool, default True
        Derive local sensitivity tables from the result when ``sensitivity``
        is not supplied.
    include_figures : bool, default True
        Include histogram/tornado figure descriptors for numeric outputs.
    include_model_dag : bool, optional
        Explicitly enable or suppress the model DAG diagram and section.
        Defaults to report settings/branding configuration or enabled.
    model_dag : mapping or bool, optional
        Model DAG configuration override (``enabled``, ``theme``,
        ``show_params``, ``compact``, ``include_validation``, ``title``,
        ``caption``, ``alt_text``) or boolean suppression.
    confidence_levels : float or sequence of float, default (0.95,)
        Confidence levels for VaR/CVaR risk metrics.
    risk_tail : {"upper", "lower"}, default "upper"
        Tail used for risk metrics.
    labels, units : mapping, optional
        Display labels and units forwarded to risk metrics and tables.
    summary_options : mapping, optional
        Keyword options forwarded to ``result.summary()``.
    figure_format : {"png", "svg", "pdf"}, default "png"
        Figure file format descriptor extension.
    audience : {"consulting", "technical", "academic"}, optional
        Section preset used when ``sections`` is not supplied. Defaults to
        consulting (all sections including the executive summary); technical
        omits the executive summary; academic selects the scholarly manuscript
        sections (introduction, methods, results, discussion, conclusions,
        appendices, bibliography).
    sections : str or sequence of str, optional
        Explicit ordered section selection overriding ``audience``. Accepts
        canonical IDs, ``-``/``_`` aliases, comma-separated strings or
        ``"all"``.
    outputs : str or sequence of str, optional
        Output node names to include in summary, risk, stoplight, sensitivity
        and figure tables. Defaults to all declared outputs.
    branding : mapping, optional
        Branding overrides (name, logo, colors, typography, contact, footer,
        classification) merged with model metadata/report settings.
    stoplight_thresholds : float or sequence of float, optional
        Strictly increasing cut points for stoplight probability bands. When
        omitted the stoplight table is empty and renders a clear placeholder.
    stoplight_tail : {"upper", "lower"}, optional
        Tail used for stoplight probabilities; defaults to ``risk_tail``.
    stoplight_labels : sequence of str or mapping, optional
        Band labels or output-node display labels for stoplight records.

    Returns
    -------
    ReportBundle
        Versioned contract object with runtime result/sensitivity references
        for later figure materialization (runtime references are not part of
        the serialized contract).
    """
    if not isinstance(getattr(model, "_nodes", None), Mapping):
        raise InvalidParameterError(
            "build_report_bundle expects a Model as its first argument."
        )
    if not hasattr(result, "_values") or not callable(getattr(result, "summary", None)):
        raise InvalidParameterError(
            "build_report_bundle expects a SimulationResult as its second argument."
        )
    if summary_options is not None and not isinstance(summary_options, Mapping):
        raise InvalidParameterError("summary_options must be a mapping.")
    layout = _normalize_layout(audience, sections)
    selected_outputs = _resolve_report_outputs(result, outputs)
    layout["outputs"] = list(selected_outputs)
    manifest_data = _manifest_from_result_or_input(result, manifest)
    manifest_metadata = manifest_data.get("metadata")
    merged_metadata = _normalize_metadata(
        model,
        result,
        metadata=metadata,
        assumptions=assumptions,
        manifest_metadata=(
            manifest_metadata if isinstance(manifest_metadata, Mapping) else None
        ),
    )
    branding_section = _normalize_contract_branding(model, merged_metadata, branding)
    model_provenance = (
        manifest_data.get("model")
        if isinstance(manifest_data.get("model"), Mapping)
        else {}
    )
    model_section = _strict_json_value(
        {
            "format_version": getattr(model, "format_version", None),
            "schema_version": getattr(model, "schema_version", None),
            "hash": model_provenance.get("hash") or manifest_data.get("model_hash"),
            "hash_kind": model_provenance.get("hash_kind"),
            "portable": model_provenance.get("portable"),
            "metadata": copy.deepcopy(getattr(model, "metadata", {}) or {}),
            "report_settings": copy.deepcopy(
                getattr(model, "report_settings", {}) or {}
            ),
            "nodes": list(getattr(model, "node_names", ()) or ()),
            "outputs": list(getattr(model, "output_names", ()) or ()),
        }
    )
    model_dag_config = _resolve_model_dag_config(
        model,
        merged_metadata,
        branding_section,
        include_model_dag=include_model_dag,
        model_dag=model_dag,
    )
    model_dag_section = _build_model_dag_descriptor(
        model,
        merged_metadata,
        model_dag_config,
        model_provenance=model_provenance,
        manifest_data=manifest_data,
    )
    summary_kwargs = dict(summary_options or {})
    summary_kwargs.setdefault("nodes", selected_outputs)
    summary = result.summary(**summary_kwargs)
    summary_records = _strict_json_value(summary.to_records())
    risk = result.risk_metrics(
        nodes=selected_outputs,
        confidence_levels=confidence_levels,
        tail=risk_tail,
        labels=labels,
        units=units,
    )
    risk_records = _strict_json_value(risk.to_records())
    stoplight_records: list[dict[str, Any]] = []
    stoplight_config: dict[str, Any] = {}
    if stoplight_thresholds is not None:
        stoplight = result.stoplight(
            selected_outputs,
            stoplight_thresholds,
            tail=stoplight_tail if stoplight_tail is not None else risk_tail,
            labels=stoplight_labels,
            units=units,
        )
        stoplight_records = _strict_json_value(stoplight.to_records())
        stoplight_config = copy.deepcopy(stoplight.config)
    sensitivity_records, sensitivity_runtime, sensitivity_warnings = (
        _normalize_sensitivity(
            result,
            sensitivity,
            include_sensitivity=include_sensitivity,
            outputs=selected_outputs,
        )
    )
    scenario_records = _normalize_scenarios(scenarios)
    inputs, node_rows = _node_records(model, result)
    distribution_names = [
        name
        for name, spec in getattr(model, "_nodes", {}).items()
        if getattr(spec, "node_type", None) == "distribution"
    ]
    distributions = [
        _distribution_record(
            model,
            result,
            name,
            labels=labels,
            units=units,
        )
        for name in distribution_names
    ]
    node_rows_by_name = {str(row.get("node")): row for row in node_rows}
    for distribution in distributions:
        row = node_rows_by_name.get(str(distribution["node"]))
        if row is not None:
            row["distribution"] = distribution["distribution"]
    tables = _strict_json_value(
        {
            "inputs": inputs,
            "distributions": distributions,
            "nodes": node_rows,
            "correlations": {
                "groups": _normalize_correlations(model),
                "diagnostics": copy.deepcopy(
                    getattr(result, "correlation_diagnostics", {}) or {}
                ),
            },
            "summary": summary_records,
            "convergence": _convergence_records(summary_records),
            "risk_metrics": risk_records,
            "stoplight": stoplight_records,
            "sensitivity": sensitivity_records,
            "scenarios": scenario_records,
        }
    )
    bibliography_section = _strict_json_value(
        _build_bibliography(merged_metadata, bibliography)
    )
    csl_section = _load_csl(csl)
    if csl_section is not None:
        bibliography_section["csl"] = csl_section
    figures = _build_figures(
        result,
        summary_records,
        sensitivity_runtime,
        include_figures=include_figures,
        figure_format=figure_format,
        outputs=selected_outputs,
    )
    manifest_section = _strict_json_value(manifest_data)
    result_checksum = manifest_data.get("result_checksum") or getattr(
        result, "result_checksum", None
    )
    result_checksums = manifest_data.get("result_checksums")
    if result_checksums is None and isinstance(manifest_data.get("result"), Mapping):
        result_checksums = manifest_data["result"].get("checksums")
    provenance = _strict_json_value(
        {
            "manifest_file": _REPORT_MANIFEST_FILENAME,
            "manifest_sha256": hashlib.sha256(
                _json_text(manifest_section).encode("utf-8")
            ).hexdigest(),
            "manifest_version": manifest_section.get("manifest_version"),
            "kind": manifest_section.get("kind"),
            "model": copy.deepcopy(model_provenance),
            "model_hash": model_provenance.get("hash")
            or manifest_section.get("model_hash"),
            "environment": copy.deepcopy(manifest_section.get("environment")),
            "input_data": copy.deepcopy(manifest_section.get("input_data")),
            "command": copy.deepcopy(manifest_section.get("command")),
            "timestamps": copy.deepcopy(manifest_section.get("timestamps")),
            "result_checksum": result_checksum,
            "result_checksums": copy.deepcopy(result_checksums),
            "manifest": manifest_section,
        }
    )
    run_section = _strict_json_value(
        {
            "seed": getattr(result, "seed", None),
            "seed_encoding": manifest_section.get("seed_encoding"),
            "seed_fingerprint": manifest_section.get("seed_fingerprint"),
            "nsim": getattr(result, "nsim", None),
            "sampling_method": getattr(result, "sampling_method", None),
            "sampling_config": copy.deepcopy(
                getattr(result, "sampling_config", {}) or {}
            ),
            "rng_scheme_version": getattr(result, "rng_scheme_version", None),
            "run_config": copy.deepcopy(getattr(result, "run_config", {}) or {}),
            "metadata": copy.deepcopy(getattr(result, "metadata", {}) or {}),
            "outputs": list(getattr(result, "output_names", ()) or ()),
            "model_hash": model_provenance.get("hash")
            or manifest_section.get("model_hash"),
            "result_checksum": result_checksum,
            "result_checksums": copy.deepcopy(result_checksums),
            "manifest_version": manifest_section.get("manifest_version"),
        }
    )
    contract = _strict_json_value(
        {
            "kind": REPORT_BUNDLE_KIND,
            "format_version": REPORT_BUNDLE_VERSION,
            "generated_by": {
                "package": "scikit-risk",
                "version": _package_version(),
            },
            "metadata": merged_metadata,
            "model": model_section,
            "run": run_section,
            "tables": tables,
            "figures": figures,
            "model_dag": model_dag_section,
            "bibliography": bibliography_section,
            "provenance": provenance,
            "layout": layout,
            "branding": branding_section,
            "analysis": {
                "summary": copy.deepcopy(summary.config),
                "risk_metrics": copy.deepcopy(risk.config),
                "stoplight": copy.deepcopy(stoplight_config),
                "sensitivity_warnings": list(sensitivity_warnings),
                "sensitivity_outputs": sorted(sensitivity_runtime),
                "scenario_count": len(scenario_records),
            },
        }
    )
    bundle = ReportBundle.from_dict(contract)
    object.__setattr__(
        bundle,
        "_runtime",
        {
            "result": result,
            "sensitivity": sensitivity_runtime,
            "model": model,
        },
    )
    return bundle


def _safe_relative_path(root: Path, relative: Any) -> Path:
    if not isinstance(relative, (str, os.PathLike)):
        raise SerializationError("Bundle artifact paths must be strings.")
    raw = Path(os.fspath(relative))
    if raw.is_absolute() or ".." in raw.parts or not raw.parts:
        raise SerializationError(f"Unsafe relative bundle artifact path: {relative!r}.")
    root_resolved = root.expanduser().resolve(strict=False)
    target = (root_resolved / raw).resolve(strict=False)
    try:
        target.relative_to(root_resolved)
    except ValueError as exc:
        raise SerializationError(
            f"Bundle artifact path escapes output directory: {relative!r}."
        ) from exc
    return target


def _validate_output_directory(
    output_dir: str | Path,
    *,
    overwrite: bool,
    label: str = "output_dir",
) -> Path:
    try:
        raw = os.fspath(output_dir)
    except TypeError as exc:
        raise InvalidParameterError("output_dir must be a filesystem path.") from exc
    if not isinstance(raw, str) or not raw.strip():
        raise InvalidParameterError(
            "output_dir must be an explicit non-empty directory path."
        )
    path = Path(raw).expanduser()
    if path.exists():
        if not path.is_dir():
            raise NotADirectoryError(f"Report output path is not a directory: {path}")
    else:
        ancestor = path.parent
        while not ancestor.exists() and ancestor != ancestor.parent:
            ancestor = ancestor.parent
        if ancestor.exists() and not ancestor.is_dir():
            raise NotADirectoryError(
                f"Report output path has a non-directory parent: {path}"
            )
    if not overwrite and path.exists() and any(path.iterdir()):
        raise FileExistsError(
            f"Report output directory is not empty: {path}; pass overwrite=True "
            "to replace generated artifacts."
        )
    return path


def _json_text(payload: Mapping[str, Any]) -> str:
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


def _write_json_file(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_json_text(payload), encoding="utf-8", newline="\n")


def _copy_traversable(source: Any, destination: Path) -> None:
    if source.is_dir():
        destination.mkdir(parents=True, exist_ok=True)
        for child in source.iterdir():
            _copy_traversable(child, destination / child.name)
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())


def _validate_template_dir(template_dir: str | Path | None) -> Path | None:
    if template_dir is None:
        return None
    source = Path(template_dir).expanduser()
    if not source.exists():
        raise FileNotFoundError(f"Report template directory not found: {source}")
    if not source.is_dir():
        raise NotADirectoryError(f"Report template path is not a directory: {source}")
    return source


def _validate_brand_source(
    brand_file: str | Path | Mapping[str, Any] | None,
) -> Path | Mapping[str, Any] | None:
    if brand_file is None:
        return None
    if isinstance(brand_file, Mapping):
        return _strict_json_value(copy.deepcopy(dict(brand_file)))
    if isinstance(brand_file, (str, os.PathLike)):
        raw = os.fspath(brand_file)
        if not isinstance(raw, str) or not raw.strip():
            raise InvalidParameterError("brand_file path must be non-empty.")
        source = Path(raw).expanduser()
        if not source.exists():
            raise FileNotFoundError(f"Report brand file not found: {source}")
        if not source.is_file():
            raise NotADirectoryError(f"Report brand path is not a file: {source}")
        return source
    raise InvalidParameterError(
        "brand_file must be a YAML file path or a brand mapping."
    )


def _copy_template(
    template_dir: str | Path | None,
    destination: Path,
    *,
    template: str = "report",
) -> None:
    source = _validate_template_dir(template_dir)
    if source is not None:
        shutil.copytree(source, destination, dirs_exist_ok=True)
        return
    template_kind = _normalize_template_name(template)
    resource = resource_files("skrisk")
    for part in _TEMPLATE_RESOURCES[template_kind]:
        resource = resource.joinpath(part)
    try:
        _copy_traversable(resource, destination)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"Packaged Quarto {template_kind!r} template is missing; "
            "reinstall scikit-risk."
        ) from exc


def copy_report_template(
    destination: str | Path,
    *,
    template: str = "report",
    overwrite: bool = False,
) -> Path:
    """Copy a packaged Quarto report template to an explicit directory.

    Parameters
    ----------
    destination : str or pathlib.Path
        Explicit directory where the template files will be copied. This is
        the extension point for customizing ``_quarto.yml``, ``brand.yml``,
        ``styles.css`` or ``report.qmd`` before passing the directory as
        ``template_dir`` to :func:`render_report`.
    template : {"report", "academic"}, default "report"
        Packaged template to copy. ``"academic"`` copies the scholarly
        manuscript template with abstract, methods, results, discussion,
        conclusions, appendix and bibliography structure. Aliases
        ``"default"``/``"consulting"`` map to ``"report"`` and
        ``"manuscript"`` maps to ``"academic"``.
    overwrite : bool, default False
        Allow copying into a non-empty existing directory.

    Returns
    -------
    pathlib.Path
        The destination directory containing the copied template.
    """
    template_kind = _normalize_template_name(template)
    target = _validate_output_directory(
        destination, overwrite=overwrite, label="destination"
    )
    target.mkdir(parents=True, exist_ok=True)
    _copy_template(None, target, template=template_kind)
    return target


def find_quarto(quarto: str | Path | None = None) -> str:
    """Locate the external ``quarto`` CLI executable.

    Parameters
    ----------
    quarto : str or pathlib.Path, optional
        Explicit executable name or path. Defaults to ``"quarto"`` on PATH.

    Returns
    -------
    str
        Resolved executable path.

    Raises
    ------
    FileNotFoundError
        If Quarto is not available, with installation guidance.
    InvalidParameterError
        If an empty executable path is supplied.
    """
    candidate = "quarto" if quarto is None else os.fspath(quarto)
    if not isinstance(candidate, str) or not candidate.strip():
        raise InvalidParameterError("quarto executable path must be non-empty.")
    resolved = shutil.which(candidate)
    if resolved is None:
        raise FileNotFoundError(
            f"The 'quarto' CLI was not found ({candidate!r}). "
            + _QUARTO_INSTALL_GUIDANCE
        )
    return resolved


def _version_for_executable(executable: str) -> str:
    try:
        completed = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Cannot run 'quarto --version': {exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise RuntimeError(
            f"'quarto --version' exited with code {completed.returncode}"
            + (f": {detail}" if detail else ".")
        )
    output = (completed.stdout or completed.stderr or "").strip()
    return output.splitlines()[0].strip() if output else "unknown"


def _parse_quarto_version(version: str) -> tuple[int, int, int]:
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", str(version))
    if match is None:
        raise RuntimeError(
            f"Could not parse Quarto version {version!r}; reporting requires "
            f"Quarto >= {MIN_QUARTO_VERSION}."
        )
    major, minor, patch = match.groups()
    return (int(major), int(minor), int(patch or 0))


def _validate_quarto_version(version: str) -> str:
    parsed = _parse_quarto_version(version)
    if parsed < _MIN_QUARTO_VERSION_TUPLE:
        raise RuntimeError(
            f"Quarto {version} is too old; scikit-risk reporting requires "
            f"Quarto >= {MIN_QUARTO_VERSION}. Upgrade from "
            "https://quarto.org/docs/get-started/."
        )
    return version


def _require_typst() -> str:
    resolved = shutil.which("typst")
    if resolved is None:
        raise FileNotFoundError(_TYPST_INSTALL_GUIDANCE)
    return resolved


def quarto_version(quarto: str | Path | None = None) -> str:
    """Return the installed Quarto CLI version string.

    Parameters
    ----------
    quarto : str or pathlib.Path, optional
        Explicit executable name or path. Defaults to ``"quarto"`` on PATH.

    Returns
    -------
    str
        Version reported by ``quarto --version``.
    """
    return _version_for_executable(find_quarto(quarto))


def _render_figure(
    figure: Mapping[str, Any],
    *,
    result: Any | None,
    sensitivity_runtime: Mapping[str, Any],
    target: Path,
    source_root: Path | None,
) -> None:
    relative = str(figure.get("path") or "")
    kind = str(figure.get("kind") or "")
    if result is not None:
        from .visualization import plot_histogram, plot_tornado

        target.parent.mkdir(parents=True, exist_ok=True)
        if kind == "histogram":
            node = str(figure.get("node") or "")
            if node not in result:
                raise InvalidParameterError(
                    f"Cannot render figure for unknown result node {node!r}."
                )
            plot_histogram(result[node], name=node, save_path=target, close=True)
            return
        if kind == "tornado":
            output = str(figure.get("output") or figure.get("node") or "")
            sensitivity_result = sensitivity_runtime.get(output)
            if sensitivity_result is None:
                from .sensitivity import sensitivity_analysis

                sensitivity_result = sensitivity_analysis(result, output)
            plot_tornado(
                sensitivity_result,
                output=output,
                save_path=target,
                close=True,
            )
            return
        if source_root is not None:
            source = _safe_relative_path(source_root, relative)
            if source.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                return
        raise InvalidParameterError(
            f"Unsupported figure kind {kind!r} for {relative!r}."
        )
    if source_root is not None:
        source = _safe_relative_path(source_root, relative)
        if not source.is_file():
            raise FileNotFoundError(
                f"Figure file not found in report bundle source: {source}. "
                "Pass result=... to regenerate figures from a simulation result."
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.resolve() != target.resolve():
            shutil.copyfile(source, target)
        return
    raise FileNotFoundError(
        f"Cannot materialize report figure {relative!r}: no simulation result or "
        "source bundle directory is available. Pass result=... when writing a "
        "loaded report bundle."
    )


def _materialize_csl(
    bibliography: Mapping[str, Any],
    target_root: Path,
) -> Path | None:
    csl = bibliography.get("csl")
    if csl is None:
        return None
    if not isinstance(csl, Mapping):
        raise SerializationError("Report bibliography 'csl' entry must be an object.")
    content = csl.get("content")
    if not isinstance(content, str) or not content.strip():
        raise SerializationError("Report bibliography CSL content must be text.")
    filename = csl.get("file") or _REPORT_CSL_FILENAME
    if not isinstance(filename, str) or not filename.strip():
        raise SerializationError("Report bibliography CSL file name must be text.")
    safe_name = Path(filename).name
    if Path(safe_name).suffix.lower() != ".csl":
        safe_name = _REPORT_CSL_FILENAME
    target = _safe_relative_path(target_root, safe_name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")
    return target


def _model_dag_asset_specs(descriptor: Any) -> list[tuple[str, str]]:
    if not isinstance(descriptor, Mapping) or not bool(descriptor.get("enabled", True)):
        return []
    specs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def _add(path_value: Any, format_value: Any) -> None:
        if not isinstance(path_value, (str, os.PathLike)):
            return
        relative = os.fspath(path_value).strip()
        if not relative:
            return
        fmt = str(format_value or "").strip().lower()
        if not fmt:
            suffix = Path(relative).suffix.lower().lstrip(".")
            fmt = "svg" if suffix == "svg" else "png" if suffix == "png" else ""
        if fmt not in {"svg", "png"}:
            return
        key = (relative, fmt)
        if key not in seen:
            seen.add(key)
            specs.append(key)

    for collection_key in ("assets", "figure_assets"):
        collection = descriptor.get(collection_key)
        if isinstance(collection, Mapping):
            for fmt_name in ("svg", "png"):
                entry = collection.get(fmt_name)
                if isinstance(entry, Mapping):
                    _add(entry.get("path"), entry.get("format") or fmt_name)
                else:
                    _add(entry, fmt_name)
        elif isinstance(collection, Sequence) and not isinstance(
            collection, (str, bytes, bytearray)
        ):
            for entry in collection:
                if isinstance(entry, Mapping):
                    _add(entry.get("path"), entry.get("format"))
    for key, fmt_name in (
        ("path", None),
        ("svg_path", "svg"),
        ("png_path", "png"),
        ("vector_path", "svg"),
        ("raster_path", "png"),
        ("raster_fallback", "png"),
        ("figure_svg_path", "svg"),
        ("figure_png_path", "png"),
    ):
        _add(descriptor.get(key), fmt_name)
    return specs


def _materialize_model_dag_assets(
    data: Mapping[str, Any],
    target_root: Path,
    *,
    model: Any | None,
    source_root: Path | None,
) -> list[Path]:
    descriptor = data.get("model_dag")
    specs = _model_dag_asset_specs(descriptor)
    if not specs or not isinstance(descriptor, Mapping):
        return []
    paths: list[Path] = []
    if model is not None:
        try:
            validation_report = model.validate()
        except Exception:  # pragma: no cover - defensive for unusual model objects
            validation_report = None
        title = str(descriptor.get("title") or "").strip() or None
        dag = build_model_dag(model, report=validation_report, title=title)
        theme = str(descriptor.get("theme") or "light")
        show_params = bool(descriptor.get("show_params", True))
        compact = bool(descriptor.get("compact", False))
        include_validation = bool(descriptor.get("include_validation", True))
        rendered: dict[str, bytes] = {}
        for format_name in sorted({fmt for _, fmt in specs}):
            rendered_value = render_model_dag(
                dag,
                format=format_name,
                theme=theme,
                show_params=show_params,
                compact=compact,
                include_validation=include_validation,
            )
            rendered[format_name] = (
                rendered_value.encode("utf-8")
                if isinstance(rendered_value, str)
                else rendered_value
            )
        for relative, format_name in specs:
            target = _safe_relative_path(target_root, relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(rendered[format_name])
            paths.append(target)
        return paths
    if source_root is not None:
        for relative, format_name in specs:
            target = _safe_relative_path(target_root, relative)
            source: Path | None = None
            candidate = _safe_relative_path(source_root, relative)
            if candidate.is_file():
                source = candidate
            else:
                for alternate, alternate_format in specs:
                    if alternate_format != format_name:
                        continue
                    alternate_path = _safe_relative_path(source_root, alternate)
                    if alternate_path.is_file():
                        source = alternate_path
                        break
            if source is None:
                raise FileNotFoundError(
                    "Model DAG asset file not found in report bundle source: "
                    f"{relative}. Pass model=... to regenerate the DAG diagram."
                )
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.resolve() != target.resolve():
                shutil.copyfile(source, target)
            paths.append(target)
        return paths
    relative = specs[0][0]
    raise FileNotFoundError(
        f"Cannot materialize report model DAG asset {relative!r}: no model or "
        "source bundle directory is available. Pass model=... when writing a "
        "loaded report bundle."
    )


def _model_dag_artifact_paths(
    descriptor: Any,
    output_root: Path,
) -> tuple[Path | None, Path | None, tuple[Path, ...]]:
    if not isinstance(descriptor, Mapping) or not bool(descriptor.get("enabled", True)):
        return None, None, ()
    specs = _model_dag_asset_specs(descriptor)
    assets: list[Path] = []
    for relative, _format in specs:
        target = _safe_relative_path(output_root, relative)
        if target.is_file() and target not in assets:
            assets.append(target)
    svg_path: Path | None = None
    png_path: Path | None = None
    for key in ("svg_path", "figure_svg_path", "path", "vector_path"):
        raw = descriptor.get(key)
        if isinstance(raw, (str, os.PathLike)):
            candidate = _safe_relative_path(output_root, os.fspath(raw))
            if candidate.is_file():
                svg_path = candidate
                break
    for key in ("png_path", "figure_png_path", "raster_fallback", "raster_path"):
        raw = descriptor.get(key)
        if isinstance(raw, (str, os.PathLike)):
            candidate = _safe_relative_path(output_root, os.fspath(raw))
            if candidate.is_file():
                png_path = candidate
                break
    if svg_path is None:
        svg_path = next((path for path in assets if path.suffix == ".svg"), None)
    if png_path is None:
        png_path = next((path for path in assets if path.suffix == ".png"), None)
    return svg_path, png_path, tuple(assets)


def _materialize_bundle(
    bundle: ReportBundle,
    target_root: Path,
    *,
    result: Any | None = None,
    model: Any | None = None,
) -> list[Path]:
    data = bundle.data
    report_json = target_root / REPORT_BUNDLE_FILENAME
    report_json.parent.mkdir(parents=True, exist_ok=True)
    report_json.write_text(bundle.to_json(), encoding="utf-8", newline="\n")
    manifest = data.get("provenance", {}).get("manifest")
    if not isinstance(manifest, Mapping):
        raise SerializationError(
            "Report bundle provenance is missing the manifest mapping."
        )
    manifest_path = target_root / _REPORT_MANIFEST_FILENAME
    _write_json_file(manifest_path, manifest)
    bibliography = data.get("bibliography")
    if not isinstance(bibliography, Mapping):
        raise SerializationError("Report bundle bibliography must be an object.")
    bibliography_path = target_root / _REPORT_BIBLIOGRAPHY_FILENAME
    bibliography_path.parent.mkdir(parents=True, exist_ok=True)
    bibliography_path.write_text(
        _bibtex_from_bibliography(bibliography),
        encoding="utf-8",
        newline="\n",
    )
    _materialize_csl(bibliography, target_root)
    result_obj = result if result is not None else bundle._runtime.get("result")
    sensitivity_runtime = bundle._runtime.get("sensitivity") or {}
    if not isinstance(sensitivity_runtime, Mapping):
        sensitivity_runtime = {}
    source_root = bundle._source_path.parent if bundle._source_path else None
    figure_paths: list[Path] = []
    figures = data.get("figures")
    if not isinstance(figures, list):
        raise SerializationError("Report bundle figures must be a list.")
    for figure in figures:
        if not isinstance(figure, Mapping):
            raise SerializationError("Report bundle figure entries must be objects.")
        relative = figure.get("path")
        target = _safe_relative_path(target_root, relative)
        _render_figure(
            figure,
            result=result_obj,
            sensitivity_runtime=sensitivity_runtime,
            target=target,
            source_root=source_root,
        )
        figure_paths.append(target)
    model_obj = model if model is not None else bundle._runtime.get("model")
    _materialize_model_dag_assets(
        data,
        target_root,
        model=model_obj,
        source_root=source_root,
    )
    return figure_paths


def write_report_bundle(
    bundle: ReportBundle | Mapping[str, Any],
    output_dir: str | Path,
    *,
    result: Any | None = None,
    model: Any | None = None,
    overwrite: bool = True,
) -> ReportArtifacts:
    """Write a report data bundle to an explicit output directory.

    Writes ``report.json`` (versioned data contract), ``manifest.json``, the
    bibliography file ``references.bib`` and declared figure files under
    ``figures/``. No files are written to the current working directory.

    Parameters
    ----------
    bundle : ReportBundle or mapping
        Report bundle from :func:`build_report_bundle` or a loaded contract.
    output_dir : str or pathlib.Path
        Explicit output directory.
    result : SimulationResult, optional
        Result used to render figures when the bundle was loaded from JSON.
        Bundles created by :func:`build_report_bundle` already carry their
        runtime result reference.
    model : Model, optional
        Model used to regenerate the model DAG assets when the bundle was
        loaded from JSON and no source bundle directory is available.
    overwrite : bool, default True
        If false, fail before writing when the output directory is non-empty.

    Returns
    -------
    ReportArtifacts
        Paths to the generated bundle artifacts (with an empty ``rendered``
        mapping).
    """
    output_path = _validate_output_directory(output_dir, overwrite=overwrite)
    report_bundle = (
        bundle if isinstance(bundle, ReportBundle) else ReportBundle.from_dict(bundle)
    )
    output_path.mkdir(parents=True, exist_ok=True)
    _materialize_bundle(
        report_bundle,
        output_path,
        result=result,
        model=model,
    )
    figures = tuple(
        output_path / str(figure.get("path"))
        for figure in report_bundle.data.get("figures", [])
        if isinstance(figure, Mapping)
    )
    model_dag_svg, model_dag_png, model_dag_assets = _model_dag_artifact_paths(
        report_bundle.data.get("model_dag"),
        output_path,
    )
    return ReportArtifacts(
        output_dir=output_path,
        report_json=output_path / REPORT_BUNDLE_FILENAME,
        manifest_path=output_path / _REPORT_MANIFEST_FILENAME,
        bibliography_path=output_path / _REPORT_BIBLIOGRAPHY_FILENAME,
        figures=figures,
        rendered={},
        project_dir=None,
        command=(),
        quarto_version=None,
        model_dag_svg=model_dag_svg,
        model_dag_png=model_dag_png,
        model_dag_assets=model_dag_assets,
    )


def load_report_bundle(source: Any) -> ReportBundle:
    """Load and validate a versioned report bundle from disk or text.

    Parameters
    ----------
    source : path, str, bytes, stream or mapping
        ``report.json`` path, JSON text/bytes, readable text stream or an
        already-decoded mapping.

    Returns
    -------
    ReportBundle
        Validated bundle. When loaded from a file, the source directory is
        remembered so figure files can be copied during re-rendering.
    """
    if isinstance(source, ReportBundle):
        return source
    source_path: Path | None = None
    if isinstance(source, Mapping):
        return ReportBundle.from_dict(source)
    if hasattr(source, "read"):
        text = source.read()
        return ReportBundle.from_json(text)
    if isinstance(source, (str, bytes, os.PathLike)):
        if isinstance(source, bytes):
            return ReportBundle.from_json(source)
        raw = os.fspath(source)
        candidate = Path(raw).expanduser()
        try:
            is_file = candidate.is_file()
        except OSError:
            is_file = False
        if is_file:
            source_path = candidate.resolve()
            try:
                text = candidate.read_text(encoding="utf-8")
            except OSError as exc:
                raise SerializationError(
                    f"Cannot read report bundle {candidate}: {exc}"
                ) from exc
            bundle = ReportBundle.from_json(text)
            object.__setattr__(bundle, "_source_path", source_path)
            return bundle
        if raw.lstrip().startswith("{"):
            return ReportBundle.from_json(raw)
        raise FileNotFoundError(f"Report bundle file not found: {candidate}")
    raise SerializationError(
        "Report bundle source must be a path, JSON text, stream or mapping."
    )


def _normalize_report_formats(value: str | Sequence[str] | None) -> tuple[str, ...]:
    if value is None:
        raw_items: list[str] = ["html"]
    elif isinstance(value, str):
        raw_items = [value]
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        raw_items = [str(item) for item in value]
    else:
        raise InvalidParameterError(
            "Report formats must be a format name or a sequence of format names."
        )
    selected: list[str] = []
    for item in raw_items:
        for token in str(item).split(","):
            normalized = token.strip().lower().lstrip(".")
            if not normalized:
                continue
            if normalized == "all":
                candidates = list(SUPPORTED_REPORT_FORMATS)
            else:
                aliases = {"htm": "html", "word": "docx"}
                normalized = aliases.get(normalized, normalized)
                if normalized not in _SUPPORTED_FORMATS:
                    raise InvalidParameterError(
                        f"Unsupported report format {token.strip()!r}; "
                        "supported formats: html, pdf, docx (or all)."
                    )
                candidates = [normalized]
            for candidate in candidates:
                if candidate not in selected:
                    selected.append(candidate)
    if not selected:
        raise InvalidParameterError(
            "At least one report format is required (html, pdf or docx)."
        )
    return tuple(selected)


def _resolve_report_formats(
    format_value: str | Sequence[str] | None,
    formats_value: str | Sequence[str] | None,
) -> tuple[str, ...]:
    if format_value is not None and formats_value is not None:
        raise InvalidParameterError("Specify either format or formats, not both.")
    selected = formats_value if formats_value is not None else format_value
    return _normalize_report_formats(selected)


def _normalize_pdf_engine(pdf_engine: str | None) -> str:
    if pdf_engine is None:
        return "typst"
    if not isinstance(pdf_engine, str) or not pdf_engine.strip():
        raise InvalidParameterError(
            "pdf_engine must be a non-empty engine name or None."
        )
    normalized = pdf_engine.strip().lower()
    if normalized not in _PDF_ENGINE_ALIASES:
        raise InvalidParameterError(
            f"Unsupported PDF engine {pdf_engine!r}; choose from typst, latex, "
            "xelatex, lualatex, tectonic or pdflatex."
        )
    return _PDF_ENGINE_ALIASES[normalized]


def _quarto_render_spec(
    format_name: str,
    pdf_engine: str,
) -> tuple[str, str, tuple[str, ...]]:
    if format_name == "html":
        return "html", ".html", ()
    if format_name == "docx":
        return "docx", ".docx", ()
    if format_name == "pdf":
        if pdf_engine == "typst":
            return "typst", ".pdf", ()
        if pdf_engine == "latex":
            return "pdf", ".pdf", ()
        return "pdf", ".pdf", ("--metadata", f"pdf-engine:{pdf_engine}")
    raise InvalidParameterError(f"Unsupported report format {format_name!r}.")


def _preflight_report_render(
    output_dir: str | Path,
    *,
    format_value: str | Sequence[str] | None,
    formats_value: str | Sequence[str] | None,
    pdf_engine: str | None,
    template_dir: str | Path | None,
    brand_file: str | Path | Mapping[str, Any] | None,
    quarto: str | Path | None,
    overwrite: bool,
    run_executable: bool = False,
) -> tuple[
    Path,
    tuple[str, ...],
    str,
    str,
    str,
    Path | None,
    Path | Mapping[str, Any] | None,
]:
    output_path = _validate_output_directory(output_dir, overwrite=overwrite)
    format_names = _resolve_report_formats(format_value, formats_value)
    engine = _normalize_pdf_engine(pdf_engine)
    template_path = _validate_template_dir(template_dir)
    brand_source = _validate_brand_source(brand_file)
    if run_executable:
        _require_jupyter_kernel()
    executable = find_quarto(quarto)
    version = _validate_quarto_version(_version_for_executable(executable))
    if "pdf" in format_names and engine == "typst":
        _require_typst()
    return (
        output_path,
        format_names,
        engine,
        executable,
        version,
        template_path,
        brand_source,
    )


def _md_cell(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if not np.isfinite(value):
            return "—"
        return f"{value:.8g}"
    if isinstance(value, Mapping):
        return ", ".join(f"{key}={_md_cell(item)}" for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return "; ".join(_md_cell(item) for item in value)
    text = str(value).replace("\n", " ").replace("|", "\\|")
    return text


def _source_caption(caption: str | None, source: str | None) -> str | None:
    if not source:
        return caption
    source_text = str(source).strip().rstrip(".")
    if not source_text:
        return caption
    if not caption:
        return f"Source: {source_text}."
    caption_text = str(caption).strip().rstrip(".")
    if "source:" in caption_text.lower():
        return caption_text + "."
    return f"{caption_text}. Source: {source_text}."


def _markdown_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    *,
    caption: str | None = None,
    label: str | None = None,
    source: str | None = None,
) -> str:
    lines = [
        "| " + " | ".join(_md_cell(header) for header in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        cells = [_md_cell(value) for value in row]
        if len(cells) < len(headers):
            cells.extend([""] * (len(headers) - len(cells)))
        lines.append("| " + " | ".join(cells[: len(headers)]) + " |")
    resolved_caption = _source_caption(caption, source)
    if resolved_caption:
        suffix = f" {{#{label}}}" if label else ""
        lines.extend(["", f": {resolved_caption}{suffix}"])
    return "\n".join(lines) + "\n"


def _placeholder(text: str) -> str:
    return f"*{text}*\n"


def _contact_rows(contact: Mapping[str, Any]) -> list[list[Any]]:
    labels = {
        "organization": "Organization",
        "contact": "Contact",
        "email": "Email",
        "phone": "Phone",
        "website": "Website",
        "address": "Address",
    }
    ordered = [key for key in labels if key in contact]
    ordered.extend(sorted(key for key in contact if key not in labels))
    rows: list[list[Any]] = []
    for key in ordered:
        value = contact.get(key)
        if value is not None and str(value).strip():
            rows.append([labels.get(str(key), str(key)), value])
    return rows


def _confidence_suffix(level: Any) -> str:
    number = float(level)
    percent = number * 100.0 if number <= 1.0 else number
    if abs(percent - round(percent)) < 1e-9:
        return str(int(round(percent)))
    return f"{percent:g}".replace(".", "_")


def _primary_risk_keys(
    risk_records: Sequence[Mapping[str, Any]],
    analysis: Mapping[str, Any],
) -> tuple[str | None, str | None, str | None]:
    if not risk_records:
        return None, None, None
    var_keys = sorted(
        {
            str(key)
            for record in risk_records
            for key in record
            if str(key).startswith("var_")
        }
    )
    if not var_keys:
        return None, None, None
    risk_config = analysis.get("risk_metrics")
    levels = (
        risk_config.get("confidence_levels")
        if isinstance(risk_config, Mapping)
        else None
    )
    chosen_key: str | None = None
    chosen_label: str | None = None
    if isinstance(levels, Sequence) and not isinstance(levels, (str, bytes)):
        for level in reversed(list(levels)):
            suffix = _confidence_suffix(level)
            candidate = f"var_{suffix}"
            if candidate in var_keys:
                chosen_key = candidate
                chosen_label = f"{_confidence_suffix(level)}%"
                break
    if chosen_key is None:
        chosen_key = var_keys[-1]
        chosen_label = chosen_key.replace("var_", "").replace("_", ".") + "%"
    cvar_key = "cvar_" + chosen_key[len("var_") :]
    return chosen_key, cvar_key, chosen_label


def _figure_markdown(figure: Mapping[str, Any]) -> str:
    figure_id = re.sub(
        r"[^A-Za-z0-9_-]+", "-", str(figure.get("id") or "figure")
    ).strip("-")
    caption = str(figure.get("caption") or figure.get("title") or figure_id)
    caption = _source_caption(caption, figure.get("source")) or figure_id
    alt_text = str(figure.get("alt_text") or caption).replace('"', '\\"')
    path = str(figure.get("path") or "")
    return f'![{caption}]({path}){{#fig-{figure_id} fig-alt="{alt_text}" width=90%}}'


def _format_section_cover(data: Mapping[str, Any]) -> str:
    metadata = data.get("metadata") or {}
    branding = data.get("branding") or {}
    lines: list[str] = ["::: {.report-cover}", ""]
    logo = branding.get("logo")
    if logo:
        alt = str(branding.get("logo_alt") or "Organization logo")
        alt = alt.replace('"', "'").replace("\n", " ")
        width = branding.get("logo_width") or "18%"
        logo_url = str(logo)
        if any(char.isspace() for char in logo_url) or any(
            char in logo_url for char in "()"
        ):
            logo_url = f"<{logo_url}>"
        lines.extend([f'![]({logo_url}){{width={width} fig-alt="{alt}"}}', ""])
    name = branding.get("name") or metadata.get("organization")
    if name:
        lines.extend([f"**{name}**", ""])
    rows: list[list[Any]] = []
    prepared_for = metadata.get("prepared_for") or metadata.get("client")
    if prepared_for:
        rows.append(["Prepared for", prepared_for])
    prepared_by = metadata.get("authors") or []
    if prepared_by:
        rows.append(["Prepared by", ", ".join(str(item) for item in prepared_by)])
    if metadata.get("organization"):
        rows.append(["Organization", metadata["organization"]])
    if metadata.get("date"):
        rows.append(["Date", metadata["date"]])
    if metadata.get("version"):
        rows.append(["Version", metadata["version"]])
    if branding.get("classification"):
        rows.append(["Classification", branding["classification"]])
    contact = branding.get("contact")
    if isinstance(contact, Mapping):
        rows.extend(_contact_rows(contact))
    if rows:
        lines.append(
            _markdown_table(
                ["Field", "Value"],
                rows,
                caption="Report cover information",
                label="tbl-cover",
                source="Model metadata and report branding configuration",
            )
        )
    footer = branding.get("footer")
    if footer:
        lines.extend(["", f"::: {{.report-footer}}\n{footer}\n:::"])
    if len(lines) <= 2:
        lines.append(_placeholder("No cover metadata was provided."))
    lines.extend(["", ":::", ""])
    return "\n".join(lines).rstrip() + "\n"


def _format_section_executive_summary(data: Mapping[str, Any]) -> str:
    metadata = data.get("metadata") or {}
    tables = data.get("tables") or {}
    analysis = data.get("analysis") or {}
    summary_records = tables.get("summary") or []
    risk_records = tables.get("risk_metrics") or []
    sensitivity_records = tables.get("sensitivity") or []
    scenario_records = tables.get("scenarios") or []
    lines = ["# Executive summary", ""]
    intro = metadata.get("executive_summary") or metadata.get("description")
    if not intro:
        title = metadata.get("title") or "this model"
        target = metadata.get("prepared_for") or metadata.get("client")
        intro = f"This report presents simulated results, risk metrics and sensitivity analysis for {title}."
        if target:
            intro += f" It was prepared for {target}."
    lines.extend([str(intro), ""])
    if not summary_records:
        lines.append(
            _placeholder(
                "No output summary statistics were available for the executive summary."
            )
        )
        return "\n".join(lines).rstrip() + "\n"
    risk_by_node = {
        str(record.get("node")): record
        for record in risk_records
        if isinstance(record, Mapping)
    }
    var_key, cvar_key, risk_label = _primary_risk_keys(risk_records, analysis)
    rows: list[list[Any]] = []
    for record in summary_records:
        if not isinstance(record, Mapping):
            continue
        node = str(record.get("node"))
        risk = risk_by_node.get(node, {})
        label = risk.get("label") or node
        rows.append(
            [
                label,
                record.get("mean"),
                record.get("mean_ci_lower"),
                record.get("mean_ci_upper"),
                record.get("median"),
                _summary_percentile(record, "p05"),
                _summary_percentile(record, "p95"),
                risk.get(var_key) if var_key else None,
                risk.get(cvar_key) if cvar_key else None,
                record.get("converged"),
            ]
        )
    headers = [
        "Output",
        "Mean",
        "Mean CI lower",
        "Mean CI upper",
        "Median",
        "P05",
        "P95",
    ]
    if var_key and cvar_key:
        headers.extend([f"VaR ({risk_label})", f"CVaR ({risk_label})"])
    else:
        headers.extend(["VaR", "CVaR"])
    headers.append("Converged")
    lines.append(
        _markdown_table(
            headers,
            rows,
            caption="Executive summary of output results",
            label="tbl-executive-summary",
            source="SimulationResult summary, risk metrics and run manifest",
        )
    )
    findings: list[str] = []
    for record in summary_records:
        if not isinstance(record, Mapping):
            continue
        node = str(record.get("node"))
        risk = risk_by_node.get(node, {})
        label = risk.get("label") or node
        findings.append(
            f"**{label}**: mean {_md_cell(record.get('mean'))} "
            f"(CI {_md_cell(record.get('mean_ci_lower'))} to "
            f"{_md_cell(record.get('mean_ci_upper'))}), median "
            f"{_md_cell(record.get('median'))}, P05–P95 range "
            f"{_md_cell(_summary_percentile(record, 'p05'))} to "
            f"{_md_cell(_summary_percentile(record, 'p95'))}."
        )
        if var_key and cvar_key and risk:
            findings.append(
                f"**{label} tail risk**: VaR at {risk_label} is "
                f"{_md_cell(risk.get(var_key))} and CVaR is "
                f"{_md_cell(risk.get(cvar_key))}."
            )
    converged_flags = [
        bool(record.get("converged"))
        for record in summary_records
        if isinstance(record, Mapping) and record.get("converged") is not None
    ]
    if converged_flags:
        findings.append(
            f"**Convergence**: {sum(converged_flags)} of "
            f"{len(converged_flags)} output(s) satisfied the configured "
            "convergence tolerance."
        )
    if sensitivity_records:
        ranked = sorted(
            (
                record
                for record in sensitivity_records
                if isinstance(record, Mapping) and record.get("spearman") is not None
            ),
            key=lambda record: (
                -abs(float(record.get("spearman") or 0.0)),
                str(record.get("factor")),
            ),
        )
        if ranked:
            top = ranked[0]
            findings.append(
                f"**Leading sensitivity driver**: {top.get('factor')} has "
                f"Spearman correlation {_md_cell(top.get('spearman'))} with "
                f"{top.get('output')}."
            )
    if scenario_records:
        scenario_names = sorted(
            {
                str(record.get("scenario"))
                for record in scenario_records
                if isinstance(record, Mapping) and record.get("scenario") is not None
            }
        )
        findings.append(
            f"**Scenario comparison**: {len(scenario_names)} precomputed "
            f"scenario(s) included ({', '.join(scenario_names)})."
        )
    lines.extend(["## Key findings", ""])
    lines.extend(f"- {finding}" for finding in findings)
    lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _format_section_scope_methodology(data: Mapping[str, Any]) -> str:
    metadata = data.get("metadata") or {}
    run = data.get("run") or {}
    tables = data.get("tables") or {}
    analysis = data.get("analysis") or {}
    lines = ["# Scope and methodology", ""]
    objective = metadata.get("objective")
    scope = metadata.get("scope")
    if scope or objective:
        for item in (objective, scope):
            if item:
                lines.extend([str(item), ""])
    else:
        title = metadata.get("title") or "the model"
        metadata_raw = (
            metadata.get("raw") if isinstance(metadata.get("raw"), Mapping) else {}
        )
        outputs = run.get("outputs") or []
        output_text = (
            ", ".join(str(item) for item in outputs) or "the reported simulation nodes"
        )
        scope_text = (
            f"This report covers the scope and simulated results of {title}, "
            f"focusing on {output_text}."
        )
        if metadata_raw.get("description"):
            scope_text += f" {metadata_raw['description']}"
        lines.extend([scope_text, ""])
    lines.extend(["## Methodology", ""])
    methodology = metadata.get("methodology")
    if methodology:
        lines.extend([str(methodology), ""])
    nsim = run.get("nsim")
    seed = run.get("seed")
    sampling = run.get("sampling_method") or "Monte Carlo"
    rng = run.get("rng_scheme_version") or "unknown"
    risk_config = analysis.get("risk_metrics") if isinstance(analysis, Mapping) else {}
    confidence_levels = (
        risk_config.get("confidence_levels")
        if isinstance(risk_config, Mapping)
        else None
    )
    levels_text = (
        ", ".join(f"{_confidence_suffix(level)}%" for level in confidence_levels)
        if isinstance(confidence_levels, Sequence)
        and not isinstance(confidence_levels, (str, bytes))
        and confidence_levels
        else "configured"
    )
    tail = (
        str(risk_config.get("tail"))
        if isinstance(risk_config, Mapping) and risk_config.get("tail")
        else "upper"
    )
    correlations = tables.get("correlations") or {}
    groups = correlations.get("groups") if isinstance(correlations, Mapping) else []
    correlation_text = (
        f" {len(groups)} configured correlation group(s) are included in the simulation."
        if groups
        else ""
    )
    generated = (
        f"The analysis uses {nsim if nsim is not None else 'a configured number of'} "
        f"simulated observations generated with {sampling} sampling (seed {seed}, "
        f"RNG scheme version {rng}).{correlation_text} Risk metrics are evaluated on "
        f"the {tail} tail at {levels_text} confidence."
    )
    lines.extend([generated, ""])
    config_rows = [
        ["Model hash", (data.get("provenance") or {}).get("model_hash")],
        ["Simulations (nsim)", nsim],
        ["Seed", seed],
        ["Sampling method", sampling],
        ["RNG scheme version", rng],
        ["Correlation groups", len(groups) if groups else 0],
        ["Risk tail", tail],
        ["Risk confidence levels", levels_text],
    ]
    lines.append(
        _markdown_table(
            ["Setting", "Value"],
            [row for row in config_rows if row[1] is not None],
            caption="Simulation and analysis configuration",
            label="tbl-methodology",
            source="Run manifest, report configuration and model definition",
        )
    )
    return "\n".join(lines).rstrip() + "\n"


def _format_section_assumptions(data: Mapping[str, Any]) -> str:
    metadata = data.get("metadata") or {}
    lines = ["# Assumptions and limitations", "", "## Assumptions", ""]
    assumptions = metadata.get("assumptions") or []
    if assumptions:
        lines.extend(f"- {item}" for item in assumptions)
    else:
        lines.append(
            _placeholder("No assumptions were provided in the model/report metadata.")
        )
    lines.extend(["", "## Limitations", ""])
    limitations = metadata.get("limitations") or []
    if limitations:
        lines.extend(f"- {item}" for item in limitations)
    else:
        lines.append(
            _placeholder("No limitations were specified in the model/report metadata.")
        )
    lines.extend(["", "*Source: Model and report metadata.*", ""])
    return "\n".join(lines).rstrip() + "\n"


def _format_section_data_provenance(data: Mapping[str, Any]) -> str:
    provenance = data.get("provenance") or {}
    input_data = provenance.get("input_data")
    input_data = input_data if isinstance(input_data, Mapping) else {}
    lines = ["# Data provenance", "", "## Model input hashes", ""]
    hashes = input_data.get("hashes")
    if isinstance(hashes, Mapping) and hashes:
        rows = [[name, hashes.get(name)] for name in sorted(hashes, key=str)]
        lines.append(
            _markdown_table(
                ["Input / distribution", "SHA-256 hash"],
                rows,
                caption="Deterministic input and distribution hashes",
                label="tbl-input-hashes",
                source="Run manifest input_data.hashes",
            )
        )
    else:
        lines.append(
            _placeholder("No model input or distribution hashes were recorded.")
        )
    lines.extend(["", "## External input files", ""])
    files = input_data.get("files")
    if isinstance(files, Mapping) and files:
        file_rows = []
        for path, entry in sorted(files.items(), key=lambda item: str(item[0])):
            if not isinstance(entry, Mapping):
                continue
            file_rows.append(
                [
                    path,
                    entry.get("format"),
                    entry.get("data_hash") or entry.get("hash"),
                    entry.get("rows"),
                ]
            )
        if file_rows:
            lines.append(
                _markdown_table(
                    ["File", "Format", "Data hash", "Rows"],
                    file_rows,
                    caption="External input files recorded in the run manifest",
                    label="tbl-input-files",
                    source="Run manifest input_data.files",
                )
            )
        else:
            lines.append(
                _placeholder(
                    "No external input-data files were recorded in the manifest."
                )
            )
    else:
        lines.append(
            _placeholder("No external input-data files were recorded in the manifest.")
        )
    lines.extend(["", "*Source: RunManifest input_data provenance.*", ""])
    return "\n".join(lines).rstrip() + "\n"


def _format_section_model_dag(data: Mapping[str, Any]) -> str:
    descriptor = data.get("model_dag")
    if not isinstance(descriptor, Mapping):
        return _placeholder(
            "No model DAG diagram descriptor was included in this report bundle."
        )
    if not bool(descriptor.get("enabled", True)):
        return ""
    svg_path = descriptor.get("svg_path") or descriptor.get("path")
    if not isinstance(svg_path, str) or not svg_path.strip():
        svg_path = descriptor.get("raster_fallback") or descriptor.get("png_path")
    figure_path = str(svg_path or "")
    title = str(descriptor.get("title") or "Model DAG")
    caption = str(descriptor.get("caption") or f"Model DAG for {title}.")
    alt_text = str(descriptor.get("alt_text") or f"Model DAG for {title}.")
    lines = ["# Model structure", ""]
    lines.extend(
        [
            f"The Model DAG below shows the structure and dependency flow of {title}.",
            "",
            _figure_markdown(
                {
                    "id": "model_dag",
                    "kind": "model_dag",
                    "title": title,
                    "caption": caption,
                    "alt_text": alt_text,
                    "path": figure_path,
                    "source": descriptor.get("source")
                    or "Model definition and shared skrisk.dag renderer",
                }
            ),
            "",
        ]
    )
    legend_entries = [
        item for item in descriptor.get("legend") or [] if isinstance(item, Mapping)
    ]
    lines.extend(["## DAG legend", ""])
    if legend_entries:
        legend_rows = [
            [
                item.get("label") or item.get("key"),
                item.get("encoding") or str(item.get("shape") or "").replace("_", " "),
            ]
            for item in legend_entries
        ]
        lines.append(
            _markdown_table(
                ["Element", "Visual encoding"],
                legend_rows,
                caption="Model DAG visual language legend",
                label="tbl-model-dag-legend",
                source="Shared skrisk.dag node, badge and edge vocabulary",
            )
        )
    else:
        lines.append(_placeholder("No model DAG legend entries were recorded."))

    node_count = int(descriptor.get("node_count") or 0)
    edge_count = int(descriptor.get("edge_count") or 0)
    outputs = [str(item) for item in descriptor.get("outputs") or []]
    validation = (
        descriptor.get("validation")
        if isinstance(descriptor.get("validation"), Mapping)
        else {}
    )
    error_count = int(
        validation.get("error_count", descriptor.get("error_count", 0)) or 0
    )
    warning_count = int(
        validation.get("warning_count", descriptor.get("warning_count", 0)) or 0
    )
    valid = bool(validation.get("valid", error_count == 0))
    has_cycle = bool(validation.get("has_cycle", descriptor.get("has_cycle", False)))
    status_text = (
        "valid"
        if valid and warning_count == 0
        else f"{error_count} error(s), {warning_count} warning(s)"
    )
    if has_cycle:
        status_text += " (cycle detected)"
    lines.extend(["", "## Model structure summary", ""])
    lines.append(
        f"The model contains **{node_count}** nodes and **{edge_count}** edges. "
        f"Outputs: {', '.join(f'`{name}`' for name in outputs) or 'none'}. "
        f"Validation state: {status_text}."
    )
    lines.append("")
    node_type_counts = (
        descriptor.get("node_type_counts")
        if isinstance(descriptor.get("node_type_counts"), Mapping)
        else {}
    )
    if not node_type_counts:
        counted: dict[str, int] = {}
        for record in (data.get("tables") or {}).get("nodes") or []:
            if isinstance(record, Mapping):
                kind = str(record.get("node_type") or "unknown")
                counted[kind] = counted.get(kind, 0) + 1
        node_type_counts = counted
    if node_type_counts:
        lines.append(
            _markdown_table(
                ["Node type", "Count"],
                [
                    [kind, count]
                    for kind, count in sorted(
                        node_type_counts.items(), key=lambda item: str(item[0])
                    )
                ],
                caption="Model node type counts",
                label="tbl-model-dag-summary",
                source="Model definition and shared skrisk.dag payload",
            )
        )
    tables = data.get("tables") or {}
    nodes = [
        record for record in tables.get("nodes") or [] if isinstance(record, Mapping)
    ]
    if nodes:
        inputs_by_name = {
            str(record.get("node")): record
            for record in tables.get("inputs") or []
            if isinstance(record, Mapping) and record.get("node") is not None
        }
        distributions_by_name = {
            str(record.get("node")): record
            for record in tables.get("distributions") or []
            if isinstance(record, Mapping) and record.get("node") is not None
        }
        inventory_rows: list[list[Any]] = []
        for record in nodes:
            name = str(record.get("node"))
            node_type = str(record.get("node_type") or "")
            logic: Any = (
                record.get("expression")
                or record.get("operation")
                or record.get("distribution")
            )
            if node_type == "input":
                input_row = inputs_by_name.get(name, {})
                if input_row.get("value") is not None:
                    logic = f"value={_md_cell(input_row.get('value'))}"
            elif node_type == "distribution":
                distribution_row = distributions_by_name.get(name, {})
                dist_name = distribution_row.get("distribution") or record.get(
                    "distribution"
                )
                if dist_name:
                    params = distribution_row.get("parameters") or {}
                    truncation = distribution_row.get("truncation") or {}
                    logic = f"{dist_name}({_md_cell(params)})"
                    trunc_values = (
                        {
                            key: value
                            for key, value in truncation.items()
                            if value is not None
                        }
                        if isinstance(truncation, Mapping)
                        else {}
                    )
                    if trunc_values:
                        logic += f" truncated {_md_cell(trunc_values)}"
            inputs = record.get("incoming_nodes")
            if inputs is None:
                inputs = record.get("dependencies")
            inventory_rows.append(
                [
                    name,
                    node_type,
                    logic,
                    inputs,
                    bool(record.get("rowwise", False)),
                    record.get("description"),
                ]
            )
        lines.extend(["", "## Model structure table", ""])
        lines.append(
            _markdown_table(
                [
                    "Node",
                    "Type",
                    "Parameters / expression / operation",
                    "Inputs",
                    "Row-wise",
                    "Description",
                ],
                inventory_rows,
                caption=f"Model structure and node inventory for {title}",
                label="tbl-model-structure",
                source="Model definition, SimulationResult node metadata and shared skrisk.dag payload",
            )
        )
    else:
        lines.extend(
            [
                "",
                _placeholder("No model node inventory records were included."),
            ]
        )
    issues = [
        item
        for item in list(validation.get("errors") or [])
        + list(validation.get("warnings") or [])
        if isinstance(item, Mapping)
    ]
    if issues:
        lines.extend(["", "## Validation issues", ""])
        for issue in issues:
            severity = str(issue.get("severity") or "error").upper()
            code = str(issue.get("code") or "issue")
            node_name = issue.get("node")
            location = f" node {node_name!r}" if node_name else ""
            lines.append(
                f"- **{severity}** [{code}]{location}: {issue.get('message') or ''}"
            )
    provenance_note = str(
        descriptor.get("provenance")
        or (
            "Generated deterministically from the model definition using the "
            "shared skrisk.dag layered layout and renderers."
        )
    )
    lines.extend(
        [
            "",
            "## Diagram provenance",
            "",
            provenance_note,
            "",
            f"*Source: {descriptor.get('source') or 'Model definition and shared skrisk.dag renderer'}.*",
            "",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def _format_section_distributions(data: Mapping[str, Any]) -> str:
    tables = data.get("tables") or {}
    inputs = tables.get("inputs") or []
    distributions = tables.get("distributions") or []
    lines = ["# Model specification", "", "## Inputs", ""]
    if inputs:
        rows = [
            [item.get("node"), item.get("value"), item.get("description")]
            for item in inputs
        ]
        lines.append(
            _markdown_table(
                ["Node", "Value", "Description"],
                rows,
                caption="Deterministic model inputs",
                label="tbl-inputs",
                source="Model metadata and SimulationResult node metadata",
            )
        )
    else:
        lines.append(_placeholder("No deterministic inputs were declared."))
    lines.extend(["", "## Distributions", ""])
    if distributions:
        rows = [
            [
                item.get("label") or item.get("node"),
                item.get("distribution"),
                item.get("parameters"),
                item.get("truncation"),
                item.get("description"),
            ]
            for item in distributions
        ]
        lines.append(
            _markdown_table(
                [
                    "Node",
                    "Distribution",
                    "Parameters",
                    "Truncation",
                    "Description",
                ],
                rows,
                caption="Stochastic model distributions",
                label="tbl-distributions",
                source="Model definition and SimulationResult node metadata",
            )
        )
    else:
        lines.append(_placeholder("No stochastic distributions were declared."))
    return "\n".join(lines).rstrip() + "\n"


def _format_section_correlations(data: Mapping[str, Any]) -> str:
    correlations = (data.get("tables") or {}).get("correlations") or {}
    groups = correlations.get("groups") or []
    diagnostics = correlations.get("diagnostics") or {}
    lines = ["# Correlations", ""]
    if not groups and not diagnostics:
        lines.append(
            _placeholder("No correlation groups were configured for this model.")
        )
        return "\n".join(lines).rstrip() + "\n"
    for index, group in enumerate(groups, start=1):
        nodes = [str(node) for node in group.get("nodes") or []]
        matrix = group.get("matrix") or []
        headers = ["Node", *nodes]
        rows = [[node, *row] for node, row in zip(nodes, matrix, strict=False)]
        lines.extend(
            [
                f"## Correlation group {index}",
                "",
                _markdown_table(
                    headers,
                    rows,
                    caption="Configured target Spearman correlation matrix",
                    label=f"tbl-correlations-{index}",
                    source="Model correlation configuration",
                ),
            ]
        )
    if isinstance(diagnostics, Mapping):
        diag_rows: list[list[Any]] = []
        for group in diagnostics.get("groups") or []:
            if not isinstance(group, Mapping):
                continue
            diag_rows.append(
                [
                    ", ".join(str(node) for node in group.get("nodes") or []),
                    group.get("sampler") or diagnostics.get("sampler"),
                    group.get("max_abs_error"),
                ]
            )
        if diag_rows:
            lines.extend(
                [
                    "",
                    "## Correlation diagnostics",
                    "",
                    _markdown_table(
                        ["Nodes", "Sampler", "Max absolute error"],
                        diag_rows,
                        caption="Achieved versus target correlation diagnostics",
                        label="tbl-correlation-diagnostics",
                        source="SimulationResult correlation diagnostics",
                    ),
                ]
            )
    return "\n".join(lines).rstrip() + "\n"


def _summary_percentile(record: Mapping[str, Any], key: str) -> Any:
    nested = record.get("percentiles")
    if isinstance(nested, Mapping):
        return nested.get(key, record.get(key))
    return record.get(key)


def _format_section_convergence(data: Mapping[str, Any]) -> str:
    tables = data.get("tables") or {}
    records = tables.get("convergence")
    if not isinstance(records, list) or not records:
        records = _convergence_records(tables.get("summary") or [])
    lines = ["# Convergence diagnostics", ""]
    if not records:
        lines.append(
            _placeholder(
                "No convergence diagnostics were included; summary statistics "
                "were not available for the selected outputs."
            )
        )
        return "\n".join(lines).rstrip() + "\n"
    rows = [
        [
            record.get("node"),
            record.get("method"),
            record.get("valid_count"),
            record.get("n_batches"),
            record.get("batch_size"),
            record.get("mean_std_error"),
            record.get("relative_ci_half_width"),
            record.get("effective_sample_size"),
            record.get("tolerance"),
            record.get("converged"),
        ]
        for record in records
    ]
    lines.append(
        _markdown_table(
            [
                "Node",
                "Method",
                "Valid N",
                "Batches",
                "Batch size",
                "Mean std. error",
                "Relative CI half-width",
                "ESS",
                "Tolerance",
                "Converged",
            ],
            rows,
            caption="Convergence diagnostics for reported outputs",
            label="tbl-convergence",
            source="SimulationResult summary convergence diagnostics",
        )
    )
    warnings: list[str] = []
    for record in records:
        for warning in record.get("warnings") or []:
            if str(warning) not in warnings:
                warnings.append(str(warning))
    if warnings:
        lines.extend(["## Convergence warnings", ""])
        lines.extend(f"- {warning}" for warning in warnings)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _format_section_summary(data: Mapping[str, Any]) -> str:
    records = (data.get("tables") or {}).get("summary") or []
    lines = ["# Results summary", "", "## Summary statistics", ""]
    if not records:
        lines.append(_placeholder("No summary statistics were included."))
        return "\n".join(lines).rstrip() + "\n"
    rows = []
    for record in records:
        rows.append(
            [
                record.get("node"),
                record.get("kind"),
                record.get("count"),
                record.get("mean"),
                record.get("std"),
                record.get("mean_ci_lower"),
                record.get("mean_ci_upper"),
                record.get("median"),
                _summary_percentile(record, "p05"),
                _summary_percentile(record, "p95"),
                record.get("converged"),
            ]
        )
    lines.append(
        _markdown_table(
            [
                "Node",
                "Kind",
                "N",
                "Mean",
                "Std. dev.",
                "Mean CI lower",
                "Mean CI upper",
                "Median",
                "P05",
                "P95",
                "Converged",
            ],
            rows,
            caption="Monte Carlo summary statistics and convergence status",
            label="tbl-summary",
            source="SimulationResult summary statistics",
        )
    )
    warnings: list[str] = []
    for record in records:
        for warning in record.get("warnings") or []:
            if warning not in warnings:
                warnings.append(str(warning))
    if warnings:
        lines.extend(["## Summary warnings", ""])
        lines.extend(f"- {warning}" for warning in warnings)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _format_section_risk(data: Mapping[str, Any]) -> str:
    tables = data.get("tables") or {}
    records = tables.get("risk_metrics") or []
    lines = ["# Risk metrics and stoplight", "", "## Risk metrics", ""]
    if not records:
        lines.append(_placeholder("No risk metrics were included."))
    else:
        var_keys: list[str] = []
        cvar_keys: list[str] = []
        for record in records:
            for key in record:
                if key.startswith("var_") and key not in var_keys:
                    var_keys.append(key)
                elif key.startswith("cvar_") and key not in cvar_keys:
                    cvar_keys.append(key)
        var_keys.sort()
        cvar_keys.sort()
        headers = [
            "Node",
            "Label",
            "Tail",
            "Mean",
            "Std. dev.",
            *var_keys,
            *cvar_keys,
        ]
        rows = [
            [
                record.get("node"),
                record.get("label"),
                record.get("tail"),
                record.get("mean"),
                record.get("std"),
                *[record.get(key) for key in var_keys],
                *[record.get(key) for key in cvar_keys],
            ]
            for record in records
        ]
        lines.append(
            _markdown_table(
                headers,
                rows,
                caption="Value at Risk (VaR) and Conditional Value at Risk (CVaR)",
                label="tbl-risk-metrics",
                source="SimulationResult risk metrics",
            )
        )
    lines.extend(["", "## Stoplight", ""])
    stoplight_records = tables.get("stoplight") or []
    if stoplight_records:
        stoplight_rows = [
            [
                item.get("node"),
                item.get("label"),
                item.get("tail"),
                item.get("band"),
                item.get("lower"),
                item.get("upper"),
                item.get("probability"),
                item.get("percentage"),
                item.get("count"),
            ]
            for item in stoplight_records
            if isinstance(item, Mapping)
        ]
        lines.append(
            _markdown_table(
                [
                    "Node",
                    "Label",
                    "Tail",
                    "Band",
                    "Lower",
                    "Upper",
                    "Probability",
                    "Percentage",
                    "Count",
                ],
                stoplight_rows,
                caption="Stoplight threshold probability bands",
                label="tbl-stoplight",
                source="SimulationResult stoplight threshold table",
            )
        )
    else:
        lines.append(
            _placeholder(
                "No stoplight thresholds were configured. Provide "
                "stoplight_thresholds to include Green/Yellow/Red probability bands."
            )
        )
    return "\n".join(lines).rstrip() + "\n"


def _format_section_sensitivity(data: Mapping[str, Any]) -> str:
    tables = data.get("tables") or {}
    records = tables.get("sensitivity") or []
    figures = data.get("figures") or []
    lines = ["# Sensitivity and tornado", "", "## Sensitivity measures", ""]
    if not records:
        lines.append(
            _placeholder(
                "No sensitivity table was included. Provide a precomputed "
                "SensitivityResult or enable include_sensitivity."
            )
        )
    else:
        rows = [
            [
                record.get("factor"),
                record.get("output"),
                record.get("role"),
                record.get("spearman"),
                record.get("pearson"),
                record.get("src"),
                record.get("contribution_to_variance"),
                record.get("conditional_expectation_swing"),
                record.get("r_squared"),
            ]
            for record in records
        ]
        lines.append(
            _markdown_table(
                [
                    "Factor",
                    "Output",
                    "Role",
                    "Spearman",
                    "Pearson",
                    "SRC",
                    "Variance contribution",
                    "Conditional swing",
                    "R²",
                ],
                rows,
                caption="Local sensitivity measures for model factors",
                label="tbl-sensitivity",
                source="SensitivityResult derived from SimulationResult samples",
            )
        )
    tornado_figures = [
        figure
        for figure in figures
        if isinstance(figure, Mapping) and figure.get("kind") == "tornado"
    ]
    lines.extend(["", "## Tornado charts", ""])
    if tornado_figures:
        for figure in tornado_figures:
            lines.extend([_figure_markdown(figure), ""])
    else:
        lines.append(
            _placeholder(
                "No sensitivity tornado chart was generated for the selected outputs."
            )
        )
    return "\n".join(lines).rstrip() + "\n"


def _format_section_scenarios(data: Mapping[str, Any]) -> str:
    records = (data.get("tables") or {}).get("scenarios") or []
    lines = ["# Scenario comparison", ""]
    if not records:
        lines.append(
            _placeholder(
                "No scenario comparison table was included. Pass a precomputed "
                "ScenarioComparison from run_scenarios() to populate this section."
            )
        )
        return "\n".join(lines).rstrip() + "\n"
    rows = [
        [
            record.get("scenario"),
            record.get("node"),
            record.get("weight"),
            record.get("normalized_weight"),
            record.get("mean"),
            record.get("std"),
            record.get("p05"),
            record.get("p95"),
            record.get("converged"),
        ]
        for record in records
        if isinstance(record, Mapping)
    ]
    lines.append(
        _markdown_table(
            [
                "Scenario",
                "Output",
                "Weight",
                "Normalized weight",
                "Mean",
                "Std. dev.",
                "P05",
                "P95",
                "Converged",
            ],
            rows,
            caption="Precomputed scenario comparison summary",
            label="tbl-scenarios",
            source="ScenarioComparison summary records",
        )
    )
    return "\n".join(lines).rstrip() + "\n"


def _format_section_figures(data: Mapping[str, Any]) -> str:
    figures = [
        figure
        for figure in data.get("figures") or []
        if isinstance(figure, Mapping) and figure.get("kind") != "tornado"
    ]
    lines = ["# Figures", ""]
    if not figures:
        lines.append(
            _placeholder(
                "No distribution figures were generated for the selected outputs."
            )
        )
        return "\n".join(lines).rstrip() + "\n"
    for figure in figures:
        lines.extend([_figure_markdown(figure), ""])
    return "\n".join(lines).rstrip() + "\n"


def _format_section_provenance(data: Mapping[str, Any]) -> str:
    provenance = data.get("provenance") or {}
    model = data.get("model") or {}
    run = data.get("run") or {}
    rows: list[list[Any]] = [
        ["Model hash", provenance.get("model_hash") or model.get("hash")],
        ["Hash kind", model.get("hash_kind")],
        ["Model format version", model.get("format_version")],
        ["Seed", run.get("seed")],
        ["Seed fingerprint", run.get("seed_fingerprint")],
        ["Simulations (nsim)", run.get("nsim")],
        ["Sampling method", run.get("sampling_method")],
        ["RNG scheme version", run.get("rng_scheme_version")],
        ["Result checksum", provenance.get("result_checksum")],
        ["Manifest version", provenance.get("manifest_version")],
        ["Manifest file", provenance.get("manifest_file")],
        ["Manifest SHA-256", provenance.get("manifest_sha256")],
    ]
    lines = [
        "# Provenance and reproducibility",
        "",
        _markdown_table(
            ["Field", "Value"],
            [[key, value] for key, value in rows if value is not None],
            caption="Run provenance and deterministic checksums",
            label="tbl-provenance",
            source="Model provenance, RunManifest and result checksums",
        ),
        "",
        "Detailed environment information, run configuration and the model "
        "node inventory are provided in the appendices. The full run manifest "
        "is available as "
        f"[{provenance.get('manifest_file', _REPORT_MANIFEST_FILENAME)}]"
        f"({provenance.get('manifest_file', _REPORT_MANIFEST_FILENAME)}).",
        "",
    ]
    return "\n".join(lines).rstrip() + "\n"


def _format_section_appendices(data: Mapping[str, Any]) -> str:
    provenance = data.get("provenance") or {}
    run = data.get("run") or {}
    tables = data.get("tables") or {}
    branding = data.get("branding") or {}
    lines = ["# Appendices", "", "## Appendix A — Execution environment", ""]
    environment = provenance.get("environment")
    environment = environment if isinstance(environment, Mapping) else {}
    if environment:
        python_info = environment.get("python")
        platform_info = environment.get("platform")
        if isinstance(python_info, Mapping):
            lines.append(
                f"- Python: {python_info.get('implementation', '')} "
                f"{python_info.get('version', '')}".rstrip()
            )
        if isinstance(platform_info, Mapping):
            platform_text = (
                platform_info.get("platform") or platform_info.get("system") or ""
            )
            if platform_text:
                lines.append(f"- Platform: {platform_text}")
        packages = environment.get("packages")
        if isinstance(packages, Mapping) and packages:
            package_rows = [
                [name, version]
                for name, version in sorted(
                    packages.items(), key=lambda item: str(item[0])
                )
            ]
            lines.append("")
            lines.append(
                _markdown_table(
                    ["Package", "Version"],
                    package_rows,
                    caption="Recorded Python package versions",
                    label="tbl-environment-packages",
                    source="Run manifest environment snapshot",
                )
            )
    else:
        lines.append(
            _placeholder("No environment snapshot was recorded in the run manifest.")
        )
    lines.extend(["", "## Appendix B — Simulation configuration", ""])
    run_config = run.get("run_config")
    if isinstance(run_config, Mapping) and run_config:
        config_rows = [
            [str(key), run_config.get(key)] for key in sorted(run_config, key=str)
        ]
        lines.append(
            _markdown_table(
                ["Setting", "Value"],
                config_rows,
                caption="Recorded simulation run configuration",
                label="tbl-run-config",
                source="Run manifest run_config",
            )
        )
    else:
        lines.append(_placeholder("No simulation run configuration was recorded."))
    lines.extend(["", "## Appendix C — Model node inventory", ""])
    nodes = tables.get("nodes") or []
    if nodes:
        node_rows = []
        for node in nodes:
            if not isinstance(node, Mapping):
                continue
            logic = (
                node.get("expression")
                or node.get("operation")
                or node.get("distribution")
            )
            node_rows.append(
                [
                    node.get("node"),
                    node.get("node_type"),
                    logic,
                    node.get("incoming_nodes"),
                    node.get("description"),
                ]
            )
        lines.append(
            _markdown_table(
                [
                    "Node",
                    "Type",
                    "Distribution / expression / operation",
                    "Inputs",
                    "Description",
                ],
                node_rows,
                caption="Model node inventory",
                label="tbl-node-inventory",
                source="Model definition and SimulationResult node metadata",
            )
        )
    else:
        lines.append(_placeholder("No model nodes were recorded."))
    contact = branding.get("contact")
    footer = branding.get("footer")
    lines.extend(["", "## Appendix D — Contact and report information", ""])
    info_rows: list[list[Any]] = []
    if isinstance(contact, Mapping):
        info_rows.extend(_contact_rows(contact))
    if footer:
        info_rows.append(["Footer", footer])
    if branding.get("classification"):
        info_rows.append(["Classification", branding["classification"]])
    if info_rows:
        lines.append(
            _markdown_table(
                ["Field", "Value"],
                info_rows,
                caption="Branding contact and footer information",
                label="tbl-contact",
                source="Report branding configuration",
            )
        )
    else:
        lines.append(_placeholder("No contact or footer details were configured."))
    return "\n".join(lines).rstrip() + "\n"


def _format_section_bibliography(data: Mapping[str, Any]) -> str:
    bibliography = data.get("bibliography") or {}
    entries = bibliography.get("entries") or []
    lines = ["# References", ""]
    if not entries:
        lines.append(_placeholder("No bibliography entries were provided."))
        return "\n".join(lines).rstrip() + "\n"
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        authors = entry.get("authors") or []
        author_text = (
            "; ".join(str(item) for item in authors)
            if isinstance(authors, list)
            else str(authors)
        )
        year = entry.get("year")
        title = entry.get("title")
        parts: list[str] = []
        if author_text:
            parts.append(author_text.rstrip(".") + ".")
        if year:
            parts.append(f"({year}).")
        if title:
            parts.append(str(title).rstrip(".") + ".")
        if not parts:
            parts.append(str(entry.get("raw") or entry.get("id") or "Reference"))
        lines.append("- " + " ".join(parts))
    lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _academic_abstract_text(data: Mapping[str, Any]) -> str:
    metadata = data.get("metadata") or {}
    raw = metadata.get("raw") if isinstance(metadata.get("raw"), Mapping) else {}
    for candidate in (
        raw.get("abstract") if isinstance(raw, Mapping) else None,
        metadata.get("executive_summary"),
        metadata.get("description"),
    ):
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    title = metadata.get("title") or "this model"
    outputs = (data.get("run") or {}).get("outputs") or []
    output_text = ", ".join(str(item) for item in outputs) or "key outputs"
    return (
        f"This manuscript reports a reproducible Monte Carlo analysis of {title}, "
        f"summarizing {output_text}, risk measures and model provenance."
    )


def _academic_keywords(data: Mapping[str, Any]) -> list[str]:
    metadata = data.get("metadata") or {}
    return [str(item) for item in metadata.get("keywords") or [] if str(item).strip()]


def _academic_citation_marker(data: Mapping[str, Any]) -> str:
    bibliography = data.get("bibliography") or {}
    entries = bibliography.get("entries") or []
    keys: list[str] = []
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        key = str(entry.get("id") or "").strip()
        if not key or key in keys:
            continue
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]*", key):
            keys.append(key)
        if len(keys) >= 3:
            break
    if not keys:
        return ""
    return "[" + "; ".join(f"@{key}" for key in keys) + "]"


def _academic_figure_id(figure: Mapping[str, Any]) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "-", str(figure.get("id") or "figure")).strip("-")


def _format_section_academic_introduction(data: Mapping[str, Any]) -> str:
    metadata = data.get("metadata") or {}
    lines = ["# Introduction", ""]
    paragraphs: list[str] = []
    objective = metadata.get("objective")
    scope = metadata.get("scope")
    description = metadata.get("description")
    if objective:
        paragraphs.append(str(objective))
    if scope:
        paragraphs.append(str(scope))
    if not paragraphs and description:
        paragraphs.append(str(description))
    if not paragraphs:
        title = metadata.get("title") or "this model"
        paragraphs.append(
            f"This manuscript evaluates {title} with a transparent Monte Carlo "
            "simulation and reproducible reporting workflow."
        )
    lines.extend(paragraphs)
    lines.append("")
    citation_marker = _academic_citation_marker(data)
    if citation_marker:
        lines.extend(
            [
                "Prior methodological literature and model sources are cited in "
                f"the bibliography {citation_marker}.",
                "",
            ]
        )
    lines.extend(
        [
            "The Methods section documents the model specification, simulation "
            "design and provenance. The Results section reports summary statistics, "
            "tail risk, sensitivity and scenario evidence with cross-referenced "
            "tables and figures. Discussion and Conclusions interpret the findings; "
            "reproducible appendices record provenance, environment and model details.",
            "",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def _format_section_academic_methods(data: Mapping[str, Any]) -> str:
    metadata = data.get("metadata") or {}
    run = data.get("run") or {}
    tables = data.get("tables") or {}
    analysis = data.get("analysis") or {}
    provenance = data.get("provenance") or {}
    lines = ["# Methods", ""]
    methodology = metadata.get("methodology")
    title = metadata.get("title") or "the model"
    if methodology:
        lines.extend([str(methodology), ""])
    else:
        sampling = run.get("sampling_method") or "Monte Carlo"
        lines.extend(
            [
                f"We analyse {title} using {sampling} sampling of "
                f"{run.get('nsim', 'a configured number of')} observations "
                f"(seed {run.get('seed')}). The simulation design and reproducible "
                "software environment are recorded below.",
                "",
            ]
        )
    lines.extend(["## Model specification", ""])
    inputs = tables.get("inputs") or []
    if inputs:
        rows = [
            [item.get("node"), item.get("value"), item.get("description")]
            for item in inputs
            if isinstance(item, Mapping)
        ]
        lines.append(
            _markdown_table(
                ["Input", "Value", "Description"],
                rows,
                caption="Deterministic model inputs",
                label="tbl-academic-inputs",
                source="Model metadata and SimulationResult node metadata",
            )
        )
    else:
        lines.append(_placeholder("No deterministic inputs were declared."))
    lines.append("")
    distributions = tables.get("distributions") or []
    if distributions:
        rows = [
            [
                item.get("label") or item.get("node"),
                item.get("distribution"),
                item.get("parameters"),
                item.get("truncation"),
                item.get("description"),
            ]
            for item in distributions
            if isinstance(item, Mapping)
        ]
        lines.append(
            _markdown_table(
                ["Node", "Distribution", "Parameters", "Truncation", "Description"],
                rows,
                caption="Stochastic model distributions",
                label="tbl-academic-distributions",
                source="Model definition and SimulationResult node metadata",
            )
        )
    else:
        lines.append(_placeholder("No stochastic distributions were declared."))
    lines.extend(["", "## Assumptions and limitations", ""])
    assumptions = metadata.get("assumptions") or []
    if assumptions:
        lines.extend(f"- {item}" for item in assumptions)
    else:
        lines.append(_placeholder("No model assumptions were provided."))
    limitations = metadata.get("limitations") or []
    if limitations:
        lines.extend(["", "Limitations:", ""])
        lines.extend(f"- {item}" for item in limitations)
    lines.extend(["", "## Simulation design and provenance", ""])
    risk_config = analysis.get("risk_metrics") if isinstance(analysis, Mapping) else {}
    levels = (
        risk_config.get("confidence_levels")
        if isinstance(risk_config, Mapping)
        else None
    )
    levels_text = (
        ", ".join(f"{_confidence_suffix(level)}%" for level in levels)
        if isinstance(levels, Sequence)
        and not isinstance(levels, (str, bytes))
        and levels
        else "configured"
    )
    tail = (
        str(risk_config.get("tail"))
        if isinstance(risk_config, Mapping) and risk_config.get("tail")
        else "upper"
    )
    generated = (
        f"The analysis draws {run.get('nsim', 'a configured number of')} "
        f"simulated observations with {run.get('sampling_method') or 'Monte Carlo'} "
        f"sampling (seed {run.get('seed')}, RNG scheme version "
        f"{run.get('rng_scheme_version') or 'unknown'}). Risk metrics use the "
        f"{tail} tail at {levels_text} confidence."
    )
    lines.extend([generated, ""])
    rows = [
        ["Model hash", provenance.get("model_hash")],
        ["Hash kind", (data.get("model") or {}).get("hash_kind")],
        ["Model format version", (data.get("model") or {}).get("format_version")],
        ["Seed", run.get("seed")],
        ["Seed fingerprint", run.get("seed_fingerprint")],
        ["Simulations (nsim)", run.get("nsim")],
        ["Sampling method", run.get("sampling_method")],
        ["RNG scheme version", run.get("rng_scheme_version")],
        ["Result checksum", provenance.get("result_checksum")],
        ["Manifest version", provenance.get("manifest_version")],
        ["Manifest SHA-256", provenance.get("manifest_sha256")],
    ]
    lines.append(
        _markdown_table(
            ["Field", "Value"],
            [[key, value] for key, value in rows if value is not None],
            caption="Model provenance and run identity for this manuscript",
            label="tbl-academic-methods-provenance",
            source="Model provenance, RunManifest and result checksums",
        )
    )
    lines.extend(["", "## Convergence diagnostics", ""])
    convergence = tables.get("convergence") or []
    if convergence:
        rows = [
            [
                record.get("node"),
                record.get("method"),
                record.get("valid_count"),
                record.get("n_batches"),
                record.get("effective_sample_size"),
                record.get("relative_ci_half_width"),
                record.get("tolerance"),
                record.get("converged"),
            ]
            for record in convergence
            if isinstance(record, Mapping)
        ]
        lines.append(
            _markdown_table(
                [
                    "Output",
                    "Method",
                    "Valid N",
                    "Batches",
                    "ESS",
                    "Relative CI half-width",
                    "Tolerance",
                    "Converged",
                ],
                rows,
                caption="Convergence diagnostics for reported outputs",
                label="tbl-academic-convergence",
                source="SimulationResult summary convergence diagnostics",
            )
        )
    else:
        lines.append(_placeholder("No convergence diagnostics were available."))
    input_data = provenance.get("input_data")
    input_data = input_data if isinstance(input_data, Mapping) else {}
    hashes = input_data.get("hashes")
    if isinstance(hashes, Mapping) and hashes:
        lines.extend(["", "## Data provenance", ""])
        lines.append(
            _markdown_table(
                ["Input / distribution", "SHA-256 hash"],
                [[name, hashes.get(name)] for name in sorted(hashes, key=str)],
                caption="Deterministic input and distribution hashes",
                label="tbl-academic-input-hashes",
                source="Run manifest input_data.hashes",
            )
        )
    return "\n".join(lines).rstrip() + "\n"


def _format_section_academic_results(data: Mapping[str, Any]) -> str:
    tables = data.get("tables") or {}
    summary_records = tables.get("summary") or []
    risk_records = tables.get("risk_metrics") or []
    sensitivity_records = tables.get("sensitivity") or []
    scenario_records = tables.get("scenarios") or []
    figures = [item for item in data.get("figures") or [] if isinstance(item, Mapping)]
    lines = ["# Results", ""]
    if not summary_records:
        lines.append(_placeholder("No summary statistics were included."))
    else:
        lines.extend(
            [
                "@tbl-academic-summary summarizes the simulated output "
                "distributions and uncertainty intervals.",
                "",
            ]
        )
        rows = [
            [
                record.get("node"),
                record.get("count"),
                record.get("mean"),
                record.get("std"),
                record.get("mean_ci_lower"),
                record.get("mean_ci_upper"),
                record.get("median"),
                _summary_percentile(record, "p05"),
                _summary_percentile(record, "p95"),
                record.get("converged"),
            ]
            for record in summary_records
            if isinstance(record, Mapping)
        ]
        lines.append(
            _markdown_table(
                [
                    "Output",
                    "N",
                    "Mean",
                    "Std. dev.",
                    "Mean CI lower",
                    "Mean CI upper",
                    "Median",
                    "P05",
                    "P95",
                    "Converged",
                ],
                rows,
                caption="Summary statistics for simulated outputs",
                label="tbl-academic-summary",
                source="SimulationResult summary statistics",
            )
        )
    lines.extend(["", "## Tail risk", ""])
    if risk_records:
        var_keys = sorted(
            {
                str(key)
                for record in risk_records
                if isinstance(record, Mapping)
                for key in record
                if str(key).startswith("var_")
            }
        )
        cvar_keys = sorted(
            {
                str(key)
                for record in risk_records
                if isinstance(record, Mapping)
                for key in record
                if str(key).startswith("cvar_")
            }
        )
        headers = [
            "Output",
            "Label",
            "Tail",
            "Mean",
            "Std. dev.",
            *var_keys,
            *cvar_keys,
        ]
        rows = [
            [
                record.get("node"),
                record.get("label"),
                record.get("tail"),
                record.get("mean"),
                record.get("std"),
                *[record.get(key) for key in var_keys],
                *[record.get(key) for key in cvar_keys],
            ]
            for record in risk_records
            if isinstance(record, Mapping)
        ]
        lines.extend(
            [
                "@tbl-academic-risk reports Value at Risk (VaR) and "
                "Conditional Value at Risk (CVaR).",
                "",
            ]
        )
        lines.append(
            _markdown_table(
                headers,
                rows,
                caption="Tail risk metrics for simulated outputs",
                label="tbl-academic-risk",
                source="SimulationResult risk metrics",
            )
        )
    else:
        lines.append(_placeholder("No risk metrics were included."))
    lines.extend(["", "## Sensitivity analysis", ""])
    if sensitivity_records:
        rows = [
            [
                record.get("factor"),
                record.get("output"),
                record.get("role"),
                record.get("spearman"),
                record.get("pearson"),
                record.get("contribution_to_variance"),
                record.get("conditional_expectation_swing"),
            ]
            for record in sensitivity_records
            if isinstance(record, Mapping)
        ]
        lines.extend(
            [
                "@tbl-academic-sensitivity reports local sensitivity "
                "measures for model factors.",
                "",
            ]
        )
        lines.append(
            _markdown_table(
                [
                    "Factor",
                    "Output",
                    "Role",
                    "Spearman",
                    "Pearson",
                    "Variance contribution",
                    "Conditional swing",
                ],
                rows,
                caption="Local sensitivity measures",
                label="tbl-academic-sensitivity",
                source="SensitivityResult derived from SimulationResult samples",
            )
        )
    else:
        lines.append(_placeholder("No sensitivity results were included."))
    lines.extend(["", "## Scenario analysis", ""])
    if scenario_records:
        rows = [
            [
                record.get("scenario"),
                record.get("node"),
                record.get("mean"),
                record.get("std"),
                record.get("p05"),
                record.get("p95"),
                record.get("converged"),
            ]
            for record in scenario_records
            if isinstance(record, Mapping)
        ]
        lines.extend(
            [
                "@tbl-academic-scenarios compares precomputed scenarios.",
                "",
            ]
        )
        lines.append(
            _markdown_table(
                [
                    "Scenario",
                    "Output",
                    "Mean",
                    "Std. dev.",
                    "P05",
                    "P95",
                    "Converged",
                ],
                rows,
                caption="Precomputed scenario comparison",
                label="tbl-academic-scenarios",
                source="ScenarioComparison summary records",
            )
        )
    else:
        lines.append(_placeholder("No scenario comparison was included."))
    lines.extend(["", "## Figures", ""])
    if figures:
        for figure in figures:
            figure_id = _academic_figure_id(figure)
            caption = str(figure.get("title") or figure.get("caption") or figure_id)
            lines.extend(
                [
                    f"@fig-{figure_id} shows {caption}.",
                    "",
                    _figure_markdown(figure),
                    "",
                ]
            )
    else:
        lines.append(
            _placeholder("No distributional figures were generated for these outputs.")
        )
    return "\n".join(lines).rstrip() + "\n"


def _format_section_academic_discussion(data: Mapping[str, Any]) -> str:
    metadata = data.get("metadata") or {}
    tables = data.get("tables") or {}
    summary_records = [
        item for item in tables.get("summary") or [] if isinstance(item, Mapping)
    ]
    risk_records = [
        item for item in tables.get("risk_metrics") or [] if isinstance(item, Mapping)
    ]
    sensitivity_records = [
        item for item in tables.get("sensitivity") or [] if isinstance(item, Mapping)
    ]
    scenario_records = [
        item for item in tables.get("scenarios") or [] if isinstance(item, Mapping)
    ]
    lines = ["# Discussion", ""]
    if summary_records:
        for record in summary_records:
            node = record.get("node")
            lines.append(
                f"For {node}, the simulated mean is {_md_cell(record.get('mean'))} "
                f"(mean interval {_md_cell(record.get('mean_ci_lower'))} to "
                f"{_md_cell(record.get('mean_ci_upper'))}) and the median is "
                f"{_md_cell(record.get('median'))}. The 5th-to-95th percentile range "
                f"spans {_md_cell(_summary_percentile(record, 'p05'))} to "
                f"{_md_cell(_summary_percentile(record, 'p95'))}."
            )
            lines.append("")
    risk_by_node = {
        str(item.get("node")): item for item in risk_records if item.get("node")
    }
    for node, record in risk_by_node.items():
        tail = record.get("tail") or "upper"
        lines.append(
            f"The {tail}-tail risk view for {node} highlights the asymmetry between "
            "central outcomes and adverse extremes reported in @tbl-academic-risk."
        )
        break
    if risk_by_node:
        lines.append("")
    ranked = sorted(
        (item for item in sensitivity_records if item.get("spearman") is not None),
        key=lambda item: (
            -abs(float(item.get("spearman") or 0.0)),
            str(item.get("factor")),
        ),
    )
    if ranked:
        top = ranked[0]
        lines.extend(
            [
                f"Sensitivity analysis identifies {top.get('factor')} as the leading "
                f"driver of {top.get('output')} (Spearman correlation "
                f"{_md_cell(top.get('spearman'))}; @tbl-academic-sensitivity).",
                "",
            ]
        )
    if scenario_records:
        scenario_names = sorted(
            {
                str(item.get("scenario"))
                for item in scenario_records
                if item.get("scenario")
            }
        )
        lines.extend(
            [
                "Scenario comparisons illustrate how alternative assumptions shift "
                f"the output distribution ({', '.join(scenario_names)}; "
                "@tbl-academic-scenarios).",
                "",
            ]
        )
    limitations = metadata.get("limitations") or []
    if limitations:
        lines.extend(["## Limitations", ""])
        lines.extend(f"- {item}" for item in limitations)
        lines.append("")
    else:
        lines.extend(
            [
                "Interpretation is conditional on the model assumptions and simulated "
                "input distributions documented in Methods.",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def _format_section_academic_conclusions(data: Mapping[str, Any]) -> str:
    provenance = data.get("provenance") or {}
    lines = ["# Conclusions", ""]
    citation_marker = _academic_citation_marker(data)
    lines.append(
        "This manuscript presents a reproducible simulation workflow linking model "
        "specification, numerical results, sensitivity and provenance. "
        "The reported distributions and tail-risk measures should be interpreted "
        "together with the assumptions and limitations in the Methods section."
    )
    lines.append("")
    lines.append(
        "Model provenance is summarized in @tbl-academic-methods-provenance and "
        "Appendix A (@tbl-academic-appendix-provenance). "
        f"The recorded model hash is `{provenance.get('model_hash')}` and the result "
        f"checksum is `{provenance.get('result_checksum')}`."
    )
    if citation_marker:
        lines.extend(
            ["", f"Relevant sources and software citations are {citation_marker}."]
        )
    lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _format_academic_execution_block(*, executable: bool) -> str:
    if executable:
        return (
            "The following executable code ran in the project Python environment "
            "through a Jupyter kernel during rendering. It replays the recorded "
            "manifest and verifies the model hash and result checksum:\n\n"
            "```{python}\n"
            "#| label: skrisk-reproducible-replay\n"
            "#| echo: true\n"
            "#| warning: false\n"
            "#| error: false\n"
            "import sys\n"
            "from pathlib import Path\n"
            "\n"
            "import skrisk\n"
            "\n"
            "result = skrisk.replay_manifest(\n"
            '    Path("manifest.json"),\n'
            '    model_path=Path("model.yaml"),\n'
            "    strict_environment=False,\n"
            ")\n"
            "verification = result.replay_verification\n"
            'print(f"Python executable: {sys.executable}")\n'
            'print(f"Verified: {verification.verified}")\n'
            'print(f"Model hash: {verification.model_hash_actual}")\n'
            'print(f"Result checksum: {verification.result_checksum_actual}")\n'
            "```\n"
        )
    return (
        "This manuscript was rendered from precomputed result artifacts; no model "
        "code was executed during rendering. Executable mode is opt-in: render with "
        "`executable=True` (CLI `skrisk report --execute` with an academic "
        "manuscript) after installing the optional execute dependencies with "
        "`uv sync --extra execute` to replay and verify the model through a Jupyter "
        "kernel in the project uv environment.\n"
    )


def _format_section_academic_appendices(
    data: Mapping[str, Any],
    *,
    executable: bool = False,
) -> str:
    provenance = data.get("provenance") or {}
    run = data.get("run") or {}
    tables = data.get("tables") or {}
    lines = ["# Appendices", "", "## Appendix A — Provenance and reproducibility", ""]
    rows = [
        ["Model hash", provenance.get("model_hash")],
        ["Hash kind", (data.get("model") or {}).get("hash_kind")],
        ["Model format version", (data.get("model") or {}).get("format_version")],
        ["Seed", run.get("seed")],
        ["Seed fingerprint", run.get("seed_fingerprint")],
        ["Simulations (nsim)", run.get("nsim")],
        ["Sampling method", run.get("sampling_method")],
        ["RNG scheme version", run.get("rng_scheme_version")],
        ["Result checksum", provenance.get("result_checksum")],
        ["Manifest file", provenance.get("manifest_file")],
        ["Manifest SHA-256", provenance.get("manifest_sha256")],
    ]
    lines.append(
        _markdown_table(
            ["Field", "Value"],
            [[key, value] for key, value in rows if value is not None],
            caption="Complete provenance and deterministic checksums",
            label="tbl-academic-appendix-provenance",
            source="Model provenance, RunManifest and result checksums",
        )
    )
    lines.extend(["", "## Appendix B — Execution environment", ""])
    environment = provenance.get("environment")
    environment = environment if isinstance(environment, Mapping) else {}
    if environment:
        python_info = environment.get("python")
        platform_info = environment.get("platform")
        if isinstance(python_info, Mapping):
            lines.append(
                f"- Python: {python_info.get('implementation', '')} "
                f"{python_info.get('version', '')}".rstrip()
            )
        if isinstance(platform_info, Mapping):
            platform_text = (
                platform_info.get("platform") or platform_info.get("system") or ""
            )
            if platform_text:
                lines.append(f"- Platform: {platform_text}")
        packages = environment.get("packages")
        if isinstance(packages, Mapping) and packages:
            lines.append("")
            lines.append(
                _markdown_table(
                    ["Package", "Version"],
                    [
                        [name, version]
                        for name, version in sorted(
                            packages.items(), key=lambda item: str(item[0])
                        )
                    ],
                    caption="Recorded Python package versions",
                    label="tbl-academic-environment",
                    source="Run manifest environment snapshot",
                )
            )
    else:
        lines.append(
            _placeholder("No environment snapshot was recorded in the run manifest.")
        )
    lines.extend(["", "## Appendix C — Model node inventory", ""])
    nodes = tables.get("nodes") or []
    if nodes:
        node_rows = []
        for node in nodes:
            if not isinstance(node, Mapping):
                continue
            logic = (
                node.get("expression")
                or node.get("operation")
                or node.get("distribution")
            )
            node_rows.append(
                [
                    node.get("node"),
                    node.get("node_type"),
                    logic,
                    node.get("incoming_nodes"),
                    node.get("description"),
                ]
            )
        lines.append(
            _markdown_table(
                [
                    "Node",
                    "Type",
                    "Distribution / expression / operation",
                    "Inputs",
                    "Description",
                ],
                node_rows,
                caption="Model node inventory",
                label="tbl-academic-nodes",
                source="Model definition and SimulationResult node metadata",
            )
        )
    else:
        lines.append(_placeholder("No model nodes were recorded."))
    lines.extend(
        [
            "",
            "## Appendix D — Computational reproducibility",
            "",
            _format_academic_execution_block(executable=executable),
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def _format_section_academic_bibliography(data: Mapping[str, Any]) -> str:
    bibliography = data.get("bibliography") or {}
    entries = bibliography.get("entries") or []
    if entries:
        # Quarto/Pandoc citeproc renders the bibliography at the end of the
        # document from references.bib and the in-text citation keys.
        return ""
    return (
        "# References\n\n"
        "*No bibliography entries were provided. Pass bibliography=... or add "
        "citations to model metadata.*\n"
    )


_ACADEMIC_SECTION_FORMATTERS = {
    "introduction": _format_section_academic_introduction,
    "methods": _format_section_academic_methods,
    "results": _format_section_academic_results,
    "discussion": _format_section_academic_discussion,
    "conclusions": _format_section_academic_conclusions,
    "appendices": _format_section_academic_appendices,
    "bibliography": _format_section_academic_bibliography,
}


_SECTION_FORMATTERS = {
    "cover": _format_section_cover,
    "executive_summary": _format_section_executive_summary,
    "scope_methodology": _format_section_scope_methodology,
    "assumptions": _format_section_assumptions,
    "data_provenance": _format_section_data_provenance,
    "model_dag": _format_section_model_dag,
    "distributions": _format_section_distributions,
    "correlations": _format_section_correlations,
    "convergence": _format_section_convergence,
    "summary": _format_section_summary,
    "risk_metrics": _format_section_risk,
    "sensitivity": _format_section_sensitivity,
    "scenarios": _format_section_scenarios,
    "figures": _format_section_figures,
    "provenance": _format_section_provenance,
    "appendices": _format_section_appendices,
    "bibliography": _format_section_bibliography,
}


def _is_academic_layout(data: Mapping[str, Any]) -> bool:
    layout = data.get("layout")
    return isinstance(layout, Mapping) and str(layout.get("audience")) == "academic"


def _selected_sections(data: Mapping[str, Any]) -> tuple[str, ...]:
    layout = data.get("layout")
    if isinstance(layout, Mapping):
        sections = layout.get("sections")
        if isinstance(sections, Sequence) and not isinstance(
            sections, (str, bytes, bytearray)
        ):
            selected = tuple(
                str(section)
                for section in sections
                if str(section) in _SECTION_FORMATTERS
                or str(section) in _ACADEMIC_SECTION_FORMATTERS
            )
            if selected:
                return selected
    return (
        ACADEMIC_REPORT_SECTION_IDS if _is_academic_layout(data) else REPORT_SECTION_IDS
    )


def _generate_sections(
    data: Mapping[str, Any],
    *,
    executable: bool = False,
) -> dict[str, str]:
    selected = set(_selected_sections(data))
    academic = _is_academic_layout(data)
    generated: dict[str, str] = {"overview.qmd": ""}
    ordered_ids = list(ACADEMIC_REPORT_SECTION_IDS if academic else REPORT_SECTION_IDS)
    if academic:
        for section_id in ACADEMIC_REPORT_SECTION_IDS:
            if section_id not in ordered_ids:
                ordered_ids.append(section_id)
    for section_id in ordered_ids:
        filename = _SECTION_FILES[section_id]
        if section_id not in selected:
            if academic and section_id not in ACADEMIC_REPORT_SECTION_IDS:
                continue
            generated[filename] = ""
            continue
        if academic and section_id in _ACADEMIC_SECTION_FORMATTERS:
            if section_id == "appendices":
                generated[filename] = _format_section_academic_appendices(
                    data, executable=executable
                )
            else:
                generated[filename] = _ACADEMIC_SECTION_FORMATTERS[section_id](data)
        else:
            generated[filename] = _SECTION_FORMATTERS[section_id](data)
    # If an academic manuscript selects an older section (for example
    # assumptions or data_provenance) ensure its file is materialized too.
    if academic:
        for section_id in REPORT_SECTION_IDS:
            if section_id in selected and section_id not in ordered_ids:
                generated[_SECTION_FILES[section_id]] = _SECTION_FORMATTERS[section_id](
                    data
                )
    return generated


def _write_sections(
    data: Mapping[str, Any],
    project_dir: Path,
    *,
    executable: bool = False,
) -> None:
    sections_dir = project_dir / "_sections"
    sections_dir.mkdir(parents=True, exist_ok=True)
    for filename, content in _generate_sections(data, executable=executable).items():
        (sections_dir / filename).write_text(content, encoding="utf-8", newline="\n")


def _process_report_qmd(
    path: Path,
    data: Mapping[str, Any],
    *,
    executable: bool = False,
) -> None:
    del executable
    text = path.read_text(encoding="utf-8")
    metadata = data.get("metadata") or {}
    title = str(metadata.get("title") or "Scikit-Risk Report")
    subtitle = str(metadata.get("subtitle") or "")
    date = str(metadata.get("date") or "")
    abstract = _academic_abstract_text(data)
    keywords = _academic_keywords(data)
    language = str(metadata.get("language") or "en")
    authors = metadata.get("authors") or []
    if not authors:
        organization = metadata.get("organization")
        authors = [str(organization)] if organization else ["scikit-risk"]
    author_lines = "\n".join(
        f"  - {json.dumps(str(author), ensure_ascii=False)}" for author in authors
    )
    replacements = {
        "%%SKRISK_TITLE%%": json.dumps(title, ensure_ascii=False)[1:-1],
        "%%SKRISK_SUBTITLE%%": json.dumps(subtitle, ensure_ascii=False)[1:-1],
        "%%SKRISK_DATE%%": json.dumps(date, ensure_ascii=False)[1:-1],
        "%%SKRISK_AUTHORS_YAML%%": author_lines,
        "%%SKRISK_ABSTRACT%%": json.dumps(abstract, ensure_ascii=False)[1:-1],
        "%%SKRISK_KEYWORDS%%": ", ".join(
            json.dumps(keyword, ensure_ascii=False) for keyword in keywords
        ),
        "%%SKRISK_LANG%%": json.dumps(language, ensure_ascii=False)[1:-1],
    }
    for token, value in replacements.items():
        text = text.replace(token, value)
    selected = _selected_sections(data)
    include_lines = "\n\n".join(
        f"{{{{< include _sections/{_SECTION_FILES[section_id]} >}}}}"
        for section_id in selected
    )
    start_marker = "%%SKRISK_SECTIONS_START%%"
    end_marker = "%%SKRISK_SECTIONS_END%%"
    if start_marker in text and end_marker in text:
        before, remainder = text.split(start_marker, 1)
        _old, after = remainder.split(end_marker, 1)
        text = before + include_lines + after
    else:
        filtered_lines: list[str] = []
        for line in text.splitlines(keepends=True):
            if "{{< include _sections/" in line:
                skip = any(
                    filename in line and section_id not in selected
                    for section_id, filename in _SECTION_FILES.items()
                )
                if skip:
                    continue
            filtered_lines.append(line)
        text = "".join(filtered_lines)
    path.write_text(text, encoding="utf-8", newline="\n")


def _copy_tree_contents(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for child in source.iterdir():
        target = destination / child.name
        if child.is_dir():
            shutil.copytree(child, target, dirs_exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(child, target)


def _source_date_epoch(bundle: ReportBundle) -> str | None:
    manifest = bundle.data.get("provenance", {}).get("manifest")
    if not isinstance(manifest, Mapping):
        return None
    timestamps = manifest.get("timestamps")
    candidates: list[Any] = [manifest.get("created_at")]
    if isinstance(timestamps, Mapping):
        candidates.extend(
            [timestamps.get("completed_at"), timestamps.get("started_at")]
        )
    for raw in candidates:
        if not isinstance(raw, str) or not raw.strip():
            continue
        text = raw.strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            continue
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return str(max(0, int(parsed.timestamp())))
    return None


def _require_jupyter_kernel() -> None:
    if importlib.util.find_spec("ipykernel") is None or shutil.which("jupyter") is None:
        raise FileNotFoundError(_JUPYTER_INSTALL_GUIDANCE)


def _write_executable_model(
    project_dir: Path,
    bundle: ReportBundle,
    *,
    model: Any | None = None,
) -> None:
    target = project_dir / "model.yaml"
    candidate = model if model is not None else bundle._runtime.get("model")
    if candidate is not None:
        try:
            from .schema import dumps_model

            text = dumps_model(candidate)
        except Exception as exc:
            raise InvalidParameterError(
                "Executable academic manuscript rendering requires a portable "
                "model that can be serialized to YAML (for example load_model() "
                "or a Model built with registered operations)."
            ) from exc
        target.write_text(text, encoding="utf-8", newline="\n")
        return
    source_path = bundle._source_path
    candidates: list[Path] = []
    if source_path is not None:
        parent = source_path.parent
        candidates.extend(
            [
                parent / "source" / "model.yaml",
                parent / "model.yaml",
                parent / "quarto-source" / "model.yaml",
            ]
        )
    for candidate_path in candidates:
        if candidate_path.is_file():
            shutil.copyfile(candidate_path, target)
            return
    raise InvalidParameterError(
        "Executable academic manuscript rendering requires a portable model. "
        "Render with render_report(model, result, ..., executable=True), pass "
        "model=..., or keep source/model.yaml beside the loaded bundle."
    )


def _update_quarto_project(
    project_dir: Path,
    *,
    executable: bool = False,
    csl_filename: str | None = None,
) -> None:
    if not executable and csl_filename is None:
        return
    project_file = project_dir / "_quarto.yml"
    if not project_file.is_file():
        return
    raw = yaml.safe_load(project_file.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, Mapping):
        raise InvalidParameterError(
            f"Quarto project file must contain a YAML mapping: {project_file}"
        )
    data = copy.deepcopy(dict(raw))
    if executable:
        execute_section = data.get("execute")
        execute_mapping = (
            copy.deepcopy(dict(execute_section))
            if isinstance(execute_section, Mapping)
            else {}
        )
        execute_mapping["enabled"] = True
        execute_mapping.setdefault("cache", False)
        data["execute"] = execute_mapping
        data.setdefault("jupyter", "python3")
    if csl_filename is not None:
        data["csl"] = csl_filename
    project_file.write_text(
        yaml.safe_dump(
            _strict_json_value(data),
            sort_keys=False,
            allow_unicode=True,
            default_flow_style=False,
        ),
        encoding="utf-8",
        newline="\n",
    )


def _run_quarto_render(
    project_dir: Path,
    *,
    executable: str,
    format_name: str,
    pdf_engine: str,
    timeout: float,
    environment: Mapping[str, str] | None = None,
    run_executable: bool = False,
) -> tuple[tuple[str, ...], subprocess.CompletedProcess[str]]:
    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or timeout <= 0
    ):
        raise InvalidParameterError("timeout must be a positive number of seconds.")
    target, _extension, extra_args = _quarto_render_spec(format_name, pdf_engine)
    command = (
        executable,
        "render",
        "report.qmd",
        "--to",
        target,
        "--execute" if run_executable else "--no-execute",
        "--no-clean",
        "--output-dir",
        "_output",
        *extra_args,
    )
    try:
        completed = subprocess.run(
            list(command),
            cwd=project_dir,
            env=None if environment is None else dict(environment),
            capture_output=True,
            text=True,
            timeout=float(timeout),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"Quarto report render for format {format_name!r} timed out after "
            f"{timeout} seconds."
        ) from exc
    except OSError as exc:
        raise RuntimeError(f"Cannot execute Quarto at {executable!r}: {exc}") from exc
    if completed.returncode != 0:
        details = (completed.stderr or completed.stdout or "").strip()
        raise RuntimeError(
            f"Quarto report render failed for format {format_name!r} "
            f"(target {target!r}) with exit code {completed.returncode}."
            + (f"\n{details}" if details else "")
        )
    return command, completed


def _bundle_with_layout(
    bundle: ReportBundle,
    *,
    audience: str | None,
    sections: Sequence[str] | str | None,
) -> ReportBundle:
    current = bundle.data.get("layout")
    current_layout = current if isinstance(current, Mapping) else {}
    if audience is None and sections is None:
        if isinstance(current, Mapping) and isinstance(
            current.get("sections"), Sequence
        ):
            return bundle
        new_layout = _normalize_layout(None, None)
        data = copy.deepcopy(bundle.data)
        data["layout"] = new_layout
        copied = ReportBundle.from_dict(data)
        object.__setattr__(copied, "_runtime", bundle._runtime)
        object.__setattr__(copied, "_source_path", bundle._source_path)
        return copied
    effective_audience = (
        audience
        if audience is not None
        else str(current_layout.get("audience") or "consulting")
    )
    effective_sections = sections
    if effective_sections is None and audience is None:
        effective_sections = current_layout.get("sections")
    new_layout = _normalize_layout(effective_audience, effective_sections)
    if isinstance(current_layout.get("outputs"), Sequence) and not isinstance(
        current_layout.get("outputs"), (str, bytes, bytearray)
    ):
        new_layout["outputs"] = list(current_layout["outputs"])
    data = copy.deepcopy(bundle.data)
    data["layout"] = new_layout
    copied = ReportBundle.from_dict(data)
    object.__setattr__(copied, "_runtime", bundle._runtime)
    object.__setattr__(copied, "_source_path", bundle._source_path)
    return copied


def _copy_bundle_with_data(
    bundle: ReportBundle, data: Mapping[str, Any]
) -> ReportBundle:
    copied = ReportBundle.from_dict(data)
    object.__setattr__(copied, "_runtime", bundle._runtime)
    object.__setattr__(copied, "_source_path", bundle._source_path)
    return copied


def _notify_report_progress(
    progress: Callable[[str], None] | None,
    message: str,
) -> None:
    if progress is not None:
        progress(message)


def _render_bundle_impl(
    bundle: ReportBundle,
    output_path: Path,
    *,
    template_dir: Path | None,
    template_kind: str,
    brand_file: Path | Mapping[str, Any] | None,
    format_names: tuple[str, ...],
    pdf_engine: str,
    executable: str,
    version: str,
    timeout: float,
    keep_source: bool,
    result: Any | None,
    model: Any | None = None,
    run_executable: bool = False,
    progress: Callable[[str], None] | None = None,
) -> ReportArtifacts:
    _notify_report_progress(progress, "Preparing report template")
    with tempfile.TemporaryDirectory(prefix="skrisk-report-") as temporary:
        project_dir = Path(temporary) / "project"
        project_dir.mkdir(parents=True, exist_ok=True)
        _copy_template(template_dir, project_dir, template=template_kind)
        report_qmd = project_dir / "report.qmd"
        if not report_qmd.is_file():
            raise FileNotFoundError(
                f"Quarto report template is missing report.qmd: {project_dir}"
            )
        effective_branding = _prepare_branding(bundle, brand_file, project_dir)
        data = copy.deepcopy(bundle.data)
        data["branding"] = effective_branding
        _apply_branding_model_dag_config(data, effective_branding)
        if not isinstance(data.get("layout"), Mapping):
            data["layout"] = _normalize_layout(
                "academic" if template_kind == "academic" else None, None
            )
        working_bundle = _copy_bundle_with_data(bundle, data)
        _notify_report_progress(progress, "Materializing report bundle and figures")
        _materialize_bundle(working_bundle, project_dir, result=result, model=model)
        if run_executable:
            _write_executable_model(project_dir, working_bundle, model=model)
        csl_target = project_dir / _REPORT_CSL_FILENAME
        bibliography = working_bundle.data.get("bibliography")
        if isinstance(bibliography, Mapping):
            csl_meta = bibliography.get("csl")
            if isinstance(csl_meta, Mapping):
                candidate = project_dir / str(
                    csl_meta.get("file") or _REPORT_CSL_FILENAME
                )
                if candidate.is_file():
                    csl_target = candidate
        csl_filename = csl_target.name if csl_target.is_file() else None
        _update_quarto_project(
            project_dir,
            executable=run_executable,
            csl_filename=csl_filename,
        )
        _write_sections(working_bundle.data, project_dir, executable=run_executable)
        _process_report_qmd(report_qmd, working_bundle.data, executable=run_executable)
        environment = os.environ.copy()
        source_epoch = _source_date_epoch(working_bundle)
        if source_epoch is not None:
            environment["SOURCE_DATE_EPOCH"] = source_epoch
        if run_executable:
            environment["QUARTO_PYTHON"] = sys.executable
        commands: list[tuple[str, ...]] = []
        for format_name in format_names:
            _notify_report_progress(
                progress,
                f"Rendering {format_name.upper()} with Quarto",
            )
            command, _completed = _run_quarto_render(
                project_dir,
                executable=executable,
                format_name=format_name,
                pdf_engine=pdf_engine,
                timeout=timeout,
                environment=environment,
                run_executable=run_executable,
            )
            commands.append(command)
        _notify_report_progress(progress, "Collecting rendered report files")
        rendered_stage = project_dir / "_output"
        if not rendered_stage.is_dir():
            raise RuntimeError(
                "Quarto completed without creating the expected _output directory."
            )
        staged_files: dict[str, Path] = {}
        for format_name in format_names:
            extension = _SUPPORTED_FORMATS[format_name]
            expected = rendered_stage / f"report{extension}"
            if not expected.is_file():
                candidates = sorted(
                    path
                    for path in rendered_stage.rglob("*")
                    if path.is_file() and path.suffix.lower() == extension
                )
                if not candidates:
                    raise RuntimeError(
                        "Quarto completed but no rendered report file was found "
                        f"for format {format_name!r} in the staged output."
                    )
                expected = candidates[0]
            staged_files[format_name] = expected
        _notify_report_progress(progress, "Publishing report artifacts")
        output_path.mkdir(parents=True, exist_ok=True)
        _copy_tree_contents(rendered_stage, output_path)
        for filename in (
            REPORT_BUNDLE_FILENAME,
            _REPORT_MANIFEST_FILENAME,
            _REPORT_BIBLIOGRAPHY_FILENAME,
            _REPORT_CSL_FILENAME,
        ):
            source = project_dir / filename
            if source.is_file():
                shutil.copyfile(source, output_path / filename)
        figures_dir = project_dir / "figures"
        if figures_dir.is_dir():
            shutil.copytree(figures_dir, output_path / "figures", dirs_exist_ok=True)
        for relative, _format_name in _model_dag_asset_specs(
            working_bundle.data.get("model_dag")
        ):
            source_asset = _safe_relative_path(project_dir, relative)
            if not source_asset.is_file():
                continue
            target_asset = _safe_relative_path(output_path, relative)
            target_asset.parent.mkdir(parents=True, exist_ok=True)
            if source_asset.resolve() != target_asset.resolve():
                shutil.copyfile(source_asset, target_asset)
        rendered = {
            format_name: output_path / staged.relative_to(rendered_stage)
            for format_name, staged in staged_files.items()
        }
        project_source_path: Path | None = None
        if keep_source:
            project_source_path = output_path / "quarto-source"
            shutil.copytree(
                project_dir,
                project_source_path,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns(".quarto", "_output"),
            )
        figures = tuple(
            output_path / str(figure.get("path"))
            for figure in working_bundle.data.get("figures", [])
            if isinstance(figure, Mapping)
        )
        model_dag_svg, model_dag_png, model_dag_assets = _model_dag_artifact_paths(
            working_bundle.data.get("model_dag"),
            output_path,
        )
        _notify_report_progress(progress, "Report export completed")
        return ReportArtifacts(
            output_dir=output_path,
            report_json=output_path / REPORT_BUNDLE_FILENAME,
            manifest_path=output_path / _REPORT_MANIFEST_FILENAME,
            bibliography_path=output_path / _REPORT_BIBLIOGRAPHY_FILENAME,
            figures=figures,
            rendered=rendered,
            project_dir=project_source_path,
            command=commands[0] if commands else (),
            commands=tuple(commands),
            quarto_version=version,
            model_dag_svg=model_dag_svg,
            model_dag_png=model_dag_png,
            model_dag_assets=model_dag_assets,
        )


def render_report_bundle(
    bundle: ReportBundle | Mapping[str, Any],
    output_dir: str | Path,
    *,
    template_dir: str | Path | None = None,
    template: str | None = None,
    brand_file: str | Path | Mapping[str, Any] | None = None,
    format: str | Sequence[str] | None = None,
    formats: str | Sequence[str] | None = None,
    pdf_engine: str | None = None,
    quarto: str | Path | None = None,
    timeout: float = 300.0,
    overwrite: bool = True,
    keep_source: bool = False,
    result: Any | None = None,
    model: Any | None = None,
    include_model_dag: bool | None = None,
    model_dag: Mapping[str, Any] | bool | None = None,
    audience: str | None = None,
    sections: Sequence[str] | str | None = None,
    executable: bool = False,
    progress: Callable[[str], None] | None = None,
) -> ReportArtifacts:
    """Render a precomputed report bundle with the external Quarto CLI.

    The packaged template is copied to a temporary staging directory, the
    bundle is materialized there, Quarto runs with ``--no-execute`` for every
    requested format, and the rendered documents plus bundle artifacts are
    published to ``output_dir``. No files are written to the current working
    directory.

    Parameters
    ----------
    bundle : ReportBundle or mapping
        Report data contract to render.
    output_dir : str or pathlib.Path
        Explicit output directory for published artifacts.
    template_dir : str or pathlib.Path, optional
        Custom Quarto template directory overriding the packaged template.
    template : {"report", "academic"}, optional
        Packaged template name. Defaults to ``report``; ``academic`` selects
        the scholarly manuscript template (and defaults ``audience`` to
        ``academic`` when not supplied).
    brand_file : str, pathlib.Path or mapping, optional
        Brand YAML file copied as ``brand.yml`` in the staged project, or a
        brand mapping serialized to YAML. Defaults to the template's file.
    format : str, sequence of str or None, optional
        Backward-compatible single format or sequence alias for ``formats``.
        Supported values: ``html``, ``pdf``, ``docx`` or ``all``.
    formats : str, sequence of str or None, optional
        Output formats rendered from the same staged project in one call
        (default: ``html``). Comma-separated strings and ``all`` are accepted.
        PDF defaults to Quarto's Typst engine; see ``pdf_engine``.
    pdf_engine : str, optional
        PDF engine: ``typst`` (default), ``latex`` or explicit LaTeX engine
        names such as ``xelatex``, ``lualatex``, ``tectonic`` or ``pdflatex``.
    quarto : str or pathlib.Path, optional
        Explicit Quarto executable path; defaults to ``quarto`` on PATH.
    timeout : float, default 300.0
        Timeout in seconds for each Quarto subprocess.
    overwrite : bool, default True
        If false, fail before rendering when ``output_dir`` is non-empty.
    keep_source : bool, default False
        Copy the staged Quarto project source (excluding caches) to
        ``output_dir/quarto-source``.
    result : SimulationResult, optional
        Optional result for regenerating figures when rendering a loaded
        bundle without source figure files.
    model : Model, optional
        Optional portable model used by executable academic mode or to
        regenerate model DAG assets when rendering a loaded bundle without
        runtime model state.
    include_model_dag : bool, optional
        Explicitly enable or suppress the model DAG diagram/section for this
        render.
    model_dag : mapping or bool, optional
        Model DAG configuration override for this render.
    audience : {"consulting", "technical", "academic"}, optional
        Override the bundle audience preset for this render.
    sections : str or sequence of str, optional
        Explicit ordered section selection overriding the bundle layout for
        this render.
    executable : bool, default False
        Opt-in executable academic manuscript mode. Runs the portable model
        through a Jupyter kernel in the project uv environment, verifies the
        manifest and requires the optional ``execute`` extra; default rendering
        always uses ``--no-execute``.
    progress : callable, optional
        Optional callback receiving human-readable stage messages while
        preparing, rendering and publishing the report.

    Returns
    -------
    ReportArtifacts
        Paths to the bundle, figures and rendered documents for every format,
        plus Quarto version and command metadata.
    """
    if template is None and audience is None:
        bundle_data = bundle if isinstance(bundle, ReportBundle) else bundle
        if isinstance(bundle_data, ReportBundle):
            bundle_layout = bundle_data.data.get("layout")
        elif isinstance(bundle_data, Mapping):
            bundle_layout = bundle_data.get("layout")
        else:
            bundle_layout = None
        if (
            isinstance(bundle_layout, Mapping)
            and str(bundle_layout.get("audience")) == "academic"
        ):
            template = "academic"
    template_kind, audience = _resolve_template_selection(template, audience)
    if executable and template_kind != "academic":
        raise InvalidParameterError(
            "Executable report mode requires the academic manuscript template; "
            "pass audience='academic' or template='academic'."
        )
    _notify_report_progress(progress, "Checking Quarto and report settings")
    (
        output_path,
        format_names,
        engine,
        quarto_executable,
        version,
        template_path,
        brand_source,
    ) = _preflight_report_render(
        output_dir,
        format_value=format,
        formats_value=formats,
        pdf_engine=pdf_engine,
        template_dir=template_dir,
        brand_file=brand_file,
        quarto=quarto,
        overwrite=overwrite,
        run_executable=executable,
    )
    report_bundle = (
        bundle if isinstance(bundle, ReportBundle) else ReportBundle.from_dict(bundle)
    )
    report_bundle = _bundle_with_layout(
        report_bundle,
        audience=audience,
        sections=sections,
    )
    if include_model_dag is not None or model_dag is not None:
        data = copy.deepcopy(report_bundle.data)
        descriptor = report_bundle.data.get("model_dag")
        if isinstance(descriptor, Mapping):
            data["model_dag"] = _apply_model_dag_override_to_descriptor(
                descriptor,
                include_model_dag=include_model_dag,
                model_dag=model_dag,
            )
        elif include_model_dag is False or model_dag is False:
            data["model_dag"] = {
                "enabled": False,
                "assets": {},
                "figure_assets": {},
                "asset_paths": [],
            }
        else:
            enabling = (
                include_model_dag is True
                or model_dag is True
                or (
                    isinstance(model_dag, Mapping)
                    and bool(model_dag.get("enabled", True))
                )
            )
            effective_model = (
                model if model is not None else report_bundle._runtime.get("model")
            )
            if enabling and effective_model is not None:
                metadata_section = (
                    data.get("metadata")
                    if isinstance(data.get("metadata"), Mapping)
                    else {}
                )
                provenance_section = (
                    data.get("provenance")
                    if isinstance(data.get("provenance"), Mapping)
                    else {}
                )
                config = _resolve_model_dag_config(
                    effective_model,
                    metadata_section,
                    data.get("branding")
                    if isinstance(data.get("branding"), Mapping)
                    else None,
                    include_model_dag=include_model_dag,
                    model_dag=model_dag,
                )
                data["model_dag"] = _build_model_dag_descriptor(
                    effective_model,
                    metadata_section,
                    config,
                    model_provenance=(
                        provenance_section.get("model")
                        if isinstance(provenance_section.get("model"), Mapping)
                        else {}
                    ),
                    manifest_data=provenance_section,
                )
                layout_section = data.get("layout")
                if isinstance(layout_section, Mapping):
                    updated_layout = copy.deepcopy(dict(layout_section))
                    canonical_order = list(
                        ACADEMIC_REPORT_SECTION_IDS
                        if str(updated_layout.get("audience")) == "academic"
                        else REPORT_SECTION_IDS
                    )

                    def _insert_model_dag(order: list[str]) -> list[str]:
                        if "model_dag" in order:
                            return order
                        position = len(order)
                        model_dag_index = canonical_order.index("model_dag")
                        for index, section_id in enumerate(order):
                            if (
                                section_id in canonical_order
                                and canonical_order.index(section_id) > model_dag_index
                            ):
                                position = index
                                break
                        return [*order[:position], "model_dag", *order[position:]]

                    selected_layout = updated_layout.get("sections")
                    if isinstance(selected_layout, Sequence) and not isinstance(
                        selected_layout, (str, bytes, bytearray)
                    ):
                        updated_layout["sections"] = _insert_model_dag(
                            [str(section) for section in selected_layout]
                        )
                    available_layout = updated_layout.get("available_sections")
                    if isinstance(available_layout, Sequence) and not isinstance(
                        available_layout, (str, bytes, bytearray)
                    ):
                        updated_layout["available_sections"] = _insert_model_dag(
                            [str(section) for section in available_layout]
                        )
                    data["layout"] = updated_layout
        report_bundle = _copy_bundle_with_data(report_bundle, data)
    return _render_bundle_impl(
        report_bundle,
        output_path,
        template_dir=template_path,
        template_kind=template_kind,
        brand_file=brand_source,
        format_names=format_names,
        pdf_engine=engine,
        executable=quarto_executable,
        version=version,
        timeout=timeout,
        keep_source=keep_source,
        result=result,
        model=model,
        run_executable=executable,
        progress=progress,
    )


def render_report(
    model: Any,
    result: Any,
    output_dir: str | Path,
    *,
    manifest: Mapping[str, Any] | Any | None = None,
    template_dir: str | Path | None = None,
    template: str | None = None,
    brand_file: str | Path | Mapping[str, Any] | None = None,
    format: str | Sequence[str] | None = None,
    formats: str | Sequence[str] | None = None,
    pdf_engine: str | None = None,
    quarto: str | Path | None = None,
    timeout: float = 300.0,
    overwrite: bool = True,
    keep_source: bool = False,
    metadata: Mapping[str, Any] | None = None,
    assumptions: Sequence[str] | str | None = None,
    bibliography: Any | None = None,
    csl: str | os.PathLike[str] | Mapping[str, Any] | None = None,
    executable: bool = False,
    sensitivity: Any | None = None,
    scenarios: Any | None = None,
    include_sensitivity: bool = True,
    include_figures: bool = True,
    include_model_dag: bool | None = None,
    model_dag: Mapping[str, Any] | bool | None = None,
    confidence_levels: Sequence[float] | float = (0.95,),
    risk_tail: str = "upper",
    labels: Mapping[str, str] | None = None,
    units: Mapping[str, str] | None = None,
    summary_options: Mapping[str, Any] | None = None,
    figure_format: str = "png",
    audience: str | None = None,
    sections: Sequence[str] | str | None = None,
    outputs: str | Sequence[str] | None = None,
    branding: Mapping[str, Any] | None = None,
    stoplight_thresholds: Sequence[float] | float | None = None,
    stoplight_tail: str | None = None,
    stoplight_labels: Sequence[str] | Mapping[str, str] | None = None,
    progress: Callable[[str], None] | None = None,
) -> ReportArtifacts:
    """Build and render a Quarto report from a precomputed simulation result.

    This is the high-level reporting entry point. It never invokes
    ``model.run()``; all numbers are derived from the supplied ``result`` and
    run manifest. One call can render HTML, Typst/LaTeX PDF and DOCX from the
    same report bundle. Rendering is staged in a temporary directory and
    published to ``output_dir``; nothing is written to the current working
    directory implicitly.

    Parameters
    ----------
    model : skrisk.model.Model
        Model that produced ``result``.
    result : skrisk.results.SimulationResult
        Precomputed simulation result.
    output_dir : str or pathlib.Path
        Explicit output directory for bundle files and rendered reports.
    manifest : mapping or path, optional
        Run manifest; defaults to ``result.run_manifest()``.
    template_dir : str or pathlib.Path, optional
        Custom Quarto template directory; see
        :func:`copy_report_template` and the reporting guide.
    template : {"report", "academic"}, optional
        Packaged template name. Defaults to ``report``; ``academic`` selects
        the scholarly manuscript template (and defaults ``audience`` to
        ``academic`` when not supplied).
    brand_file : str, pathlib.Path or mapping, optional
        Brand YAML file or mapping overriding the staged ``brand.yml``.
    format : str, sequence of str or None, optional
        Backward-compatible single format or sequence alias for ``formats``.
    formats : str, sequence of str or None, optional
        Output formats: ``html``, ``pdf``, ``docx`` or ``all`` (default:
        ``html``). PDF defaults to Quarto's Typst engine.
    pdf_engine : str, optional
        PDF engine: ``typst`` (default), ``latex`` or explicit LaTeX engine.
    quarto : str or pathlib.Path, optional
        Explicit Quarto executable path.
    timeout : float, default 300.0
        Quarto render timeout in seconds per format.
    overwrite : bool, default True
        If false, fail before rendering when ``output_dir`` is non-empty.
    keep_source : bool, default False
        Copy the staged Quarto source to ``output_dir/quarto-source``.
    metadata, assumptions, bibliography, csl, sensitivity, scenarios,
    include_sensitivity, include_figures, include_model_dag, model_dag,
    confidence_levels, risk_tail, labels, units, summary_options,
    figure_format, audience, sections, outputs, branding,
    stoplight_thresholds, stoplight_tail, stoplight_labels
        Forwarded to :func:`build_report_bundle`. ``audience`` selects the
        consulting (default), technical or academic section preset; ``sections``
        overrides it with an ordered selection; ``outputs`` restricts tables
        and figures to chosen nodes; ``branding`` supplies programmatic brand
        overrides; ``csl`` styles the bibliography; stoplight thresholds add
        Green/Yellow/Red probability bands.
    executable : bool, default False
        Opt-in executable academic manuscript mode. Replays the portable model
        through a Jupyter kernel in the project uv environment, verifies the
        manifest and requires the optional ``execute`` extra. Default rendering
        always uses precomputed results with ``--no-execute``.
    progress : callable, optional
        Optional callback receiving human-readable stage messages while
        building, rendering and publishing the report.

    Returns
    -------
    ReportArtifacts
        Paths to ``report.json``, ``manifest.json``, ``references.bib``,
        figures, rendered reports per format and optional project source.
    """
    template_kind, audience = _resolve_template_selection(template, audience)
    if executable and template_kind != "academic":
        raise InvalidParameterError(
            "Executable report mode requires the academic manuscript template; "
            "pass audience='academic' or template='academic'."
        )
    _notify_report_progress(progress, "Checking Quarto and report settings")
    (
        output_path,
        format_names,
        engine,
        quarto_executable,
        version,
        template_path,
        brand_source,
    ) = _preflight_report_render(
        output_dir,
        format_value=format,
        formats_value=formats,
        pdf_engine=pdf_engine,
        template_dir=template_dir,
        brand_file=brand_file,
        quarto=quarto,
        overwrite=overwrite,
        run_executable=executable,
    )
    _notify_report_progress(progress, "Building versioned report bundle")
    bundle = build_report_bundle(
        model,
        result,
        manifest=manifest,
        metadata=metadata,
        assumptions=assumptions,
        bibliography=bibliography,
        csl=csl,
        sensitivity=sensitivity,
        scenarios=scenarios,
        include_sensitivity=include_sensitivity,
        include_figures=include_figures,
        include_model_dag=include_model_dag,
        model_dag=model_dag,
        confidence_levels=confidence_levels,
        risk_tail=risk_tail,
        labels=labels,
        units=units,
        summary_options=summary_options,
        figure_format=figure_format,
        audience=audience,
        sections=sections,
        outputs=outputs,
        branding=branding,
        stoplight_thresholds=stoplight_thresholds,
        stoplight_tail=stoplight_tail,
        stoplight_labels=stoplight_labels,
    )
    return _render_bundle_impl(
        bundle,
        output_path,
        template_dir=template_path,
        template_kind=template_kind,
        brand_file=brand_source,
        format_names=format_names,
        pdf_engine=engine,
        executable=quarto_executable,
        version=version,
        timeout=timeout,
        keep_source=keep_source,
        result=None,
        model=model,
        run_executable=executable,
        progress=progress,
    )


@dataclass(frozen=True)
class ReportArtifacts:
    """Paths and metadata for generated report artifacts.

    Attributes
    ----------
    output_dir : pathlib.Path
        Explicit output directory.
    report_json : pathlib.Path
        Path to the versioned report data contract (``report.json``).
    manifest_path : pathlib.Path
        Path to the copied run manifest (``manifest.json``).
    bibliography_path : pathlib.Path
        Path to the generated BibTeX bibliography (``references.bib``).
    figures : tuple of pathlib.Path
        Paths to materialized figure files declared by the contract.
    rendered : dict of str to pathlib.Path
        Mapping of rendered format name (for example ``"html"``) to output
        file path. Empty for bundle-only writes.
    project_dir : pathlib.Path or None
        Copied Quarto project source directory when ``keep_source=True``.
    command : tuple of str
        First Quarto command executed for rendering, or empty for bundle-only
        writes.
    commands : tuple of tuple of str
        All Quarto commands executed, one per rendered format.
    quarto_version : str or None
        Detected Quarto CLI version used for rendering.
    model_dag_svg, model_dag_png : pathlib.Path or None
        Staged print-friendly model DAG vector/raster assets when enabled.
    model_dag_assets : tuple of pathlib.Path
        All materialized model DAG asset copies (root and figures paths).
    """

    output_dir: Path
    report_json: Path
    manifest_path: Path
    bibliography_path: Path
    figures: tuple[Path, ...] = ()
    rendered: dict[str, Path] = field(default_factory=dict)
    project_dir: Path | None = None
    command: tuple[str, ...] = ()
    commands: tuple[tuple[str, ...], ...] = ()
    quarto_version: str | None = None
    model_dag_svg: Path | None = None
    model_dag_png: Path | None = None
    model_dag_assets: tuple[Path, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly mapping of artifact paths and metadata."""
        return {
            "output_dir": str(self.output_dir),
            "report_json": str(self.report_json),
            "manifest_path": str(self.manifest_path),
            "bibliography_path": str(self.bibliography_path),
            "figures": [str(path) for path in self.figures],
            "rendered": {
                name: str(path) for name, path in sorted(self.rendered.items())
            },
            "project_dir": str(self.project_dir) if self.project_dir else None,
            "command": list(self.command),
            "commands": [list(command) for command in self.commands],
            "quarto_version": self.quarto_version,
            "model_dag_svg": (str(self.model_dag_svg) if self.model_dag_svg else None),
            "model_dag_png": (str(self.model_dag_png) if self.model_dag_png else None),
            "model_dag_assets": [str(path) for path in self.model_dag_assets],
        }
