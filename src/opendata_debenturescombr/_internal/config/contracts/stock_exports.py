"""Data contracts for the SND stock exports (the ``estoquepor*_e.asp`` pages).

Pinned from the live exports of 2026-12-21, in UPPER_SNAKE. The per-asset export has a
two-row header (a group row, then ``Quantidade`` / ``Volume (R$  Mil)``); each pinned name
is the group label joined to the sub-label, exactly as ``upper_snake`` writes it.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


STR_FIRST_LABEL_STOCK = "Data"

CONTRACT_STOCK_BY_PERIOD = FileContract(
    "SND stock by period",
    "snd_stock_by_period",
    ("DATA", "MOEDA", "MERCADO", "TESOURARIA", "TOTAL"),
    (),
)

CONTRACT_STOCK_BY_ASSET = FileContract(
    "SND stock by asset",
    "snd_stock_by_asset",
    (
        "DATA",
        "MERCADO_QUANTIDADE",
        "MERCADO_VOLUME_R_MIL",
        "TESOURARIA_QUANTIDADE",
        "TESOURARIA_VOLUME_R_MIL",
        "TOTAL_QUANTIDADE",
        "TOTAL_VOLUME_R_MIL",
    ),
    (),
)
