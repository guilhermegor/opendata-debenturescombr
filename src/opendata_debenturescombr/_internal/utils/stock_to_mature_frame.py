"""Header cleanup and typing of the raw SND stock to mature frame (pure transform, no I/O).

The header's ``Estoque em dd/mm/yyyy`` label carries the generation day, so it is dropped from
the label before the contract check. Columns are renamed to UPPER_SNAKE; the trailing empty
column (the header ends with a tab) is dropped, and so is the closing ``Total`` row, which is
an aggregate and not an asset.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, InvalidOperation
import re

import pandas as pd

from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


_RE_STOCK_DATE = re.compile(rb"Estoque em \d{2}/\d{2}/\d{4}")
_SET_MISSING = frozenset({"", "-"})
TUPLE_DATE_COLS = ("DATA_DO_EVENTO", "DATA_DO_VENCIMENTO", "DATA_DA_REPACTUACAO", "DATA_EMISSAO")
TUPLE_DECIMAL_COLS = ("VOLUME_EMITIDO", "ESTOQUE_EM")


@type_checker
def drop_stock_date(bytes_body: bytes) -> bytes:
    """Remove the generation date from the ``Estoque em <date>`` label of the header.

    Parameters
    ----------
    bytes_body : bytes
        The export after the preamble (header first).

    Returns
    -------
    bytes
        The same bytes with only that label shortened to ``Estoque em``.
    """
    return _RE_STOCK_DATE.sub(b"Estoque em", bytes_body, count=1)


@type_checker
def _clean_text(ser_raw: pd.Series) -> pd.Series:
    """Strip every cell and turn blanks and the ``-`` placeholder into missing values."""
    ser_stripped = ser_raw.astype("string").str.strip()
    return ser_stripped.mask(ser_stripped.isin(_SET_MISSING) | ser_stripped.isna(), pd.NA)


@type_checker
def _to_date(ser_text: pd.Series) -> pd.Series:
    """Parse ``dd/mm/yyyy`` text to ``date`` (missing stays missing; other text raises)."""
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
    **dict.fromkeys(TUPLE_DATE_COLS, _to_date),
    **dict.fromkeys(TUPLE_DECIMAL_COLS, _to_decimal),
}


@type_checker
def normalise_stock_to_mature(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Rename the export to UPPER_SNAKE and type its dates and amounts.

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the source's column labels.

    Returns
    -------
    pd.DataFrame
        One row per asset: dates as ``date``, amounts as ``Decimal``, every other column as
        stripped text; missing cells are ``NA``.

    Raises
    ------
    ValueError
        When a date or amount cell holds text of another shape (the layout changed).
    """
    df_named = df_raw.loc[:, ~df_raw.columns.str.startswith("Unnamed")]
    df_text = df_named.rename(columns=upper_snake).apply(_clean_text)
    df_assets = df_text.loc[df_text["ATIVO"].notna()].reset_index(drop=True)
    return df_assets.apply(
        lambda ser_col: _DICT_PARSERS.get(str(ser_col.name), _identity)(ser_col)
    )
