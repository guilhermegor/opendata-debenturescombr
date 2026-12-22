"""Renaming and typing of the raw SND primary-offer frame (pure transform, no I/O).

Every column is renamed from the source label to UPPER_SNAKE (``snd_export.upper_snake``).
Dates are ``dd/mm/yyyy`` (day and month unpadded), the volume uses a thousands dot and a
decimal comma (parsed to ``Decimal``, never ``float``). Blank cells, the ``-`` placeholder and the
empty date ``//`` are missing. The export closes with a ``Volume Total:`` line that is not a
debenture.
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from opendata_debenturescombr._internal.utils.characteristics_frame import _to_decimal
from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


_SET_MISSING = frozenset({"", "-", "//"})
STR_KEY_COL = "CODIGO_DO_ATIVO"
STR_FOOTER_COL = "DATA_DE_REGISTRO_NA_CVM"
STR_FOOTER_MARKER = "Volume Total:"
TUPLE_DATE_COLS = ("DATA_DE_EMISSAO", "DATA_DE_REGISTRO_NO_SND", "DATA_DE_REGISTRO_NA_CVM")
TUPLE_DECIMAL_COLS = ("VOLUME_EM_MOEDA_DA_EPOCA",)


@type_checker
def _clean_text(ser_raw: pd.Series) -> pd.Series:
    """Strip every cell and turn blanks and the ``-`` placeholder into missing values."""
    ser_stripped = ser_raw.astype("string").str.strip()
    return ser_stripped.mask(ser_stripped.isin(_SET_MISSING) | ser_stripped.isna(), pd.NA)


@type_checker
def _to_date(ser_text: pd.Series) -> pd.Series:
    """Parse ``d/m/yyyy`` text to ``date`` (missing stays missing; other text raises)."""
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
def _drop_total_line(df_text: pd.DataFrame) -> pd.DataFrame:
    """Drop the ``Volume Total:`` line; any other row without a code is a layout change."""
    ser_no_code = df_text[STR_KEY_COL].isna()
    ser_marker = (df_text[STR_FOOTER_COL] == STR_FOOTER_MARKER).fillna(False).astype(bool)
    ser_footer = ser_no_code & ser_marker
    _reject_codeless_rows(ser_no_code & ~ser_footer)
    _require_total_line(ser_footer)
    return df_text.loc[~ser_no_code].reset_index(drop=True)


@type_checker
def _reject_codeless_rows(ser_codeless: pd.Series) -> None:
    """Raise when a row other than the ``Volume Total:`` line has no debenture code."""
    if ser_codeless.any():
        raise ValueError("SND primary-offer row without a debenture code that is not the total")


@type_checker
def _require_total_line(ser_footer: pd.Series) -> None:
    """Raise when the export lacks its ``Volume Total:`` line, the mark of a full download."""
    if not ser_footer.any():
        raise ValueError("SND primary-offer export has no Volume Total line (truncated download)")


@type_checker
def normalise_primary_offers(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Rename the export to UPPER_SNAKE, drop its total line and type dates and volume.

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the source's column labels (the unlabelled
        trailing column pandas reads as ``Unnamed: N`` included).

    Returns
    -------
    pd.DataFrame
        One row per issued debenture: dates as ``date``, volume as ``Decimal``, every other
        column as stripped text; missing cells are ``NA``. The frame is built column by
        column because ``DataFrame.apply`` returns a zero-row frame unchanged, which would
        leave an empty period with raw text dtypes.

    Raises
    ------
    ValueError
        When a row has no debenture code and is not the ``Volume Total:`` line, or a date
        or volume cell holds text of another shape (the layout changed).
    """
    df_text = (
        df_raw.loc[:, ~df_raw.columns.str.startswith("Unnamed:")]
        .rename(columns=upper_snake)
        .apply(_clean_text)
    )
    df_rows = _drop_total_line(df_text)
    return pd.DataFrame(
        {
            str_col: _DICT_PARSERS.get(str(str_col), _identity)(df_rows[str_col])
            for str_col in df_rows.columns
        },
        index=df_rows.index,
    )
