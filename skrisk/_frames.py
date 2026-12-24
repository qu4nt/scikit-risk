"""Internal explicit DataFrame accessors shared by result wrapper classes."""

from __future__ import annotations

from typing import Any

import pandas as pd


class DataFrameProxy:
    """Explicit pandas accessors for result objects with ``to_dataframe()``.

    Result wrapper classes expose their tabular view through explicit
    properties rather than dynamic attribute forwarding. This keeps the public
    surface inspectable and typed while preserving common read-only access such
    as ``result.loc[...]`` and ``result.columns``.
    """

    def to_dataframe(self) -> pd.DataFrame:  # pragma: no cover - overridden
        raise NotImplementedError

    @property
    def loc(self) -> Any:
        """Pandas ``.loc`` indexer for the DataFrame view."""
        return self.to_dataframe().loc

    @property
    def iloc(self) -> Any:
        """Pandas ``.iloc`` indexer for the DataFrame view."""
        return self.to_dataframe().iloc

    @property
    def at(self) -> Any:
        """Pandas ``.at`` indexer for the DataFrame view."""
        return self.to_dataframe().at

    @property
    def iat(self) -> Any:
        """Pandas ``.iat`` indexer for the DataFrame view."""
        return self.to_dataframe().iat

    @property
    def columns(self) -> pd.Index:
        """Column labels of the DataFrame view."""
        return self.to_dataframe().columns

    @property
    def index(self) -> pd.Index:
        """Row labels of the DataFrame view."""
        return self.to_dataframe().index

    @property
    def shape(self) -> tuple[int, int]:
        """Shape of the DataFrame view."""
        return self.to_dataframe().shape

    @property
    def dtypes(self) -> pd.Series:
        """Column dtypes of the DataFrame view."""
        return self.to_dataframe().dtypes

    @property
    def empty(self) -> bool:
        """Whether the DataFrame view contains no rows or columns."""
        return self.to_dataframe().empty

    @property
    def size(self) -> int:
        """Number of elements in the DataFrame view."""
        return self.to_dataframe().size

    @property
    def ndim(self) -> int:
        """Number of dimensions of the DataFrame view."""
        return self.to_dataframe().ndim

    @property
    def axes(self) -> list[pd.Index]:
        """Axes of the DataFrame view."""
        return self.to_dataframe().axes

    def head(self, n: int = 5) -> pd.DataFrame:
        """Return the first ``n`` rows of the DataFrame view."""
        return self.to_dataframe().head(n)

    def tail(self, n: int = 5) -> pd.DataFrame:
        """Return the last ``n`` rows of the DataFrame view."""
        return self.to_dataframe().tail(n)

    def describe(self, *args: Any, **kwargs: Any) -> pd.DataFrame:
        """Return pandas summary statistics for the DataFrame view."""
        return self.to_dataframe().describe(*args, **kwargs)
