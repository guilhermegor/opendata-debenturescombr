"""Shared shape of the debentures.com.br (SND) tab-separated exports (pure functions, no I/O).

Every ``*_e.asp`` export of the site is latin-1 text that opens with a free-text preamble (a
notice, the report title, the generation time, blank lines) before the header row, so a plain
CSV read would take the notice for the header. Column names follow the source's own Portuguese
labels, in UPPER_SNAKE without accents — the opendata-* rule: never translate or invent a name.
"""

from __future__ import annotations

import re
import unicodedata

from opendata_debenturescombr._internal.utils.typing import type_checker


STR_SND_ENCODING = "latin-1"
_RE_NON_ALNUM: re.Pattern[str] = re.compile(r"[^0-9A-Za-z]+")


@type_checker
def strip_preamble(bytes_raw: bytes, *, str_first_label: str) -> bytes:
    """Drop every line before the header row of an SND export.

    Parameters
    ----------
    bytes_raw : bytes
        The downloaded export, as served (latin-1, CRLF).
    str_first_label : str
        The label of the export's first column (e.g. ``"Codigo do Ativo"``); the header is the
        first line that starts with it.

    Returns
    -------
    bytes
        The header line and every line after it, bytes untouched.

    Raises
    ------
    ValueError
        When no line starts with ``str_first_label``: the layout changed and the read must not
        guess.
    """
    bytes_label = str_first_label.encode(STR_SND_ENCODING)
    list_lines = bytes_raw.splitlines(keepends=True)
    int_header = next(
        (i for i, bytes_line in enumerate(list_lines) if bytes_line.startswith(bytes_label)),
        None,
    )
    if int_header is None:
        raise ValueError(f"SND export without a header row starting with {str_first_label!r}")
    return b"".join(list_lines[int_header:])


@type_checker
def strip_footer(bytes_body: bytes, *, str_footer_label: str) -> bytes:
    """Drop the legend line some SND exports append after the data rows.

    Parameters
    ----------
    bytes_body : bytes
        The export from its header row on.
    str_footer_label : str
        The text the legend line starts with (e.g. ``"NOTAS:"``).

    Returns
    -------
    bytes
        Everything before the first line starting with ``str_footer_label``; the input
        unchanged when no line does.
    """
    bytes_label = str_footer_label.encode(STR_SND_ENCODING)
    list_lines = bytes_body.splitlines(keepends=True)
    int_footer = next(
        (i for i, bytes_line in enumerate(list_lines) if bytes_line.startswith(bytes_label)),
        len(list_lines),
    )
    return b"".join(list_lines[:int_footer])


@type_checker
def upper_snake(str_label: str) -> str:
    """Return a source label in UPPER_SNAKE without accents.

    ``"Data Ult. VNA"`` becomes ``DATA_ULT_VNA``, ``"Amortizacao - Taxa"`` becomes
    ``AMORTIZACAO_TAXA`` and ``"Data do Ato (1)"`` becomes ``DATA_DO_ATO_1``.

    Parameters
    ----------
    str_label : str
        The column label as the source writes it.

    Returns
    -------
    str
        The column name.
    """
    str_ascii = (
        unicodedata.normalize("NFKD", str_label.strip()).encode("ascii", "ignore").decode("ascii")
    )
    return _RE_NON_ALNUM.sub("_", str_ascii).strip("_").upper()
