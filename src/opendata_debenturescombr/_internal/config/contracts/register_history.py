"""Data contracts for the SND per-asset history cuts.

Pinned from the live pages of 2026-12-21: the labels of the result-table header
(``inadimplencias_r.asp``, ``repactuacoes_r.asp``) and the labels of the export blocks
(``diario_e.asp``), in source order, accents as the source writes them.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


CONTRACT_DEFAULTS = FileContract(
    "SND defaults history",
    "snd_defaults",
    ("Ativo (*)", "Motivo"),
    (),
)

CONTRACT_RENEGOTIATIONS = FileContract(
    "SND renegotiations history",
    "snd_renegotiations",
    ("Data de Repactuação", "Ativo", "Deliberação"),
    (),
)

CONTRACT_DAILY_JOURNAL = FileContract(
    "SND daily journal",
    "snd_daily_journal",
    ("Ativo", "Série", "Situação", "Critério de Cálculo", "Data", "Texto"),
    (),
)
