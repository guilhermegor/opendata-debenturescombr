"""Parsing of the SND ``Estoque por`` HTML result into a typed frame (pure, no I/O).

The page repeats one block per stock day: a ``Data do Estoque: <date> - Moeda: <currency>``
row, a header row (the cut's label, ``Mercado``, ``Tesouraria(*)``, ``Total``), one row per
category and a ``Total do dia`` row. Amounts are decimal-comma, parsed by the register's strict
parser (a decimal point or a mixed mark raises). The last category of some days comes as
``+ 6353249379,94`` (sign, no thousands dots) with a leading ``*`` on its label; both are
stripped. Column names follow the source labels in UPPER_SNAKE.
"""

from __future__ import annotations

from datetime import datetime
import html
import re

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import CONTRACT_STOCK_BY
from opendata_debenturescombr._internal.utils.characteristics_frame import _to_decimal
from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


STR_NO_RESPONSE = "Não existe resposta"
_STR_TOTAL_ROW = "Total do dia"
_INT_TABLE_CELLS = 4
_RE_BLOCK = re.compile(
    r"Data do Estoque:\s*<strong>\s*(\d{2}/\d{2}/\d{4})\s*</strong>\s*-\s*Moeda:\s*"
    r"<strong>([^<]*)</strong>(.*?)(?=Data do Estoque:|\Z)",
    re.DOTALL,
)
_RE_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL)
_RE_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL)
_RE_TAG = re.compile(r"<[^>]+>")


@type_checker
def _cells(str_row: str) -> list[str]:
    """Return the non-empty, tag-free, stripped cell texts of one table row."""
    list_texts = [
        html.unescape(_RE_TAG.sub("", str_cell)).strip() for str_cell in _RE_CELL.findall(str_row)
    ]
    return [str_text for str_text in list_texts if str_text]


@type_checker
def _unsign(str_cell: str) -> str:
    """Drop the ``+ `` the source prints before a market amount it computed (``+ 123,4``)."""
    return str_cell.removeprefix("+ ")


@type_checker
def _check_header(list_rows: list[list[str]], *, tuple_header: tuple[str, ...]) -> None:
    """Raise when the block's first four-cell row is not the cut's header."""
    if tuple(next(iter(list_rows), ())) != tuple_header:
        raise ValueError(f"SND stock-by header changed: {list_rows[:1]} != {tuple_header}")


@type_checker
def _block_records(
    tuple_block: tuple[str, str, str], *, str_first_label: str
) -> list[dict[str, object]]:
    """Return one record per category of one stock-day block, header checked first."""
    str_date, str_currency, str_body = tuple_block
    list_rows = [_cells(str_row) for str_row in _RE_ROW.findall(str_body)]
    list_rows = [list_cells for list_cells in list_rows if len(list_cells) == _INT_TABLE_CELLS]
    tuple_header = (str_first_label, *CONTRACT_STOCK_BY.tuple_required)
    _check_header(list_rows, tuple_header=tuple_header)
    return [
        {
            "DATA_DO_ESTOQUE": datetime.strptime(str_date, "%d/%m/%Y").date(),  # noqa: DTZ007
            "MOEDA": str_currency.strip(),
            upper_snake(str_first_label): list_cells[0].lstrip("*"),
            **{
                upper_snake(str_label): _unsign(str_cell)
                for str_label, str_cell in zip(tuple_header[1:], list_cells[1:], strict=True)
            },
        }
        for list_cells in list_rows[1:]
        if list_cells[0] != _STR_TOTAL_ROW
    ]


@type_checker
def parse_stock_by(str_html: str, *, str_first_label: str) -> pd.DataFrame:
    """Parse the result page of one ``Estoque por`` cut into a typed frame.

    Parameters
    ----------
    str_html : str
        The decoded ``estoquepor_r.asp`` page.
    str_first_label : str
        The label the page gives the cut's first column (``"Garantia/Espécie"``, ...).

    Returns
    -------
    pd.DataFrame
        One row per stock day and category: ``DATA_DO_ESTOQUE`` as ``date``, ``MOEDA``, the
        cut's column, then ``MERCADO``, ``TESOURARIA`` and ``TOTAL`` as ``Decimal``. The
        ``Total do dia`` rows are dropped; a day with no category contributes no row.

    Raises
    ------
    ValueError
        When a block's header is not the cut's, an amount is malformed, or the page has no stock
        day and does not say ``Não existe resposta`` (the layout changed).
    """
    list_blocks = _RE_BLOCK.findall(str_html)
    if not list_blocks and STR_NO_RESPONSE not in str_html:
        raise ValueError("SND stock-by page without a 'Data do Estoque' block")
    list_cols = [
        "DATA_DO_ESTOQUE",
        "MOEDA",
        upper_snake(str_first_label),
        *(upper_snake(str_label) for str_label in CONTRACT_STOCK_BY.tuple_required),
    ]
    list_records = [
        dict_record
        for tuple_block in list_blocks
        for dict_record in _block_records(tuple_block, str_first_label=str_first_label)
    ]
    df_text = pd.DataFrame(list_records, columns=list_cols)
    list_amounts = list_cols[3:]
    df_text[list_amounts] = df_text[list_amounts].apply(_to_decimal)
    return df_text
