"""Unit tests for the SND ``Estoque por`` reader (real pages, no network)."""

from decimal import Decimal
from functools import partial
from pathlib import Path
import re
import shutil
from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_STOCK_BY,
    DICT_STOCK_BY_FIRST_LABELS,
)
from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.stock_by_frame import parse_stock_by
from opendata_debenturescombr.stock_by import read_stock_by


PATH_FIXTURES = Path(__file__).parent.parent / "fixtures" / "stock_by"
LIST_KINDS = list(DICT_STOCK_BY_FIRST_LABELS)
DT_DAY = pd.Timestamp("2026-12-21").date()
DT_START = pd.Timestamp("2026-12-15").date()
DT_END = pd.Timestamp("2026-12-16").date()
RE_DAY_TOTAL = re.compile(r"<b>Total do dia</b></td>(.*?)</tr>", re.DOTALL)
RE_AMOUNT = re.compile(r"<td[^>]*>\s*([\d.,]+)\s*</td>")


def _fixture_name(str_kind: str) -> str:
    """Return the fixture file name of one cut."""
    return f"estoquepor_r_{str_kind}.html"


def _read_html(str_name: str) -> str:
    """Return a fixture decoded as the source serves it."""
    return (PATH_FIXTURES / str_name).read_text(encoding="latin-1")


def _copy_fixture(str_url: str, *, str_name: str, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Stand in for the HTTP seam by copying one real page.

    Parameters
    ----------
    str_name : str
        The fixture file served whatever the URL.
    str_url : str
        Ignored.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    int_timeout_s : int
        Ignored.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the fixture.
    """
    shutil.copy(PATH_FIXTURES / str_name, path_dest)
    return path_dest


def _read(str_kind: str, *, tmp_path: Path, str_name: str = "") -> pd.DataFrame:
    """Read one cut through the public function, served by its fixture."""
    return read_stock_by(
        str_kind,
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_copy_fixture, str_name=str_name or _fixture_name(str_kind)),
    )


def _day_totals(str_html: str) -> list[Decimal]:
    """Return the ``Total`` of every ``Total do dia`` row, as the page prints it."""
    return [
        Decimal(RE_AMOUNT.findall(str_row)[-1].replace(".", "").replace(",", "."))
        for str_row in RE_DAY_TOTAL.findall(str_html)
    ]


@pytest.mark.parametrize("str_kind", LIST_KINDS)
def test_read_stock_by_keeps_one_row_per_category_link(str_kind: str, *, tmp_path: Path) -> None:
    """Each category row of the page carries one drill-down link, so rows equal links."""
    int_links = _read_html(_fixture_name(str_kind)).count("estoquepor_d.asp?")
    assert len(_read(str_kind, tmp_path=tmp_path)) == int_links


@pytest.mark.parametrize("str_kind", LIST_KINDS)
def test_read_stock_by_day_totals_match_the_total_do_dia_rows(
    str_kind: str, *, tmp_path: Path
) -> None:
    """The categories of each day add up to the page's own ``Total do dia``."""
    df_stock = _read(str_kind, tmp_path=tmp_path)
    list_sums = df_stock.groupby("DATA_DO_ESTOQUE")["TOTAL"].sum().tolist()
    assert sorted(list_sums) == sorted(_day_totals(_read_html(_fixture_name(str_kind))))


@pytest.mark.parametrize("str_kind", LIST_KINDS)
def test_read_stock_by_market_plus_treasury_equals_total(str_kind: str, *, tmp_path: Path) -> None:
    """Every row, including the ones the source prints as ``+ 6353249379,94``, adds up."""
    df_stock = _read(str_kind, tmp_path=tmp_path)
    assert (df_stock["MERCADO"] + df_stock["TESOURARIA"] == df_stock["TOTAL"]).all()


@pytest.mark.parametrize("str_kind", LIST_KINDS)
def test_read_stock_by_amounts_are_decimal(str_kind: str, *, tmp_path: Path) -> None:
    """Amounts are ``Decimal``, never ``float``."""
    df_stock = _read(str_kind, tmp_path=tmp_path)
    assert df_stock["TOTAL"].map(type).eq(Decimal).all()


@pytest.mark.parametrize("str_kind", LIST_KINDS)
def test_read_stock_by_names_the_cut_column_after_the_source_label(
    str_kind: str, *, tmp_path: Path
) -> None:
    """The cut column is the page's own label in UPPER_SNAKE, in the third position."""
    str_label = DICT_STOCK_BY_FIRST_LABELS[str_kind]
    assert _read(str_kind, tmp_path=tmp_path).columns[2] == upper_snake(str_label)


def test_read_stock_by_column_order_is_date_currency_cut_amounts(tmp_path: Path) -> None:
    """The frame opens with the source columns in page order, then the provenance."""
    assert _read("Garantia", tmp_path=tmp_path).columns.tolist() == [
        "DATA_DO_ESTOQUE",
        "MOEDA",
        "GARANTIA_ESPECIE",
        "MERCADO",
        "TESOURARIA",
        "TOTAL",
        *CONTRACT_STOCK_BY.PROVENANCE_COLUMNS,
    ]


def test_read_stock_by_strips_the_footnote_asterisk_from_labels(tmp_path: Path) -> None:
    """``*Não Conversível Permutável`` on the first day is the same category as on the second."""
    df_stock = _read("Classe", tmp_path=tmp_path)
    assert df_stock["CLASSE"].str.startswith("*").sum() == 0


def test_read_stock_by_stamps_the_query_url(tmp_path: Path) -> None:
    """The provenance URL is the request, with the cut as ``op_Rel``."""
    str_url = _read("Forma", tmp_path=tmp_path)["url"].iloc[0]
    assert parse_qs(urlparse(str_url).query)["op_Rel"] == ["Forma"]


def test_read_stock_by_sends_the_range_as_day_month_year(tmp_path: Path) -> None:
    """The request carries the range as ``dd/mm/yyyy``."""
    str_url = _read("Forma", tmp_path=tmp_path)["url"].iloc[0]
    assert parse_qs(urlparse(str_url).query)["dt_ini"] == ["15/12/2026"]


def test_read_stock_by_day_without_categories_contributes_no_row(tmp_path: Path) -> None:
    """``Tipo`` on 15/12 has a header and no category: the day is absent, not a NaN row."""
    df_stock = _read("Tipo", tmp_path=tmp_path)
    assert df_stock["DATA_DO_ESTOQUE"].astype(str).unique().tolist() == ["2026-12-16"]


def test_read_stock_by_no_response_page_gives_an_empty_frame(tmp_path: Path) -> None:
    """A range without stock days (a weekend) returns an empty typed frame."""
    df_stock = _read("Forma", tmp_path=tmp_path, str_name="estoquepor_r_Forma_sem_resposta.html")
    assert df_stock.empty


def test_read_stock_by_rejects_an_unknown_cut(tmp_path: Path) -> None:
    """A cut outside the six is refused before any download."""
    with pytest.raises(ValueError, match="unknown stock-by cut"):
        _read("Setor", tmp_path=tmp_path, str_name="estoquepor_r_Forma.html")


def test_parse_stock_by_rejects_a_changed_header() -> None:
    """A header that is not the cut's means the layout changed; the parse must not guess."""
    str_html = _read_html("estoquepor_r_Forma.html").replace(">Mercado<", ">Outro<")
    with pytest.raises(ValueError, match="header changed"):
        parse_stock_by(str_html, str_first_label="Forma")


def test_parse_stock_by_rejects_a_page_without_blocks() -> None:
    """A page with neither stock days nor the no-response message is a layout change."""
    with pytest.raises(ValueError, match="without a 'Data do Estoque' block"):
        parse_stock_by("<html></html>", str_first_label="Forma")


def test_parse_stock_by_rejects_a_malformed_amount() -> None:
    """An amount that is not a decimal-comma number raises ``ValueError``."""
    str_html = _read_html("estoquepor_r_Forma.html").replace("3.443.845.819,00", "n/d", 1)
    with pytest.raises(ValueError, match="malformed decimal-comma"):
        parse_stock_by(str_html, str_first_label="Forma")


def test_parse_stock_by_rejects_a_decimal_point_amount() -> None:
    """``3.5`` would read as 35 under a dot-dropping parser; it must raise instead."""
    str_html = _read_html("estoquepor_r_Forma.html").replace("3.443.845.819,00", "3.5", 1)
    with pytest.raises(ValueError, match="malformed decimal-comma"):
        parse_stock_by(str_html, str_first_label="Forma")
