"""Output contracts of the four SND participant registers (``participantes/*_e.asp``).

The exports are not tabular (each participant is a block, see ``utils.participants_frame``),
so there is no source header to pin: each contract lists the **output columns** of the
participant-asset frame. All four registers share one column set; only the source key differs,
so provenance rows tell the registers apart.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.participants_frame import (
    TUPLE_PARTICIPANT_COLUMNS,
)
from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


CONTRACT_AGENTES_FIDUCIARIOS = FileContract(
    "SND agentes fiduciarios", "snd_agentes_fiduciarios", TUPLE_PARTICIPANT_COLUMNS, ()
)
CONTRACT_BANCOS_MANDATARIOS = FileContract(
    "SND bancos mandatarios", "snd_bancos_mandatarios", TUPLE_PARTICIPANT_COLUMNS, ()
)
CONTRACT_COORDENADORES = FileContract(
    "SND coordenadores", "snd_coordenadores", TUPLE_PARTICIPANT_COLUMNS, ()
)
CONTRACT_INSTITUICOES_DEPOSITARIAS = FileContract(
    "SND instituicoes depositarias", "snd_instituicoes_depositarias", TUPLE_PARTICIPANT_COLUMNS, ()
)
