"""Data contract for the SND ``Estoque por`` result pages (``estoquepor_r.asp``).

The six cuts (``op_Rel``) share one table: a first column named after the cut, then the same
three amount columns. The contract pins the labels of the HTML result, checked against the real
pages of 2026-12-21. ``estoquepor_re.asp`` (the result's "Efetue o download" link) does serve the
same tables as a tab-separated file, but an empty range answers it with a 302 to an error page,
which the no-redirect downloader refuses, so the reader would raise instead of returning an
empty frame; ``_r.asp`` answers that case with a 200 and ``Não existe resposta``.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- contracts are constructed here
)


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
