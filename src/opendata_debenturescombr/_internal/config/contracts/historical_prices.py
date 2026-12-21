"""Data contract for the SND historical unit price export (``puhistorico_e.asp``).

Pinned from the live export of 2026-12-21 with ``bin/pin_contract_oracle.py`` after the
preamble was stripped. The header and every data row end with a tab, so the oracle also
reports one empty trailing label; it names no column and is left out of the contract.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


STR_FIRST_LABEL_HISTORICAL_PRICES = "Data do PU"

CONTRACT_HISTORICAL_PRICES = FileContract(
    "SND historical unit prices",
    "snd_historical_prices",
    (
        "Data do PU",
        "Ativo",
        "Valor Nominal",
        "Juros",
        "Prêmio",
        "Preço Unitário",
        "Critério de Cálculo",
        "Situação",
    ),
    (),
)
