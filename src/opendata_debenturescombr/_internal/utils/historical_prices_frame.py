"""Renaming and typing of the raw SND historical unit price frame (pure transform, no I/O).

Columns are renamed from the source label to UPPER_SNAKE (``snd_export.upper_snake``). The
export has one trailing empty column (each line ends with a tab); it is dropped. ``Data do PU``
is ``dd/mm/yyyy``; nominal value, interest, premium and unit price use a decimal comma and
become ``Decimal``, never ``float``. Blank cells and the ``-`` placeholder are missing.
"""

from __future__ import annotations

import pandas as pd

from opendata_debenturescombr._internal.config.contracts.historical_prices import (
    CONTRACT_HISTORICAL_PRICES,
)
from opendata_debenturescombr._internal.utils.snd_export import (
    clean_text,
    identity,
    to_date,
    to_decimal,
    upper_snake,
)
from opendata_debenturescombr._internal.utils.typing import type_checker


TUPLE_DATE_COLS = ("DATA_DO_PU",)
TUPLE_DECIMAL_COLS = ("VALOR_NOMINAL", "JUROS", "PREMIO", "PRECO_UNITARIO")
_DICT_PARSERS = {
    **dict.fromkeys(TUPLE_DATE_COLS, to_date),
    **dict.fromkeys(TUPLE_DECIMAL_COLS, to_decimal),
}


@type_checker
def normalise_historical_prices(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Rename the export to UPPER_SNAKE and type its date and prices.

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the source's column labels.

    Returns
    -------
    pd.DataFrame
        One row per debenture and day: ``DATA_DO_PU`` as ``date``, the four price columns as
        ``Decimal``, every other column as stripped text; missing cells are ``NA``. The frame
        is built column by column because ``DataFrame.apply`` returns a zero-row frame
        unchanged, which would leave an empty period with raw text dtypes.

    Raises
    ------
    ValueError
        When a date or price cell holds text of another shape (the layout changed).
    """
    df_text = (
        df_raw[list(CONTRACT_HISTORICAL_PRICES.tuple_required)]
        .rename(columns=upper_snake)
        .apply(clean_text)
    )
    return pd.DataFrame(
        {
            str_col: _DICT_PARSERS.get(str(str_col), identity)(df_text[str_col])
            for str_col in df_text.columns
        },
        index=df_text.index,
    )
