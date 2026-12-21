"""Data contract for the SND secondary-market prices export (``precosdenegociacao_e.asp``).

Pinned from the live export of 2026-12-21 with ``bin/pin_contract_oracle.py`` after the
preamble was stripped: every column the header carries, in source order.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


STR_FIRST_LABEL_SECONDARY_MARKET = "Data"

CONTRACT_SECONDARY_MARKET = FileContract(
    "SND secondary-market prices",
    "snd_secondary_market",
    (
        "Data",
        "Emissor",
        "Código do Ativo",
        "ISIN",
        "Quantidade",
        "Número de Negócios",
        "PU Mínimo",
        "PU Médio",
        "PU Máximo",
        "% PU da Curva",
    ),
    (),
)
