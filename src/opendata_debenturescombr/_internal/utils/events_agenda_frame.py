"""Renaming and typing of the raw SND events-agenda frame (pure transform, no I/O).

Every column is renamed from the source label to UPPER_SNAKE (``snd_export.upper_snake``).
Dates are ``dd/mm/yyyy`` and the rate uses a decimal comma (parsed to ``Decimal``, never
``float``). Blank cells and a lone ``-`` are missing; the source's ``--`` (no indexer in
``TIPO``) is kept as written, like every other source value. A header-only export keeps its
typed columns because the frame is built column by column.
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from opendata_debenturescombr._internal.utils.characteristics_frame import (
    _clean_text,
    _identity,
    _to_date,
    _to_decimal,
)
from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


_DICT_PARSERS: dict[str, Callable[[pd.Series], pd.Series]] = {
    "DATA_DO_EVENTO": _to_date,
    "DATA_DO_PAGAMENTO": _to_date,
    "TAXA_PERCENTUAL": _to_decimal,
}


@type_checker
def normalise_events_agenda(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Rename the agenda to UPPER_SNAKE and type its dates and rate.

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the source's column labels.

    Returns
    -------
    pd.DataFrame
        The renamed frame: dates as ``date``, the rate as ``Decimal``, every other column as
        stripped text; missing cells are ``NA``.

    Raises
    ------
    ValueError
        When a date or rate cell holds text of another shape (the layout changed).
    """
    df_text = df_raw.rename(columns=upper_snake).apply(_clean_text)
    return pd.DataFrame(
        {
            str_col: _DICT_PARSERS.get(str(str_col), _identity)(df_text[str_col])
            for str_col in df_text.columns
        },
        index=df_text.index,
    )
