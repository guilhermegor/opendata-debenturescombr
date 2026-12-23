"""Body cleaning and typing for the SND register-exit exports (pure functions, no I/O).

Both exports end their data with noise that is not a row: the early-maturities export closes
with a ``Total`` line, and an empty excluded-registrations range answers with a one-line notice
under the header. Both are dropped so an empty result reads as an empty frame.
"""

from __future__ import annotations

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
def require_full_rows(bytes_body: bytes) -> None:
    """Refuse a row whose tab count differs from the others'.

    ``read_table`` pads a short row with blanks, which would turn a truncated line into a
    row of missing values.

    Parameters
    ----------
    bytes_body : bytes
        The export from its header row on, noise lines already dropped.

    Raises
    ------
    ValueError
        If the non-blank lines (header included) do not all have the same number of cells.
    """
    set_widths = {
        bytes_line.count(b"\t") for bytes_line in bytes_body.splitlines() if bytes_line.strip(b" ")
    }
    if len(set_widths) > 1:
        raise ValueError(f"Rows differ in width from the header: {sorted(set_widths)} tabs")
