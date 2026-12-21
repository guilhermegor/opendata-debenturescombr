"""Renaming and typing of the raw SND event unit prices frame (pure transform, no I/O).

Columns are renamed from the source label to UPPER_SNAKE (``snd_export.upper_snake``). The
date is ``dd/mm/yyyy`` and the PU uses a decimal comma (parsed to ``Decimal``, never
``float``). Blank cells and the ``-`` placeholder are missing.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, InvalidOperation
import re

import pandas as pd

from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


_RE_TRAILING_TAB: re.Pattern[bytes] = re.compile(rb"\t(?=\r?$)", re.MULTILINE)
_SET_MISSING = frozenset({"", "-"})


@type_checker
def drop_trailing_tab(bytes_body: bytes) -> bytes:
    """Drop the tab that ends every data line but not the header.

    Without it pandas reads the first column as the index and shifts every value one label.

    Parameters
    ----------
    bytes_body : bytes
        The export from its header row on.

    Returns
    -------
    bytes
        The same lines with the trailing tab removed.
    """
    return _RE_TRAILING_TAB.sub(b"", bytes_body)


@type_checker
def _clean_text(ser_raw: pd.Series) -> pd.Series:
    """Strip every cell and turn blanks and the ``-`` placeholder into missing values."""
    ser_stripped = ser_raw.astype("string").str.strip()
    return ser_stripped.mask(ser_stripped.isin(_SET_MISSING) | ser_stripped.isna(), pd.NA)


@type_checker
def _to_date(ser_text: pd.Series) -> pd.Series:
    """Parse ``dd/mm/yyyy`` text to ``date`` (missing stays missing; any other text raises)."""
    return pd.to_datetime(ser_text, format="%d/%m/%Y", errors="raise").dt.date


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
    "DATA": _to_date,
    "PU_DE_EVENTO": _to_decimal,
}


@type_checker
def normalise_event_unit_prices(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Rename the export to UPPER_SNAKE and type its date and PU.

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the source's column labels.

    Returns
    -------
    pd.DataFrame
        The renamed frame: ``DATA`` as ``date``, ``PU_DE_EVENTO`` as ``Decimal``, every other
        column as stripped text; missing cells are ``NA``.

    Raises
    ------
    ValueError
        When a date or PU cell holds text of another shape (the layout changed).
    """
    df_text = df_raw.rename(columns=upper_snake).apply(_clean_text)
    return df_text.apply(lambda ser_col: _DICT_PARSERS.get(str(ser_col.name), _identity)(ser_col))
