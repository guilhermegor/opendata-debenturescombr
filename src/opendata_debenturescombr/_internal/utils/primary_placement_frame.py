"""Header merge and typing of the three SND primary-market placement exports (no I/O).

``destinodecolocacao_e.asp`` carries a two-row header: the first row names the investor class
above each ``Quantidade de Subscritores`` / ``Quantidade Subscrita`` pair (and leaves the
fixed columns blank), the second names the column. :func:`merge_destination_header` joins the
two labels into one source label per column; the ``Observacao:`` column exists only in the
first row. Nothing is invented: every name is built from labels the export writes.

All frames are renamed with ``snd_export.upper_snake``; dates are ``dd/mm/yyyy``, amounts and
percentages use a decimal comma (``Decimal``, never ``float``), counts use ``.`` as the
thousands separator (``Int64``), and blank cells and the ``-`` placeholder are missing.
"""

from __future__ import annotations

from collections.abc import Callable
import logging

import pandas as pd

from opendata_debenturescombr._internal.utils.characteristics_frame import (
    _clean_text,
    _identity,
    _to_date,
    _to_decimal,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


_LOGGER = logging.getLogger(__name__)
_STR_SEP = "\t"
_STR_GROUPED_INTEGER = r"(?:\d+|\d{1,3}(?:\.\d{3})+)"
_INT_HEADER_ROWS = 2
TUPLE_COMMISSION_DATE_COLS = ("DATA_DE_REGISTRO_CVM",)
TUPLE_COMMISSION_DECIMAL_COLS = (
    "PERCENT_COORDENADOR",
    "PERCENT_GARANTIA",
    "PERCENT_COLOCACAO",
    "PERCENT_OUTROS",
    "PERCENT_TOTAL_DE_COMISSAO",
    "PERCENT_REGIME_DE_COLOCACAO_FIRME",
    "PERCENT_REGIME_DE_COLOCACAO_MELHORES_ESFORCOS",
    "VOLUME_EM_MOEDA_DA_EMISSAO",
    "VOLUME_EM_US",
)
TUPLE_DESTINATION_DATE_COLS = (
    "DATA_DO_INICIO_DE_DISTRIBUICAO",
    "DATA_LIMITE_DE_ENCERRAMENTO",
    "DATA_DO_ENCERRAMENTO_DE_DISTRIBUICAO",
    "DATA_DA_PUBLICACAO_DO_ANUNCIO_DE_INICIO",
    "DATA_DA_PUBLICACAO_DO_ANUNCIO_DE_ENCERRAMENTO",
)
TUPLE_DESTINATION_DECIMAL_COLS = ("VALOR_NOMINAL_NA_DATA_DE_EMISSAO", "PRECO_DE_SUBSCRICAO")
TUPLE_PROGRAMS_DECIMAL_COLS = ("VOLUME_TOTAL",)


@type_checker
def _require_header_rows(list_lines: list[bytes]) -> list[bytes]:
    """Return the lines unchanged, refusing an export that ends before its second header row."""
    if len(list_lines) < _INT_HEADER_ROWS:
        raise ValueError("SND destination export lacks its second header row: cut off")
    return list_lines


@type_checker
def merge_destination_header(bytes_body: bytes) -> bytes:
    """Collapse the two header rows of the destination export into one source-label row.

    The carried class label is only meaningful on the subscriber pairs; the fixed columns
    precede the first class label, carry an empty one and keep their own label.

    Each column is named ``"<investor class> <column label>"`` (the class label is carried
    across its pair of columns); fixed columns keep their second-row label, and a column
    labelled only in the first row keeps that label.

    Parameters
    ----------
    bytes_body : bytes
        The export from its first header row on (preamble already stripped), latin-1.

    Returns
    -------
    bytes
        One header line of joined labels followed by every data line, bytes untouched.
    """
    list_lines = _require_header_rows(bytes_body.splitlines(keepends=True))
    list_group = list_lines[0].decode(STR_SND_ENCODING).rstrip("\r\n").split(_STR_SEP)
    list_label = list_lines[1].decode(STR_SND_ENCODING).rstrip("\r\n").split(_STR_SEP)
    list_label += [""] * (len(list_group) - len(list_label))
    list_carried: list[str] = []
    for str_cell in list_group:
        list_carried.append(str_cell.strip() or (list_carried[-1] if list_carried else ""))
    list_merged = [
        f"{str_group} {str_label.strip()}".strip() if str_label.strip() else str_group
        for str_group, str_label in zip(list_carried, list_label, strict=True)
    ]
    bytes_header = _STR_SEP.join(list_merged).encode(STR_SND_ENCODING) + b"\r\n"
    return bytes_header + b"".join(list_lines[2:])


@type_checker
def _to_integer(ser_text: pd.Series) -> pd.Series:
    """Parse counts written with ``.`` as thousands separator to ``Int64`` (else raises).

    Ungrouped digits (``1608``) pass; every separator must introduce a group of exactly three
    digits, so ``12.5`` is refused rather than read as 125.
    """
    if not ser_text.str.fullmatch(_STR_GROUPED_INTEGER, na=True).all():
        raise ValueError("SND primary placement count is not grouped in thousands")
    return pd.to_numeric(ser_text.str.replace(".", "", regex=False), errors="raise").astype(
        "Int64"
    )


@type_checker
def _rename(str_label: str) -> str:
    """Return the UPPER_SNAKE name of a label (``%`` and ``US$`` spelt as the source reads)."""
    return upper_snake(str_label.replace("%", "Percent").replace("US$", "US"))


@type_checker
def _drop_unnamed(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Drop the ``Unnamed: N`` columns a trailing tab creates, refusing one that holds data."""
    bool_unnamed = df_raw.columns.str.startswith("Unnamed:")
    if df_raw.loc[:, bool_unnamed].apply(_clean_text).notna().to_numpy().any():
        raise ValueError("SND primary placement export has data under an unnamed column")
    return df_raw.loc[:, ~bool_unnamed]


@type_checker
def _drop_padding(df_text: pd.DataFrame) -> pd.DataFrame:
    """Drop the rows with no cell beyond the first (padding, not records), logging the count."""
    bool_record = df_text.iloc[:, 1:].notna().any(axis=1)
    int_dropped = int((~bool_record).sum())
    if int_dropped:
        _LOGGER.warning("SND primary placement export: dropped %d padding row(s)", int_dropped)
    return df_text[bool_record].reset_index(drop=True)


@type_checker
def _normalise(
    *, df_raw: pd.DataFrame, dict_parsers: dict[str, Callable[[pd.Series], pd.Series]]
) -> pd.DataFrame:
    """Rename to UPPER_SNAKE, clean the text, drop padding, apply the parsers.

    A trailing tab makes pandas read an ``Unnamed: N`` empty column, dropped once checked
    empty; a row with no cell beyond the first is padding, not a record, dropped and counted
    in a warning so a layout change that empties real rows is visible. The frame is built
    column by column because ``DataFrame.apply`` returns a zero-row frame unchanged, which
    would leave a header-only export with raw text dtypes.
    """
    df_named = _drop_unnamed(df_raw)
    df_text = pd.DataFrame(
        {_rename(str_col): _clean_text(df_named[str_col]) for str_col in df_named.columns}
    )
    df_rows = _drop_padding(df_text)
    return pd.DataFrame(
        {
            str_col: dict_parsers.get(str_col, _identity)(df_rows[str_col])
            for str_col in df_rows.columns
        },
        index=df_rows.index,
    )


@type_checker
def normalise_commission(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Rename and type the placement / commission frame.

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the source's column labels.

    Returns
    -------
    pd.DataFrame
        The registration date as ``date``, percentages and volumes as ``Decimal``, the rest
        as stripped text.

    Raises
    ------
    ValueError
        When a typed cell holds text of another shape (the layout changed).
    """
    return _normalise(
        df_raw=df_raw,
        dict_parsers={
            **dict.fromkeys(TUPLE_COMMISSION_DATE_COLS, _to_date),
            **dict.fromkeys(TUPLE_COMMISSION_DECIMAL_COLS, _to_decimal),
        },
    )


@type_checker
def normalise_destination(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Rename and type the destination-of-placement frame (merged two-row header).

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the joined source labels.

    Returns
    -------
    pd.DataFrame
        Dates as ``date``, the nominal value and subscription price as ``Decimal``, every
        ``QUANTIDADE_*`` column as ``Int64``, the rest as stripped text.

    Raises
    ------
    ValueError
        When a typed cell holds text of another shape (the layout changed).

    Notes
    -----
    ``TAXA_DE_AGIO``, ``TAXA_DE_DESAGIO`` and ``TAXA_DE_BOOKBUILDING`` stay text: the source
    writes an indexer description there (``DI + 0,75%``), not a number.
    """
    list_count_cols = [
        str_col
        for str_col in map(_rename, df_raw.columns)
        if str_col.startswith("QUANTIDADE_") or "_QUANTIDADE_" in str_col
    ]
    return _normalise(
        df_raw=df_raw,
        dict_parsers={
            **dict.fromkeys(TUPLE_DESTINATION_DATE_COLS, _to_date),
            **dict.fromkeys(TUPLE_DESTINATION_DECIMAL_COLS, _to_decimal),
            **dict.fromkeys(list_count_cols, _to_integer),
        },
    )


@type_checker
def normalise_programs(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Rename and type the distribution-programs frame.

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the source's column labels.

    Returns
    -------
    pd.DataFrame
        The total volume as ``Decimal``, the rest as stripped text.

    Raises
    ------
    ValueError
        When a volume cell holds text of another shape (the layout changed).
    """
    return _normalise(
        df_raw=df_raw, dict_parsers=dict.fromkeys(TUPLE_PROGRAMS_DECIMAL_COLS, _to_decimal)
    )
