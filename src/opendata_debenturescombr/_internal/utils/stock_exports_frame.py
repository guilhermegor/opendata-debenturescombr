"""Parsing and typing of the SND stock exports (pure transforms, no I/O).

Both exports are tab-separated latin-1. The header rows and the per-asset data rows end with a
tab; the per-period data rows do not. The per-period one has a one-row header; the per-asset one
has a group row (``Mercado``, ``Tesouraria``, ``Total``, each spanning two columns) over a
``Quantidade`` / ``Volume (R$  Mil)`` row, and carries its asset code and status in the
preamble. Dates are ``dd/mm/yyyy``; quantities and volumes use a decimal comma and become
``Decimal``.
"""

from __future__ import annotations

from datetime import date, datetime
from itertools import accumulate, zip_longest
import re

import pandas as pd

from opendata_debenturescombr._internal.utils.characteristics_frame import (
    _clean_text,
    _to_date,
    _to_decimal,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


_RE_PREAMBLE = re.compile(
    r"^Ativo:[ ]*([^\t\r\n]*?)[ ]*\t+Situa\S+o:[ ]*([^ \t\r\n][^\t\r\n]*)", re.MULTILINE
)


@type_checker
def _period_labels(list_lines: list[str]) -> list[str]:
    """Return the one-row header's labels, without the trailing empty cells."""
    return list_lines[0].rstrip("\t").split("\t")


@type_checker
def _asset_labels(list_lines: list[str]) -> list[str]:
    """Join each sub-label of the second header row to the group label above it.

    Neither row is cut: a column the source adds shows up as an extra label and fails the
    header check instead of being dropped.
    """
    list_sub = list_lines[1].rstrip("\t").split("\t")
    list_group = list_lines[0].rstrip("\t").split("\t")
    list_group += [""] * (len(list_sub) - len(list_group))
    list_filled = accumulate(list_group, lambda str_prev, str_cur: str_cur or str_prev, initial="")
    return [
        f"{str_group} {str_sub}"
        for str_group, str_sub in zip_longest(list(list_filled)[1:], list_sub, fillvalue="")
    ]


_DICT_HEADER_LABELS = {1: _period_labels, 2: _asset_labels}


@type_checker
def _row_cells(str_line: str, *, int_width: int) -> list[str]:
    """Split one data row, refusing one shorter than the header or with data past it."""
    list_cells = str_line.split("\t")
    if len(list_cells) < int_width or any(list_cells[int_width:]):
        raise ValueError(f"SND stock row of unexpected width: {str_line!r}")
    return list_cells[:int_width]


@type_checker
def _text_frame(
    bytes_body: bytes, *, tuple_names: tuple[str, ...], int_header_rows: int
) -> pd.DataFrame:
    """Read the body as text columns named ``tuple_names``, after checking the header says so."""
    list_lines = bytes_body.decode(STR_SND_ENCODING).splitlines()
    list_lines += [""] * (int_header_rows - len(list_lines))
    tuple_found = tuple(
        upper_snake(str_label) for str_label in _DICT_HEADER_LABELS[int_header_rows](list_lines)
    )
    if tuple_found != tuple_names:
        raise ValueError(f"SND stock header changed: {tuple_found}")
    return pd.DataFrame(
        [
            _row_cells(str_line, int_width=len(tuple_names))
            for str_line in list_lines[int_header_rows:]
            if str_line.strip()
        ],
        columns=list(tuple_names),
    )


@type_checker
def _identity(ser_text: pd.Series) -> pd.Series:
    """Return a text column unchanged."""
    return ser_text


_DICT_PARSERS = {"DATA": _to_date, "MOEDA": _identity}


@type_checker
def _typed(df_text: pd.DataFrame) -> pd.DataFrame:
    """Type ``DATA`` as ``date``, ``MOEDA`` as text and every other column as ``Decimal``."""
    return pd.DataFrame(
        {
            str_name: _DICT_PARSERS.get(str_name, _to_decimal)(_clean_text(df_text[str_name]))
            for str_name in df_text.columns
        }
    )


@type_checker
def as_day(dt_bound: date) -> date:
    """Cut a ``datetime`` to its day and return a plain ``date`` as is (``date.max`` is valid)."""
    return dt_bound.date() if isinstance(dt_bound, datetime) else dt_bound


@type_checker
def require_days_within(df_stock: pd.DataFrame, *, dt_start: date, dt_end: date) -> pd.DataFrame:
    """Return ``df_stock`` unchanged, refusing a ``DATA`` day outside ``dt_start``..``dt_end``.

    The source filters by day today (measured 2026-12-22); this catches it if that changes. A
    ``datetime`` bound is cut to its day, since ``DATA`` holds ``date`` and the two do not compare.
    """
    dt_first, dt_last = as_day(dt_start), as_day(dt_end)
    if not df_stock["DATA"].between(dt_first, dt_last).all():
        raise ValueError(f"SND stock export holds a day outside {dt_start}..{dt_end}")
    return df_stock


@type_checker
def normalise_stock_by_period(bytes_body: bytes, *, tuple_names: tuple[str, ...]) -> pd.DataFrame:
    """Type the per-period export (header row onwards).

    Parameters
    ----------
    bytes_body : bytes
        The export from its header row on (preamble stripped).
    tuple_names : tuple of str
        The pinned UPPER_SNAKE header.

    Returns
    -------
    pd.DataFrame
        One row per day: ``DATA`` as ``date``, ``MOEDA`` as text, volumes as ``Decimal``.

    Raises
    ------
    ValueError
        When the header differs from ``tuple_names``, a row has the wrong width or a cell is
        malformed.
    """
    return _typed(_text_frame(bytes_body, tuple_names=tuple_names, int_header_rows=1))


@type_checker
def normalise_stock_by_asset(
    bytes_export: bytes, *, bytes_body: bytes, str_asset: str, tuple_names: tuple[str, ...]
) -> pd.DataFrame:
    """Type the per-asset export and prepend the preamble's ``ATIVO`` and ``SITUACAO``.

    Parameters
    ----------
    bytes_export : bytes
        The whole export, preamble included (the asset code lives there).
    bytes_body : bytes
        The export from its header row on.
    str_asset : str
        The asset the caller asked for; the source answers case-insensitively, so the
        preamble's code is compared ignoring case.
    tuple_names : tuple of str
        The pinned UPPER_SNAKE header.

    Returns
    -------
    pd.DataFrame
        One row per day: ``ATIVO``, ``SITUACAO`` as text, ``DATA`` as ``date``, quantities and
        volumes as ``Decimal``.

    Raises
    ------
    ValueError
        When the header differs from ``tuple_names``, the preamble does not name ``str_asset``
        with a status, a row has the wrong width or a cell is malformed.
    """
    str_preamble = bytes_export[: len(bytes_export) - len(bytes_body)].decode(STR_SND_ENCODING)
    cls_preamble = _RE_PREAMBLE.search(str_preamble)
    if cls_preamble is None or cls_preamble.group(1).upper() != str_asset.upper():
        raise ValueError(f"SND stock-by-asset preamble does not name {str_asset!r} and a status")
    df_typed = _typed(_text_frame(bytes_body, tuple_names=tuple_names, int_header_rows=2))
    return df_typed.assign(ATIVO=cls_preamble.group(1), SITUACAO=cls_preamble.group(2).strip())[
        ["ATIVO", "SITUACAO", *tuple_names]
    ]
