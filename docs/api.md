# API Reference

This reference is generated from the Python source docstrings with
[`mkdocstrings`](https://mkdocstrings.github.io/) using the NumPy docstring
convention. Every stable public object is importable directly from `skrisk`;
the complete grouped export list, typing guarantees and deprecation policy are
documented in [Public API and versioning](guides/public-api.md).

The deprecated legacy graph API (`RiskProject`) is summarized at the end and
covered in detail by the
[RiskProject migration guide](guides/migrating-from-riskproject.md) and
[RiskProject migration lab](tutorials/appendices/riskproject-migration-lab.md).
For runnable examples covering every distribution, safe expression and
operation, custom registration and the CLI, see the
[appendices and labs](tutorials/appendices/index.md).

## Core model and simulation

::: skrisk.model.Model

::: skrisk.results.SimulationResult

::: skrisk.engine

::: skrisk.validation.ValidationReport

::: skrisk.validation.ValidationIssue

::: skrisk.utils

## Model DAG representation and renderers

::: skrisk.dag

## Model files, schema and hashing

::: skrisk.schema

## Distributions and fitting

::: skrisk.distributions

::: skrisk.fit

## Operations and safe expressions

::: skrisk.operations

::: skrisk.expressions

## Correlations, sampling and random streams

::: skrisk.correlations

::: skrisk.sampling

::: skrisk.rng

## Summary analytics and risk metrics

::: skrisk.analytics

::: skrisk.sensitivity

::: skrisk.sobol

::: skrisk.calibration

`skrisk.risk` is a compatibility module re-exporting risk helpers from
`skrisk.analytics`; `skrisk.backtesting` re-exports calibration helpers from
`skrisk.calibration`. Prefer the top-level `skrisk` exports in new code.

## Scenarios and visualization

::: skrisk.scenarios

::: skrisk.visualization

::: skrisk.benchmarks

## Data import and result export

::: skrisk.data

::: skrisk.export

## Reproducibility and reporting

::: skrisk.reproducibility

::: skrisk.reporting

## CLI and shared services

::: skrisk.cli.main

::: skrisk.services

## Optional local UI workbench

::: skrisk.ui

## Exceptions

::: skrisk.exceptions

## Legacy compatibility

::: skrisk.base.RiskProject
