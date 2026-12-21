"""Renaming and typing of the raw SND secondary-market prices frame (pure transform, no I/O).

Every column is renamed from the source label to UPPER_SNAKE (``snd_export.upper_snake``).
Dates are ``dd/mm/yyyy``, counts are plain digits, prices and the curve percentage use a
decimal comma with ``.`` thousands (parsed to ``Decimal``, never ``float``). Blank cells, the
``-`` placeholder and the ``ND`` ("not available") marker are missing.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, InvalidOperation

import pandas as pd

from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


_SET_MISSING = frozenset({"", "-", "ND"})
TUPLE_DATE_COLS = ("DATA",)
TUPLE_INTEGER_COLS = ("QUANTIDADE", "NUMERO_DE_NEGOCIOS")
TUPLE_DECIMAL_COLS = ("PU_MINIMO", "PU_MEDIO", "PU_MAXIMO", "PU_DA_CURVA")


@type_checker
def _clean_text(ser_raw: pd.Series) -> pd.Series:
    """Strip every cell and turn blanks, ``-`` and ``ND`` into missing values."""
    ser_stripped = ser_raw.astype("string").str.strip()
    return ser_stripped.mask(ser_stripped.isin(_SET_MISSING) | ser_stripped.isna(), pd.NA)


@type_checker
def _to_date(ser_text: pd.Series) -> pd.Series:
    """Parse ``dd/mm/yyyy`` text to ``date`` (missing stays missing; any other text raises)."""
    return pd.to_datetime(ser_text, format="%d/%m/%Y", errors="raise").dt.date


@type_checker
def _to_integer(ser_text: pd.Series) -> pd.Series:
    """Parse digits to nullable ``Int64`` (any other text raises)."""
    return pd.to_numeric(ser_text, errors="raise").astype("Int64")


@type_checker
def _decimal_or_raise(str_value: str) -> Decimal:
    """Parse one decimal-comma cell, turning ``InvalidOperation`` into ``ValueError``."""
    try:
        return Decimal(str_value.replace(".", "").replace(",", "."))
    except InvalidOperation as err:
        raise ValueError(f"malformed decimal cell: {str_value!r}") from err


@type_checker
def _to_decimal(ser_text: pd.Series) -> pd.Series:
    """Parse decimal-comma text (``1.234,56``) to ``Decimal``; missing becomes ``None``."""
    return ser_text.map(_decimal_or_raise, na_action="ignore").astype("object")


@type_checker
def _identity(ser_text: pd.Series) -> pd.Series:
    """Return a text column unchanged."""
    return ser_text


_DICT_PARSERS: dict[str, Callable[[pd.Series], pd.Series]] = {
    **dict.fromkeys(TUPLE_DATE_COLS, _to_date),
    **dict.fromkeys(TUPLE_INTEGER_COLS, _to_integer),
    **dict.fromkeys(TUPLE_DECIMAL_COLS, _to_decimal),
}


@type_checker
def normalise_secondary_market(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Rename the export to UPPER_SNAKE and type its dates, counts and prices.

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the source's column labels.

    Returns
    -------
    pd.DataFrame
        The renamed frame: dates as ``date``, counts as ``Int64``, prices and the curve
        percentage as ``Decimal``, every other column as stripped text; missing cells are ``NA``.

    Raises
    ------
    ValueError
        When a date, count or price cell holds text of another shape (the layout changed).
    """
    df_text = df_raw.rename(columns=upper_snake).apply(_clean_text)
    return df_text.apply(lambda ser_col: _DICT_PARSERS.get(str(ser_col.name), _identity)(ser_col))
