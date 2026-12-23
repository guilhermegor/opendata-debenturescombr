"""Renaming and typing of the raw SND debenture register frame (pure transform, no I/O).

Every column is renamed from the source label to UPPER_SNAKE (``snd_export.upper_snake``).
The header repeats ``Unidade Monetaria``; pandas reads the second one as
``Unidade Monetaria.1``, and each is named after the nominal value it precedes. Dates are
``dd/mm/yyyy``, counts are zero-padded integers, rates and nominal values use a decimal comma
(parsed to ``Decimal``, never ``float``). Blank cells and the ``-`` placeholder are missing.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
import re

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
    "LIMITE_DA_TJLP",
    "JUROS_CRITERIO_NOVO_TAXA",
    "PREMIO_CRITERIO_NOVO_TAXA",
    "PARTICIPACAO_TAXA",
)
TUPLE_DOT_DECIMAL_COLS = ("PERCENTUAL_MULTIPLICADOR_RENTABILIDADE", "AMORTIZACAO_TAXA")
_RE_COMMA_DECIMAL = re.compile(r"-?([1-9]\d{0,2}(\.\d{3})+|\d+)(,\d+)?")
_RE_DOT_DECIMAL = re.compile(r"-?\d+(\.\d+)?")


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
    """Parse one decimal-comma cell (``3,5``, ``1.234,56``); any other shape raises.

    The shape is checked before the grouping dots are dropped, so ``3.5`` or ``0.035`` is
    refused instead of becoming ``35``.
    """
    if not _RE_COMMA_DECIMAL.fullmatch(str_value):
        raise ValueError(f"malformed decimal-comma cell: {str_value!r}")
    return Decimal(str_value.replace(".", "").replace(",", "."))


@type_checker
def _dot_decimal_or_raise(str_value: str) -> Decimal:
    """Parse one decimal-point cell (``100.5``); any other shape raises."""
    if not _RE_DOT_DECIMAL.fullmatch(str_value):
        raise ValueError(f"malformed decimal-point cell: {str_value!r}")
    return Decimal(str_value)


@type_checker
def _to_decimal(ser_text: pd.Series) -> pd.Series:
    """Parse decimal-comma text (``1.234,56``) to ``Decimal``; missing becomes ``None``."""
    return ser_text.map(_decimal_or_raise, na_action="ignore").astype("object")


@type_checker
def _to_dot_decimal(ser_text: pd.Series) -> pd.Series:
    """Parse decimal-point text (``100.5``) to ``Decimal``; missing becomes ``None``."""
    return ser_text.map(_dot_decimal_or_raise, na_action="ignore").astype("object")


_DICT_PARSERS: dict[str, Callable[[pd.Series], pd.Series]] = {
    **dict.fromkeys(TUPLE_DATE_COLS, _to_date),
    **dict.fromkeys(TUPLE_INTEGER_COLS, _to_integer),
    **dict.fromkeys(TUPLE_DECIMAL_COLS, _to_decimal),
    **dict.fromkeys(TUPLE_DOT_DECIMAL_COLS, _to_dot_decimal),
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
    df_named = df_raw.rename(columns=column_name)
    _check_unique_names(df_named.columns)
    df_text = df_named.apply(_clean_text)
    return df_text.apply(lambda ser_col: _DICT_PARSERS.get(str(ser_col.name), _identity)(ser_col))


@type_checker
def _check_unique_names(idx_columns: pd.Index) -> None:
    """Raise when two source labels normalise to one name (``Empresa`` and ``EMPRESA``)."""
    list_repeated = sorted({str(c) for c in idx_columns[idx_columns.duplicated()]})
    if list_repeated:
        raise ValueError(f"SND labels collide after normalisation: {list_repeated}")


@type_checker
def _identity(ser_text: pd.Series) -> pd.Series:
    """Return a text column unchanged."""
    return ser_text


@type_checker
def normalise_typed(
    df_raw: pd.DataFrame,
    *,
    tuple_date_cols: tuple[str, ...] = (),
    tuple_decimal_cols: tuple[str, ...] = (),
) -> pd.DataFrame:
    """Rename an SND export to UPPER_SNAKE and type the named date and decimal columns.

    The same cleaning as :func:`normalise_characteristics`, for exports that carry no counts.

    Parameters
    ----------
    df_raw : pd.DataFrame
        The contract-validated text frame with the source's column labels.
    tuple_date_cols : tuple of str, optional
        Output names of the ``dd/mm/yyyy`` columns.
    tuple_decimal_cols : tuple of str, optional
        Output names of the decimal-comma columns.

    Returns
    -------
    pd.DataFrame
        The renamed frame; every other column stays stripped text, missing cells are ``NA``.

    Raises
    ------
    ValueError
        When a date or decimal cell holds text of another shape (the layout changed).
    """
    df_text = df_raw.rename(columns=column_name).apply(_clean_text)
    dict_parsers = {
        **dict.fromkeys(tuple_date_cols, _to_date),
        **dict.fromkeys(tuple_decimal_cols, _to_decimal),
    }
    return df_text.assign(
        **{str_col: fn(df_text[str_col]) for str_col, fn in dict_parsers.items()}
    )
