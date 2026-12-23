"""Renaming and typing of the raw SND conversions and swaps frame (pure transform, no I/O).

Columns are renamed from the source label to UPPER_SNAKE; the two date labels carry a format
hint (``Inicio (dd/mm/aaaa)``) that is dropped from the name. ``Inicio`` is ``dd/mm/yyyy``;
``Fim`` is that or the literal ``Indeterminada`` (open-ended), which is missing, as are blank
cells and the ``-`` placeholder (any column; ``Classe`` in the live export).
"""

from __future__ import annotations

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
STR_OPEN_ENDED = "Indeterminada"
_INT_WIDTH = len(CONTRACT_CONVERSIONS_SWAPS.tuple_required)


@type_checker
def _column_name(str_label: str) -> str:
    """Return the output name of a raw label (date format hints dropped)."""
    return _DICT_LABELS.get(str_label) or upper_snake(str_label)


@type_checker
def _is_misshapen(str_line: str) -> bool:
    """Return whether a row is shorter than the header or holds data past its last column."""
    list_cells = str_line.split("\t")
    return len(list_cells) < _INT_WIDTH or any(list_cells[_INT_WIDTH:])


@type_checker
def require_row_width(bytes_body: bytes, *, str_encoding: str) -> None:
    """Refuse a data row of the wrong width (pandas would pad it or drop the extra cell).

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
        When a non-blank data row has fewer cells than the header or data past its last column.
    """
    list_lines = [bytes_line.decode(str_encoding) for bytes_line in bytes_body.splitlines()[1:]]
    if any(_is_misshapen(str_line) for str_line in list_lines if str_line.strip()):
        raise ValueError("SND conversions and swaps row of unexpected width")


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
        When the header carries a column the contract does not pin, or a date cell holds text
        of another shape (the layout changed).
    """
    df_named = df_raw.loc[:, ~df_raw.columns.str.startswith("Unnamed")]
    if tuple(df_named.columns) != CONTRACT_CONVERSIONS_SWAPS.tuple_required:
        raise ValueError(f"SND conversions and swaps header differs: {list(df_named.columns)}")
    df_text = pd.DataFrame(
        {_column_name(str_col): _clean_text(df_named[str_col]) for str_col in df_named.columns}
    )
    df_text["FIM"] = df_text["FIM"].mask(df_text["FIM"] == STR_OPEN_ENDED, pd.NA)
    df_text["INICIO"] = _to_date(df_text["INICIO"])
    df_text["FIM"] = _to_date(df_text["FIM"])
    return df_text
