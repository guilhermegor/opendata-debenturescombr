"""Data contract for the SND financial-events agenda export (``agenda_e.asp``).

Pinned from the live export of 2026-12-21 with ``bin/pin_contract_oracle.py`` after the
preamble was stripped: every column the header carries, in source order.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


STR_FIRST_LABEL_EVENTS_AGENDA = "Data do Evento"

CONTRACT_EVENTS_AGENDA = FileContract(
    "SND financial-events agenda",
    "snd_events_agenda",
    (
        "Data do Evento",
        "Data do Pagamento",
        "Emissor",
        "Ativo",
        "Evento",
        "Tipo",
        "Taxa/Percentual",
        "Liquidação",
    ),
    (),
)
