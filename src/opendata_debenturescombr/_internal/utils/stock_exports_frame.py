"""Parsing and typing of the SND stock exports (pure transforms, no I/O).

Both exports are tab-separated latin-1 with a trailing tab on every row. The per-period one has
a one-row header; the per-asset one has a group row (``Mercado``, ``Tesouraria``, ``Total``,
each spanning two columns) over a ``Quantidade`` / ``Volume (R$  Mil)`` row, and carries its
asset code and status in the preamble. Dates are ``dd/mm/yyyy``; quantities and volumes use a
decimal comma and become ``Decimal``.
"""

from __future__ import annotations

from itertools import accumulate
import re

import pandas as pd

from opendata_debenturescombr._internal.utils.characteristics_frame import (
    _clean_text,
    _to_date,
    _to_decimal,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


_RE_ASSET = re.compile(r"Ativo:\s*(\S+)")
_RE_STATUS = re.compile(r"Situa\S+o:\s*([^\t\r\n]+)")


@type_checker
def _period_labels(list_lines: list[str], *, int_width: int) -> list[str]:
    """Return the one-row header's labels, cut to the contract width (drops the trailing tab)."""
    return list_lines[0].split("\t")[:int_width]


@type_checker
def _asset_labels(list_lines: list[str], *, int_width: int) -> list[str]:
    """Join each sub-label of the second header row to the group label above it."""
    list_group = list_lines[0].split("\t")
    list_group += [""] * (int_width - len(list_group))
    list_sub = list_lines[1].split("\t")[:int_width]
    list_filled = accumulate(list_group, lambda str_prev, str_cur: str_cur or str_prev, initial="")
    return [
        f"{str_group} {str_sub}"
        for str_group, str_sub in zip(list(list_filled)[1:], list_sub, strict=True)
    ]


_DICT_HEADER_LABELS = {1: _period_labels, 2: _asset_labels}


@type_checker
def _text_frame(
    bytes_body: bytes, *, tuple_names: tuple[str, ...], int_header_rows: int
) -> pd.DataFrame:
    """Read the body as text columns named ``tuple_names``, after checking the header says so."""
    list_lines = bytes_body.decode(STR_SND_ENCODING).splitlines()
    list_labels = _DICT_HEADER_LABELS[int_header_rows](list_lines, int_width=len(tuple_names))
    tuple_found = tuple(upper_snake(str_label) for str_label in list_labels)
    if tuple_found != tuple_names:
        raise ValueError(f"SND stock header changed: {tuple_found}")
    return pd.DataFrame(
        [str_line.split("\t")[: len(tuple_names)] for str_line in list_lines[int_header_rows:]],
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
    df_clean = df_text.apply(_clean_text)
    return df_clean.apply(lambda ser: _DICT_PARSERS.get(str(ser.name), _to_decimal)(ser))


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
        When the header differs from ``tuple_names`` or a cell is malformed.
    """
    return _typed(_text_frame(bytes_body, tuple_names=tuple_names, int_header_rows=1))


@type_checker
def normalise_stock_by_asset(
    bytes_export: bytes, *, bytes_body: bytes, tuple_names: tuple[str, ...]
) -> pd.DataFrame:
    """Type the per-asset export and prepend the preamble's ``ATIVO`` and ``SITUACAO``.

    Parameters
    ----------
    bytes_export : bytes
        The whole export, preamble included (the asset code lives there).
    bytes_body : bytes
        The export from its header row on.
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
        When the header differs from ``tuple_names``, the preamble has no asset or a cell is
        malformed.
    """
    str_preamble = bytes_export.decode(STR_SND_ENCODING)
    cls_asset = _RE_ASSET.search(str_preamble)
    cls_status = _RE_STATUS.search(str_preamble)
    if cls_asset is None or cls_status is None:
        raise ValueError("SND stock-by-asset export without an Ativo/Situacao preamble line")
    df_typed = _typed(_text_frame(bytes_body, tuple_names=tuple_names, int_header_rows=2))
    return df_typed.assign(ATIVO=cls_asset.group(1), SITUACAO=cls_status.group(1).strip())[
        ["ATIVO", "SITUACAO", *tuple_names]
    ]
