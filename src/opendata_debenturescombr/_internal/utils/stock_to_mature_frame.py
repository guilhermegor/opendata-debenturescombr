"""Header cleanup and typing of the raw SND stock to mature frame (pure transform, no I/O).

The header's ``Estoque em dd/mm/yyyy`` label carries the generation day, so it is dropped from
the label before the contract check. Columns are renamed to UPPER_SNAKE; the trailing empty
column (the header ends with a tab) is dropped, and so is the closing ``Total`` row, which is
an aggregate and not an asset: its label sits under ``Volume Emitido`` and its asset cell is
empty. The export always ends with that row, so one that lacks it was cut off.
"""

from __future__ import annotations

from collections.abc import Callable
import re

import pandas as pd

from opendata_debenturescombr._internal.utils.characteristics_frame import _to_decimal
from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


_RE_STOCK_DATE = re.compile(rb"Estoque em \d{2}/\d{2}/\d{4}")
_RE_TOTAL_LINE = re.compile(rb"\n\t{7}Total\t[0-9.,]+\s*\Z")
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
def require_total_line(bytes_body: bytes) -> None:
    """Refuse an export that does not end with its closing ``Total`` line.

    Parameters
    ----------
    bytes_body : bytes
        The export after the preamble (header first).

    Returns
    -------
    None

    Raises
    ------
    ValueError
        When the last line is not the ``Total`` line, so the download was cut off.
    """
    if not _RE_TOTAL_LINE.search(bytes_body):
        raise ValueError("SND stock to mature export ends before its Total line: cut off")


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
def _identity(ser_text: pd.Series) -> pd.Series:
    """Return a text column unchanged."""
    return ser_text


_DICT_PARSERS: dict[str, Callable[[pd.Series], pd.Series]] = {
    **dict.fromkeys(TUPLE_DATE_COLS, _to_date),
    **dict.fromkeys(TUPLE_DECIMAL_COLS, _to_decimal),
}


@type_checker
def _drop_total_row(df_text: pd.DataFrame) -> pd.DataFrame:
    """Drop the closing ``Total`` row; any other row without an asset code raises."""
    ser_is_total = df_text["VOLUME_EMITIDO"].eq("Total").fillna(value=False)
    df_assets = df_text.loc[~ser_is_total].reset_index(drop=True)
    if df_assets["ATIVO"].isna().any():
        raise ValueError("SND stock to mature has a row without an asset code")
    return df_assets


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
        stripped text; missing cells are ``NA``. The frame is built column by column because
        ``DataFrame.apply`` returns a zero-row frame unchanged, which would leave an export
        with no asset rows with raw text dtypes.

    Raises
    ------
    ValueError
        When a date or amount cell holds text of another shape, or a row other than ``Total``
        has no asset code (the layout changed).
    """
    df_named = df_raw.loc[:, ~df_raw.columns.str.startswith("Unnamed")]
    df_text = df_named.rename(columns=upper_snake).apply(_clean_text)
    df_assets = _drop_total_row(df_text)
    return pd.DataFrame(
        {
            str_col: _DICT_PARSERS.get(str(str_col), _identity)(df_assets[str_col])
            for str_col in df_assets.columns
        },
        index=df_assets.index,
    )
