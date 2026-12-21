"""Data contract for the SND ``Estoque por`` result pages (``estoquepor_r.asp``).

The six cuts (``op_Rel``) share one table: a first column named after the cut, then the same
three amount columns. There is no export (``estoquepor_e.asp`` is 404), so the contract pins the
labels of the HTML result, checked against the real pages of 2026-12-21.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


# op_Rel value -> label the page gives the cut's first column
DICT_STOCK_BY_FIRST_LABELS = {
    "Classe": "Classe",
    "Forma": "Forma",
    "Garantia": "Garantia/Espécie",
    "Indexadores": "Tipo de Remuneração",
    "InstrucaoNormativa": "Instrução Normativa",
    "Tipo": "Tipo de Correção",
}

CONTRACT_STOCK_BY = FileContract(
    "SND stock by cut",
    "snd_stock_by",
    ("Mercado", "Tesouraria(*)", "Total"),
    (),
)
