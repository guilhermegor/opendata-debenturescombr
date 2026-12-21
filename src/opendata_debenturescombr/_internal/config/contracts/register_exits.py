"""Data contracts for the SND register-exit exports.

Pinned from the live exports of 2026-12-21, after the preamble was stripped: every column the
header carries, in source order, with the source's own accents.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


STR_FIRST_LABEL_EARLY_MATURITIES = "Data da Declarações"
STR_FIRST_LABEL_EXCLUDED = "Data de Saída"

CONTRACT_EARLY_MATURITIES = FileContract(
    "SND early maturities",
    "snd_early_maturities",
    (
        "Data da Declarações",
        "Ativo",
        "Emissor",
        "Data Emissão",
        "Unidade Monetária",
        "Volume Emitido",
        "Estoque em R$",
    ),
    (),
    bool_full_column=True,
)

CONTRACT_EXCLUDED_REGISTRATIONS = FileContract(
    "SND excluded registrations",
    "snd_excluded_registrations",
    ("Data de Saída", "Ativo", "Emissor", "Motivo"),
    (),
    bool_full_column=True,
)
