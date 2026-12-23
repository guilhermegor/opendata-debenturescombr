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
