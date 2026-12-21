"""Data contract for the SND event unit prices export (``pudeeventos_e.asp``).

Pinned from the live export of 2026-12-21 with ``bin/pin_contract_oracle.py`` after the
preamble was stripped: every column the header carries, in source order (the PU label keeps
the source's doubled space).
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


STR_FIRST_LABEL_EVENT_UNIT_PRICES = "Data"

CONTRACT_EVENT_UNIT_PRICES = FileContract(
    "SND event unit prices",
    "snd_event_unit_prices",
    (
        "Data",
        "Ativo",
        "Tipo de Evento",
        "PU   de Evento",
        "Situação",
        "Liquidação",
    ),
    (),
)
