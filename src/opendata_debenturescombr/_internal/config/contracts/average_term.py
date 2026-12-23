"""Data contract for the SND average-term export (``prazo-medio_e.asp``).

Pinned from the live export of 2026-12-21 after the preamble was stripped: every column the
header carries, in source order, with the source's own accents (the export is latin-1).
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


STR_FIRST_LABEL_AVERAGE_TERM = "Emissor"

CONTRACT_AVERAGE_TERM = FileContract(
    "SND average term",
    "snd_average_term",
    (
        "Emissor",
        "Ativo",
        "Data de Registro CVM",
        "Data de Emissão",
        "Data da 1ª Repactuação",
        "Data de Vencimento",
        "Prazo (em anos) de Vencimento",
        "Prazo (em anos) de Repactuação",
        "Sit",
        "Tipo de Remuneração",
        "Tipo de Correção",
        "Forma",
        "Classe",
        "Garantia",
        "Ramo",
    ),
    (),
)
