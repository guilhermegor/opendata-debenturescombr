"""Body cleaning and typing for the SND register-exit exports (pure functions, no I/O).

Both exports end their data with noise that is not a row: the early-maturities export closes
with a ``Total`` line, and an empty excluded-registrations range answers with a one-line notice
under the header. Both are dropped so an empty result reads as an empty frame.
"""

from __future__ import annotations

from collections.abc import Callable

from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING
from opendata_debenturescombr._internal.utils.typing import type_checker


TUPLE_EARLY_DATE_COLS = ("DATA_DA_DECLARACOES", "DATA_EMISSAO")
TUPLE_EARLY_DECIMAL_COLS = ("VOLUME_EMITIDO", "ESTOQUE_EM_R")
TUPLE_EXCLUDED_DATE_COLS = ("DATA_DE_SAIDA",)
_TUPLE_NOISE_PREFIXES = (
    "Total\t".encode(STR_SND_ENCODING),
    "Não existe".encode(STR_SND_ENCODING),
)


@type_checker
def drop_noise_lines(bytes_body: bytes) -> bytes:
    """Remove the ``Total`` line and the "no results" notice from an export body.

    Parameters
    ----------
    bytes_body : bytes
        The export from its header row on.

    Returns
    -------
    bytes
        The same bytes without the noise lines.
    """
    return b"".join(
        bytes_line
        for bytes_line in bytes_body.splitlines(keepends=True)
        if not bytes_line.startswith(_TUPLE_NOISE_PREFIXES)
    )


@type_checker
def require_closing_line(bytes_body: bytes) -> None:
    """Refuse an export whose last line is not the ``Total`` line or the "no results" notice.

    The early-maturities export always closes with ``Total``, so a download cut at a row
    boundary lacks it.

    Parameters
    ----------
    bytes_body : bytes
        The export from its header row on, before the noise lines are dropped.

    Raises
    ------
    ValueError
        If the last non-blank line is neither of the two closing lines.
    """
    bytes_last = bytes_body.rstrip().rsplit(b"\n", 1)[-1]
    if not bytes_last.startswith(_TUPLE_NOISE_PREFIXES):
        raise ValueError("Export has no closing Total line: the download was probably cut short")


@type_checker
def require_trailing_crlf(bytes_body: bytes) -> None:
    r"""Refuse an excluded-registrations export that does not end with CRLF.

    The export has no closing line, but every live range measured on 2026-12-24 (2019-01,
    2020, 2022 H1, 2024-2025, 2000-2026 and the empty-range notice) ends with ``\r\n``, so a
    download cut inside a row lacks it.

    Parameters
    ----------
    bytes_body : bytes
        The export from its header row on, before the noise lines are dropped.

    Raises
    ------
    ValueError
        If the body does not end with ``\r\n``.
    """
    if not bytes_body.endswith(b"\r\n"):
        raise ValueError("Export does not end with CRLF: the download was probably cut short")


@type_checker
def _non_blank_lines(bytes_body: bytes) -> list[tuple[int, bytes]]:
    """Return ``(line number, line)`` for every line holding anything but spaces."""
    return [
        (int_line, bytes_line)
        for int_line, bytes_line in enumerate(bytes_body.splitlines(), start=1)
        if bytes_line.strip(b" ")
    ]


@type_checker
def _first_line(
    list_lines: list[tuple[int, bytes]], *, fn_is_bad: Callable[[bytes], bool]
) -> tuple[int, bytes] | None:
    """Return the first numbered line the predicate flags, or None."""
    return next((tuple_line for tuple_line in list_lines if fn_is_bad(tuple_line[1])), None)


@type_checker
def _require_same_width(list_lines: list[tuple[int, bytes]]) -> None:
    """Refuse the first line whose tab count differs from the header's, naming both."""
    int_header = list_lines[0][1].count(b"\t")
    tuple_bad = _first_line(
        list_lines, fn_is_bad=lambda bytes_line: bytes_line.count(b"\t") != int_header
    )
    if tuple_bad is not None:
        int_tabs = tuple_bad[1].count(b"\t")
        raise ValueError(f"Line {tuple_bad[0]} has {int_tabs} tabs, the header has {int_header}")


@type_checker
def _require_some_cell(list_lines: list[tuple[int, bytes]]) -> None:
    """Refuse the first line made only of tabs: it would read as a row of missing values."""
    tuple_bad = _first_line(list_lines, fn_is_bad=lambda bytes_line: not bytes_line.strip(b" \t"))
    if tuple_bad is not None:
        raise ValueError(f"Line {tuple_bad[0]} has only blank cells")


@type_checker
def require_full_rows(bytes_body: bytes) -> None:
    """Refuse a row whose tab count differs from the header's, or whose cells are all blank.

    ``read_table`` pads a short row with blanks, which would turn a truncated line into a
    row of missing values; a full-width line of tabs only would read as one row of ``NaT``
    and missing values, so it is refused too.

    Parameters
    ----------
    bytes_body : bytes
        The export from its header row on, noise lines already dropped.

    Raises
    ------
    ValueError
        If a non-blank line has another number of cells than the header (naming the first such
        line and the header width), or has only blank cells.
    """
    list_lines = _non_blank_lines(bytes_body)
    if not list_lines:
        return
    _require_same_width(list_lines)
    _require_some_cell(list_lines)
