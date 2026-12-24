"""Renaming and typing of the raw SND average-term frame (pure transform, no I/O).

Every column is renamed from the source label to UPPER_SNAKE (``snd_export.upper_snake``).
Dates are ``dd/mm/yyyy``; the two term columns are years with a decimal comma (``Decimal``,
never ``float``). Blank cells and the ``-`` placeholder are missing; so is the text
``Indeterminada`` (a perpetual debenture has no maturity), but only in
``DATA_DE_VENCIMENTO``: in any other date column it is a layout change and raises.

That strictness is a measured decision. A live scan on 2026-12-23 of the three exports
(``Op_exc`` Nada, True and False) found ``Indeterminada`` only in ``DATA_DE_VENCIMENTO`` (the same
41 assets, all excluded, in the Nada and True exports), never in ``DATA_DE_REGISTRO_CVM``,
``DATA_DE_EMISSAO`` or ``DATA_DA_1A_REPACTUACAO``.
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from opendata_debenturescombr._internal.utils.characteristics_frame import (
    _clean_text,  # noqa: PLC2701 -- one typing rule for every SND export
    _to_date,  # noqa: PLC2701
    _to_decimal,  # noqa: PLC2701
)
from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


STR_PERPETUAL = "Indeterminada"
TUPLE_AVERAGE_TERM_STRICT_DATE_COLS = (
    "DATA_DE_REGISTRO_CVM",
    "DATA_DE_EMISSAO",
    "DATA_DA_1A_REPACTUACAO",
)
STR_MATURITY_COL = "DATA_DE_VENCIMENTO"
TUPLE_AVERAGE_TERM_DECIMAL_COLS = (
    "PRAZO_EM_ANOS_DE_VENCIMENTO",
    "PRAZO_EM_ANOS_DE_REPACTUACAO",
)


@type_checker
def normalise_average_term(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Rename the export to UPPER_SNAKE and type its dates and terms.

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the source's column labels.

    Returns
    -------
    pd.DataFrame
        Dates as ``date``, terms in years as ``Decimal``, every other column as stripped
        text; missing cells are ``NA``. Built column by column because ``DataFrame.apply``
        returns a zero-row frame unchanged, which would leave a header-only export as raw text.

    Raises
    ------
    ValueError
        When a date or term cell holds text of another shape (the layout changed).
    """
    df_named = df_raw.rename(columns=upper_snake)
    return pd.DataFrame(
        {
            str_col: _DICT_PARSERS.get(str(str_col), _keep)(_clean_text(df_named[str_col]))
            for str_col in df_named.columns
        },
        index=df_named.index,
    )


@type_checker
def _keep(ser_text: pd.Series) -> pd.Series:
    """Return a text column unchanged."""
    return ser_text


@type_checker
def _to_term_date(ser_text: pd.Series) -> pd.Series:
    """Parse ``dd/mm/yyyy`` text to ``date``; ``Indeterminada`` (perpetual) is missing."""
    return _to_date(ser_text.mask(ser_text == STR_PERPETUAL, pd.NA))


_DICT_PARSERS: dict[str, Callable[[pd.Series], pd.Series]] = {
    **dict.fromkeys(TUPLE_AVERAGE_TERM_STRICT_DATE_COLS, _to_date),
    STR_MATURITY_COL: _to_term_date,
    **dict.fromkeys(TUPLE_AVERAGE_TERM_DECIMAL_COLS, _to_decimal),
}
