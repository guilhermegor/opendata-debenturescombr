"""Data contract for the SND stock to mature export (``estoqueavencer_e.asp``).

Pinned from the live export of 2026-12-21 with ``bin/pin_contract_oracle.py`` after the
preamble was stripped and the generation date dropped from the ``Estoque em <date>`` label
(which changes daily): every named column the header carries, in source order. The header
ends with a tab, whose empty trailing cell is not a column.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


STR_FIRST_LABEL_STOCK_TO_MATURE = "Data do Evento"

CONTRACT_STOCK_TO_MATURE = FileContract(
    "SND stock to mature",
    "snd_stock_to_mature",
    (
        "Data do Evento",
        "Data do Vencimento",
        "Data da Repactuação",
        "Ativo",
        "Emissor",
        "Data Emissão",
        "Moeda",
        "Volume Emitido",
        "Estoque em",
        "Tipo de Remuneração",
        "Tipo de Correção",
        "Forma",
        "Classe",
        "Garantia / Espécie",
        "Ramo Atividade",
    ),
    (),
)
