"""Data contract for the SND conversions and swaps export (``conversoes-permutas_e.asp``).

Pinned from the live export of 2026-12-21 after the preamble was stripped: every column the
header carries, in source order (accents as the source writes them). The header ends with a
trailing tab, which pandas reads as one unnamed extra column; the reader drops it.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


STR_FIRST_LABEL_CONVERSIONS = "Código do Ativo"

CONTRACT_CONVERSIONS_SWAPS = FileContract(
    "SND conversions and swaps",
    "snd_conversions_swaps",
    (
        "Código do Ativo",
        "Nome da Empresa",
        "Inicio (dd/mm/aaaa)",
        "Fim (dd/mm/aaaa)",
        "Classe",
        "Paridade",
        "Situação",
    ),
    (),
)
