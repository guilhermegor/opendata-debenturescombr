"""Renaming and typing of the raw SND conversions and swaps frame (pure transform, no I/O).

Columns are renamed from the source label to UPPER_SNAKE; the two date labels carry a format
hint (``Inicio (dd/mm/aaaa)``) that is dropped from the name. ``Inicio`` is ``dd/mm/yyyy``;
``Fim`` is that or the literal ``Indeterminada`` / ``Indeterminado`` in any letter case
(open-ended), which is missing, as are blank
cells and the ``-`` placeholder (any column; ``Classe`` in the live export).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import pandas as pd

from opendata_debenturescombr._internal.config.contracts.conversions_swaps import (
    CONTRACT_CONVERSIONS_SWAPS,
)
from opendata_debenturescombr._internal.utils.characteristics_frame import (
    _clean_text,
    _to_date,
)
from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


_DICT_LABELS = {"Inicio (dd/mm/aaaa)": "INICIO", "Fim (dd/mm/aaaa)": "FIM"}
SET_OPEN_ENDED = frozenset({"indeterminada", "indeterminado"})
_INT_WIDTH = len(CONTRACT_CONVERSIONS_SWAPS.tuple_required)


@contextmanager
@type_checker
def wrap_parser_error() -> Iterator[None]:
    """Turn pandas' ``ParserError`` raised inside the block into an SND-context ``ValueError``.

    Yields
    ------
    None
        Control to the block that parses the export body.

    Raises
    ------
    ValueError
        When pandas cannot parse the body (a later row wider than the header); the pandas
        ``ParserError`` is the ``__cause__``.
    """
    try:
        yield
    except pd.errors.ParserError as err:
        raise ValueError(
            f"SND conversions and swaps export could not be parsed "
            f"(line numbers count from the header row): {err}"
        ) from err


@type_checker
def _column_name(str_label: str) -> str:
    """Return the output name of a raw label (date format hints dropped)."""
    return _DICT_LABELS.get(str_label) or upper_snake(str_label)


@type_checker
def _has_stray_data(list_cells: list[str]) -> bool:
    """Return whether a row holds data past the last pinned column."""
    return any(str_cell.strip() for str_cell in list_cells[_INT_WIDTH:])


@type_checker
def _is_misshapen(str_line: str, *, int_header_cells: int) -> bool:
    """Return whether a row is shorter or wider than the header, or holds stray data."""
    list_cells = str_line.split("\t")
    if not _INT_WIDTH <= len(list_cells) <= int_header_cells:
        return True
    return _has_stray_data(list_cells)


@type_checker
def require_row_width(bytes_body: bytes, *, str_encoding: str) -> None:
    """Refuse a data row of the wrong width (pandas would pad it, shift it or drop a cell).

    Cells are split on raw tabs, matching the reader's ``csv.QUOTE_NONE``. A row may be as wide
    as the header line (which carries a trailing tab in the live export) but no wider, so a
    trailing tab moved from the header into the rows is caught; blank padding after the last
    column is ignored.

    Parameters
    ----------
    bytes_body : bytes
        The export from its header row to its last data row.
    str_encoding : str
        The export's encoding.

    Returns
    -------
    None

    Raises
    ------
    ValueError
        When a data row has fewer cells than the pinned columns, more cells than the header
        line, or data past its last pinned column. Empty lines are skipped; a line of spaces only
        is a one-cell row and fails here on purpose (the source never emits one), while a tab-only
        line of acceptable width passes and is
        rejected for its missing asset code by :func:`require_asset_code`.
    """
    list_lines = [bytes_line.decode(str_encoding) for bytes_line in bytes_body.splitlines()]
    int_header_cells = len(list_lines[0].split("\t"))
    if any(
        _is_misshapen(str_line, int_header_cells=int_header_cells)
        for str_line in list_lines[1:]
        if str_line
    ):
        raise ValueError("SND conversions and swaps row of unexpected width")


@type_checker
def require_asset_code(series_code: pd.Series) -> None:
    """Refuse a row whose asset code is missing after cleaning (blank, spaces or ``-``).

    Parameters
    ----------
    series_code : pd.Series
        The cleaned ``CODIGO_DO_ATIVO`` column.

    Returns
    -------
    None

    Raises
    ------
    ValueError
        When any code is missing.
    """
    if series_code.isna().any():
        raise ValueError("SND conversions and swaps row without an asset code")


@type_checker
def require_unquoted_text(df_text: pd.DataFrame) -> None:
    """Refuse a text cell holding ``"`` (a quoted data cell keeps its quotes).

    The live export carries no quote in any column (measured 2026-12-24: six rows, one
    issuer, zero ``"`` bytes), so the rule covers every column, not only the asset code.

    Parameters
    ----------
    df_text : pd.DataFrame
        The cleaned text frame, before the date columns are typed.

    Returns
    -------
    None

    Raises
    ------
    ValueError
        When any cell contains a double quote.
    """
    list_quoted = [
        str_col
        for str_col in df_text
        if df_text[str_col].str.contains('"', regex=False, na=False).any()
    ]
    if list_quoted:
        raise ValueError(f"SND conversions and swaps cell with a quote in column {list_quoted[0]}")


@type_checker
def normalise_conversions_swaps(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Rename the frame to UPPER_SNAKE and type its two dates.

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the source's column labels.

    Returns
    -------
    pd.DataFrame
        ``INICIO`` and ``FIM`` as ``date`` (``FIM`` missing when ``Indeterminada``), every
        other column as stripped text; blank and ``-`` cells are ``NA``. Unnamed trailing
        columns (the header's trailing tab) are dropped.

    Raises
    ------
    ValueError
        When the header carries a column the contract does not pin, a row has no asset code
        (blank, spaces only or the ``-`` placeholder), any text cell holds ``"``, or a date cell
        holds text of another shape (the layout changed).
    """
    df_named = df_raw.loc[:, ~df_raw.columns.str.startswith("Unnamed")]
    if tuple(df_named.columns) != CONTRACT_CONVERSIONS_SWAPS.tuple_required:
        raise ValueError(f"SND conversions and swaps header differs: {list(df_named.columns)}")
    df_text = pd.DataFrame(
        {_column_name(str_col): _clean_text(df_named[str_col]) for str_col in df_named.columns}
    )
    require_asset_code(df_text["CODIGO_DO_ATIVO"])
    require_unquoted_text(df_text)
    df_text["FIM"] = df_text["FIM"].mask(df_text["FIM"].str.lower().isin(SET_OPEN_ENDED), pd.NA)
    df_text["INICIO"] = _to_date(df_text["INICIO"])
    df_text["FIM"] = _to_date(df_text["FIM"])
    return df_text
