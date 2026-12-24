"""Parsing of the SND ``Estoque por`` HTML result into a typed frame (pure, no I/O).

The page repeats one block per stock day: a ``Data do Estoque: <date> - Moeda: <currency>``
row, a header row (the cut's label, ``Mercado``, ``Tesouraria(*)``, ``Total``), one row per
category and a ``Total do dia`` row. Amounts are decimal-comma, parsed by the register's strict
parser (a decimal point or a mixed mark raises). The last category of some days comes as
``+ 6353249379,94`` (sign, no thousands dots) with a leading ``*`` on its label; both are
stripped. Column names follow the source labels in UPPER_SNAKE.

A day is either empty (its header and nothing else, as the ``Tipo`` cut prints a day with no
debenture of any type) or complete: at least one category and exactly one ``Total do dia``. The
last block must be followed by the ``TabelaResultado.Rodapé`` marker, so a page cut between days
fails instead of returning fewer days.
"""

from __future__ import annotations

from datetime import date, datetime
import html
import re

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import CONTRACT_STOCK_BY
from opendata_debenturescombr._internal.utils.characteristics_frame import _to_decimal
from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


STR_NO_RESPONSE = "Não existe resposta"
_STR_TOTAL_ROW = "Total do dia"
_STR_BLOCK_MARK = "Data do Estoque:"
_STR_FOOTER_MARK = "INÍCIO: TabelaResultado.Rodapé"
_STR_CURRENCY = "R$"
_INT_TABLE_CELLS = 4
_RE_BLOCK = re.compile(
    r"Data do Estoque:\s*<strong>\s*(\d{2}/\d{2}/\d{4})\s*</strong>\s*-\s*Moeda:\s*"
    r"<strong>([^<]*)</strong>(.*?)(?=Data do Estoque:|INÍCIO: TabelaResultado\.Rodapé|\Z)",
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
    """Raise when the block's first row is not the cut's header."""
    if tuple(next(iter(list_rows), ())) != tuple_header:
        raise ValueError(f"SND stock-by header changed: {list_rows[:1]} != {tuple_header}")


@type_checker
def _table_rows(str_body: str) -> list[list[str]]:
    """Return the rows of a block that hold text, each of exactly four cells.

    A row with more or fewer filled cells (a blank label or amount, an extra column) raises:
    dropping it would hand back a day with a category missing.
    """
    list_rows = [list_cells for list_cells in map(_cells, _RE_ROW.findall(str_body)) if list_cells]
    list_odd = [list_cells for list_cells in list_rows if len(list_cells) != _INT_TABLE_CELLS]
    if list_odd:
        raise ValueError(f"SND stock-by row is not {_INT_TABLE_CELLS} cells wide: {list_odd[0]}")
    return list_rows


@type_checker
def _check_day_shape(list_body: list[list[str]], *, str_date: str) -> None:
    """Raise unless a day has no row at all or both a category and one ``Total do dia``."""
    int_totals = sum(list_cells[0] == _STR_TOTAL_ROW for list_cells in list_body)
    int_categories = len(list_body) - int_totals
    if int_totals != min(int_categories, 1):
        raise ValueError(
            f"SND stock-by day {str_date} has {int_categories} categories and {int_totals} "
            f"'{_STR_TOTAL_ROW}' rows: expected both or neither, and one total"
        )


@type_checker
def _block_records(
    tuple_block: tuple[str, str, str], *, str_first_label: str
) -> list[dict[str, object]]:
    """Return one record per category and the ``Total do dia`` of one block, header first."""
    str_date, str_currency, str_body = tuple_block
    list_rows = _table_rows(str_body)
    tuple_header = (str_first_label, *CONTRACT_STOCK_BY.tuple_required)
    _check_header(list_rows, tuple_header=tuple_header)
    _check_day_shape(list_rows[1:], str_date=str_date)
    return [
        {
            "DATA_DO_ESTOQUE": datetime.strptime(str_date, "%d/%m/%Y").date(),  # noqa: DTZ007
            "MOEDA": str_currency.strip(),
            upper_snake(str_first_label): list_cells[0].lstrip("*").strip(),
            **{
                upper_snake(str_label): _unsign(str_cell)
                for str_label, str_cell in zip(tuple_header[1:], list_cells[1:], strict=True)
            },
        }
        for list_cells in list_rows[1:]
    ]


@type_checker
def _check_day_totals(
    df_text: pd.DataFrame, *, str_label_col: str, list_amounts: list[str]
) -> None:
    """Raise unless each day's categories add up to its ``Total do dia``, column by column."""
    ser_total = df_text[str_label_col] == _STR_TOTAL_ROW
    df_sums = df_text[~ser_total].groupby("DATA_DO_ESTOQUE")[list_amounts].sum()
    df_totals = df_text[ser_total].set_index("DATA_DO_ESTOQUE")[list_amounts]
    df_totals = df_totals.reindex(df_sums.index)
    df_off = df_sums.ne(df_totals)
    if df_off.to_numpy().any():
        dt_day = df_off.any(axis=1).idxmax()
        str_col = df_off.loc[dt_day].idxmax()
        raise ValueError(
            f"SND stock-by categories do not add up to 'Total do dia' on {dt_day}, column "
            f"{str_col}: categories sum to {df_sums.loc[dt_day, str_col]}, the page says "
            f"{df_totals.loc[dt_day, str_col]}: cut off?"
        )


@type_checker
def _check_days_in_range(df_stock: pd.DataFrame, *, dt_start: date, dt_end: date) -> None:
    """Raise when a returned ``DATA_DO_ESTOQUE`` lies outside ``[dt_start, dt_end]``."""
    ser_day = df_stock["DATA_DO_ESTOQUE"]
    df_out = df_stock[(ser_day < dt_start) | (ser_day > dt_end)]
    if not df_out.empty:
        raise ValueError(
            f"SND stock-by returned {df_out['DATA_DO_ESTOQUE'].iloc[0]}, outside the requested "
            f"{dt_start} to {dt_end}"
        )


@type_checker
def _check_currency(df_stock: pd.DataFrame) -> None:
    """Raise when a returned ``MOEDA`` is not R$."""
    ser_foreign = df_stock.loc[df_stock["MOEDA"] != _STR_CURRENCY, "MOEDA"]
    if not ser_foreign.empty:
        raise ValueError(f"SND stock-by returned currency {ser_foreign.iloc[0]!r}, not R$")


@type_checker
def check_stock_scope(df_stock: pd.DataFrame, *, dt_start: date, dt_end: date) -> None:
    """Raise when a returned stock day falls outside the requested range or is not in R$.

    Parameters
    ----------
    df_stock : pd.DataFrame
        The frame ``parse_stock_by`` returned.
    dt_start : datetime.date
        First day asked for.
    dt_end : datetime.date
        Last day asked for.

    Raises
    ------
    ValueError
        When a ``DATA_DO_ESTOQUE`` lies outside ``[dt_start, dt_end]`` or a ``MOEDA`` is not
        ``R$`` (the request fixes ``moeda=1``, so either means the source ignored the query).
    """
    _check_days_in_range(df_stock, dt_start=dt_start, dt_end=dt_end)
    _check_currency(df_stock)


@type_checker
def _require_known_page(str_html: str, *, list_blocks: list[tuple[str, str, str]]) -> None:
    """Raise when the page has no stock day and does not say ``Não existe resposta``."""
    if not list_blocks and STR_NO_RESPONSE not in str_html:
        raise ValueError("SND stock-by page without a 'Data do Estoque' block")


@type_checker
def _require_every_block(str_html: str, *, list_blocks: list[tuple[str, str, str]]) -> None:
    """Raise when a ``Data do Estoque`` marker did not become a parsed block."""
    if list_blocks and str_html.count(_STR_BLOCK_MARK) != len(list_blocks):
        raise ValueError("SND stock-by page has a 'Data do Estoque' block the parser skipped")


@type_checker
def _require_footer(str_html: str, *, list_blocks: list[tuple[str, str, str]]) -> None:
    """Raise when stock days are not followed by the results footer (the page was cut)."""
    if list_blocks and _STR_FOOTER_MARK not in str_html:
        raise ValueError("SND stock-by page has stock days but no results footer: cut off?")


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
        day and does not say ``Não existe resposta`` (the layout changed), a ``Data do Estoque``
        block was skipped by the parser, stock days come without the results footer, a row is
        not four cells wide, a day has categories without exactly one ``Total do dia`` (or the
        reverse), or the categories of a day do not add up to its ``Total do dia`` (the error
        names the date, the column and both sums).
    """
    list_blocks = _RE_BLOCK.findall(str_html)
    _require_known_page(str_html, list_blocks=list_blocks)
    _require_every_block(str_html, list_blocks=list_blocks)
    _require_footer(str_html, list_blocks=list_blocks)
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
    _check_day_totals(df_text, str_label_col=list_cols[2], list_amounts=list_amounts)
    return df_text[df_text[list_cols[2]] != _STR_TOTAL_ROW].reset_index(drop=True)
