"""Renaming and typing of the raw SND conversions and swaps frame (pure transform, no I/O).

Columns are renamed from the source label to UPPER_SNAKE; the two date labels carry a format
hint (``Inicio (dd/mm/aaaa)``) that is dropped from the name. ``Inicio`` is ``dd/mm/yyyy``;
``Fim`` is that or the literal ``Indeterminada`` (open-ended), which is missing, as are blank
cells and the ``-`` placeholder (``Paridade`` for most rows).
"""

from __future__ import annotations

import pandas as pd

from opendata_debenturescombr._internal.utils.characteristics_frame import (
    _clean_text,
    _to_date,
)
from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


_DICT_LABELS = {"Inicio (dd/mm/aaaa)": "INICIO", "Fim (dd/mm/aaaa)": "FIM"}
STR_OPEN_ENDED = "Indeterminada"


@type_checker
def _column_name(str_label: str) -> str:
    """Return the output name of a raw label (date format hints dropped)."""
    return _DICT_LABELS.get(str_label) or upper_snake(str_label)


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
        When a date cell holds text of another shape (the layout changed).
    """
    df_named = df_raw.loc[:, ~df_raw.columns.str.startswith("Unnamed")]
    df_text = df_named.rename(columns=_column_name).apply(_clean_text)
    df_text["FIM"] = df_text["FIM"].mask(df_text["FIM"] == STR_OPEN_ENDED, pd.NA)
    df_text["INICIO"] = _to_date(df_text["INICIO"])
    df_text["FIM"] = _to_date(df_text["FIM"])
    return df_text
