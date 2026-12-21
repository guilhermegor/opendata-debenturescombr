"""Renaming and typing of the raw SND debenture register frame (pure transform, no I/O).

Every column is renamed from the source label to UPPER_SNAKE (``snd_export.upper_snake``).
The header repeats ``Unidade Monetaria``; pandas reads the second one as
``Unidade Monetaria.1``, and each is named after the nominal value it precedes. Dates are
``dd/mm/yyyy``, counts are zero-padded integers, rates and nominal values use a decimal comma
(parsed to ``Decimal``, never ``float``). Blank cells and the ``-`` placeholder are missing.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, InvalidOperation

import pandas as pd

from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


_DICT_REPEATED_LABELS = {
    "Unidade Monetaria": "UNIDADE_MONETARIA_VALOR_NOMINAL_NA_EMISSAO",
    "Unidade Monetaria.1": "UNIDADE_MONETARIA_VALOR_NOMINAL_ATUAL",
}
_SET_MISSING = frozenset({"", "-"})
TUPLE_DATE_COLS = (
    "DATA_DE_REGISTRO_CVM_DA_EMISSAO",
    "DATA_DE_REGISTRO_CVM_DO_PROGRAMA",
    "DATA_DE_EMISSAO",
    "DATA_DE_VENCIMENTO",
    "DATA_DE_SAIDA_NOVO_VENCIMENTO",
    "DATA_DO_INICIO_DA_RENTABILIDADE",
    "DATA_DO_INICIO_DA_DISTRIBUICAO",
    "DATA_DA_PROXIMA_REPACTUACAO",
    "DATA_DO_ATO_1",
    "DATA_DO_ATO_2",
    "DATA_ULT_VNA",
    "AMORTIZACAO_CARENCIA",
    "JUROS_CRITERIO_NOVO_CARENCIA",
    "PREMIO_CRITERIO_NOVO_CARENCIA",
    "PARTICIPACAO_CARENCIA",
)
TUPLE_INTEGER_COLS = (
    "QUANTIDADE_EMITIDA",
    "QUANTIDADE_EM_MERCADO",
    "QUANTIDADE_EM_TESOURARIA",
    "QUANTIDADE_RESGATADA",
    "QUANTIDADE_CANCELADA",
    "QUANTIDADE_CONVERTIDA_NO_SND",
    "QUANTIDADE_CONVERTIDA_FORA_DO_SND",
    "QUANTIDADE_PERMUTADA_NO_SND",
    "QUANTIDADE_PERMUTADA_FORA_DO_SND",
    "DIA_DE_REFERENCIA_PARA_INDICE_DE_PRECOS",
    "AMORTIZACAO_CADA",
    "JUROS_CRITERIO_NOVO_CADA",
    "PREMIO_CRITERIO_NOVO_CADA",
    "PARTICIPACAO_CADA",
)
TUPLE_DECIMAL_COLS = (
    "VALOR_NOMINAL_NA_EMISSAO",
    "VALOR_NOMINAL_ATUAL",
    "PERCENTUAL_MULTIPLICADOR_RENTABILIDADE",
    "LIMITE_DA_TJLP",
    "AMORTIZACAO_TAXA",
    "JUROS_CRITERIO_NOVO_TAXA",
    "PREMIO_CRITERIO_NOVO_TAXA",
    "PARTICIPACAO_TAXA",
)


@type_checker
def column_name(str_label: str) -> str:
    """Return the output name of a raw column label (the repeated pair named explicitly).

    Parameters
    ----------
    str_label : str
        The label as pandas read it (stripped; ``.1`` marks a repeated label).

    Returns
    -------
    str
        The UPPER_SNAKE column name.
    """
    return _DICT_REPEATED_LABELS.get(str_label) or upper_snake(str_label)


@type_checker
def _clean_text(ser_raw: pd.Series) -> pd.Series:
    """Strip every cell and turn blanks and the ``-`` placeholder into missing values."""
    ser_stripped = ser_raw.astype("string").str.strip()
    return ser_stripped.mask(ser_stripped.isin(_SET_MISSING) | ser_stripped.isna(), pd.NA)


@type_checker
def _to_date(ser_text: pd.Series) -> pd.Series:
    """Parse ``dd/mm/yyyy`` text to ``date`` (missing stays missing; any other text raises)."""
    return pd.to_datetime(ser_text, format="%d/%m/%Y", errors="raise").dt.date


@type_checker
def _to_integer(ser_text: pd.Series) -> pd.Series:
    """Parse zero-padded digits to nullable ``Int64`` (any other text raises).

    The source pads a negative count before its sign (``000000-75000``).
    """
    ser_unpadded = ser_text.str.replace(r"^0+(?=-)", "", regex=True)
    return pd.to_numeric(ser_unpadded, errors="raise").astype("Int64")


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


_DICT_PARSERS: dict[str, Callable[[pd.Series], pd.Series]] = {
    **dict.fromkeys(TUPLE_DATE_COLS, _to_date),
    **dict.fromkeys(TUPLE_INTEGER_COLS, _to_integer),
    **dict.fromkeys(TUPLE_DECIMAL_COLS, _to_decimal),
}


@type_checker
def normalise_characteristics(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Rename the register to UPPER_SNAKE and type its dates, counts and rates.

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the source's column labels.

    Returns
    -------
    pd.DataFrame
        The renamed frame: dates as ``date``, counts as ``Int64``, rates and nominal values
        as ``Decimal``, every other column as stripped text; missing cells are ``NA``.

    Raises
    ------
    ValueError
        When a date, count or rate cell holds text of another shape (the layout changed).
    """
    df_text = df_raw.rename(columns=column_name).apply(_clean_text)
    return df_text.apply(lambda ser_col: _DICT_PARSERS.get(str(ser_col.name), _identity)(ser_col))


@type_checker
def _identity(ser_text: pd.Series) -> pd.Series:
    """Return a text column unchanged."""
    return ser_text
