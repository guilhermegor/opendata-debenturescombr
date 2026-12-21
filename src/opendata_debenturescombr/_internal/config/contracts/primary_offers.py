"""Data contract for the SND primary-offer volume export (``volumeporperiodo_e.asp``).

Pinned from the live export of 2026-12-21 with ``bin/pin_contract_oracle.py`` after the
preamble was stripped: every labelled column the header carries, in source order. The header
also ends with a tab, i.e. one unlabelled trailing cell, which is not a column and is dropped.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


STR_FIRST_LABEL_PRIMARY_OFFERS = "Código do Ativo"

CONTRACT_PRIMARY_OFFERS = FileContract(
    "SND primary-offer volume",
    "snd_primary_offers",
    (
        "Código do Ativo",
        "Emissor",
        "Situação",
        "Data de Emissão",
        "Data de Registro no SND",
        "Data de Registro na CVM",
        "Volume em Moeda da Época",
    ),
    (),
)
