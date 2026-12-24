"""Unit tests for the SND ``Estoque por`` reader (real pages, no network)."""

from datetime import date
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


def _fail_download(*, str_url: str, path_dest: Path) -> Path:
    """Fail the test when the reader downloads.

    Parameters
    ----------
    str_url : str
        The URL the reader asked for.
    path_dest : pathlib.Path
        Where the cache layer wanted the bytes.

    Raises
    ------
    AssertionError
        Always.
    """
    raise AssertionError(f"unexpected download of {str_url} to {path_dest}")


def _bad_page(tmp_path: Path, *, str_old: str, str_new: str) -> Path:
    """Cache a ``Forma`` page with one edit and return its path."""
    path_page = tmp_path / "snd-stock-by-forma-20261215-20261216_20261221.html"
    str_html = _read_html("estoquepor_r_Forma.html").replace(str_old, str_new, 1)
    path_page.write_bytes(str_html.encode("latin-1"))
    return path_page


def _read_cached(tmp_path: Path, *, dt_start: date = DT_START, dt_end: date = DT_END) -> None:
    """Read ``Forma`` with whatever page sits in the cache, never downloading."""
    read_stock_by(
        "Forma",
        dt_start=dt_start,
        dt_end=dt_end,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=_fail_download,
    )


def test_read_stock_by_requests_the_literal_url(tmp_path: Path) -> None:
    """The request is pinned character by character, slashes of the dates included."""
    assert _read("Forma", tmp_path=tmp_path)["url"].iloc[0] == (
        "https://www.debentures.com.br/exploreosnd/consultaadados/estoque/estoquepor_r.asp"
        "?op_Rel=Forma&op_exc=False&opcao=100&dt_ini=15/12/2026&dt_fim=16/12/2026&moeda=1"
    )


def test_read_stock_by_rejects_a_reversed_range_before_any_download(tmp_path: Path) -> None:
    """``dt_end`` before ``dt_start`` raises without calling the download seam."""
    with pytest.raises(ValueError, match="precedes dt_start"):
        _read_cached(tmp_path, dt_start=DT_END, dt_end=DT_START)


def test_read_stock_by_empty_range_keeps_the_typed_columns(tmp_path: Path) -> None:
    """A range with no stock day still carries every column, source then provenance."""
    df_stock = _read("Forma", tmp_path=tmp_path, str_name="estoquepor_r_Forma_sem_resposta.html")
    assert df_stock.columns.tolist() == [
        "DATA_DO_ESTOQUE",
        "MOEDA",
        "FORMA",
        "MERCADO",
        "TESOURARIA",
        "TOTAL",
        *CONTRACT_STOCK_BY.PROVENANCE_COLUMNS,
    ]


def test_read_stock_by_evicts_a_page_it_refuses(tmp_path: Path) -> None:
    """A malformed amount deletes the cached page so the retry downloads it again."""
    path_page = _bad_page(tmp_path, str_old="3.443.845.819,00", str_new="n/d")
    with pytest.raises(ValueError, match="malformed decimal-comma"):
        _read_cached(tmp_path)
    assert not path_page.exists()


def test_read_stock_by_evicts_a_page_with_a_changed_header(tmp_path: Path) -> None:
    """A header the contract does not recognise is evicted too."""
    path_page = _bad_page(tmp_path, str_old=">Mercado<", str_new=">Outro<")
    with pytest.raises(ValueError, match="header changed"):
        _read_cached(tmp_path)
    assert not path_page.exists()


def test_parse_stock_by_rejects_a_category_row_missing_its_amount() -> None:
    """A blank amount leaves three cells; dropping the row would lose a category."""
    str_html = _read_html("estoquepor_r_Forma.html").replace("3.443.845.819,00", "", 1)
    with pytest.raises(ValueError, match="cells wide"):
        parse_stock_by(str_html, str_first_label="Forma")


def test_parse_stock_by_rejects_a_row_with_an_extra_cell() -> None:
    """A fifth filled cell is a layout change, not a row to ignore."""
    str_html = _read_html("estoquepor_r_Forma.html").replace(
        "3.443.845.819,00", "3.443.845.819,00</td><td>x", 1
    )
    with pytest.raises(ValueError, match="cells wide"):
        parse_stock_by(str_html, str_first_label="Forma")


def test_parse_stock_by_rejects_categories_that_miss_the_day_total() -> None:
    """A category that no longer adds up to ``Total do dia`` marks a damaged page."""
    str_html = _read_html("estoquepor_r_Forma.html").replace(
        "3.443.845.819,00", "3.443.845.818,00", 1
    )
    with pytest.raises(ValueError, match="do not add up"):
        parse_stock_by(str_html, str_first_label="Forma")


def test_parse_stock_by_rejects_a_skipped_day_block() -> None:
    """A block whose date markup changed is counted, not silently skipped."""
    str_html = _read_html("estoquepor_r_Forma.html")
    str_broken = re.sub(r"(\d{2}/\d{2}/\d{4})(\s*</strong>)", r"\1x\2", str_html, count=1)
    with pytest.raises(ValueError, match="skipped"):
        parse_stock_by(str_broken, str_first_label="Forma")


STR_FOOTER = "<!--// INÍCIO: TabelaResultado.Rodapé -->"


def _row(*list_cells: str) -> str:
    """Return one table row of the given cells."""
    return "<tr>" + "".join(f"<td>{str_cell}</td>" for str_cell in list_cells) + "</tr>"


def _block(str_date: str, *, list_rows: list[str] | None = None) -> str:
    """Return one ``Data do Estoque`` block, header row first."""
    str_head = _row("Forma", "Mercado", "Tesouraria(*)", "Total")
    return (
        f"<table><tr><td>Data do Estoque: <strong> {str_date} </strong> - Moeda: "
        f"<strong>R$</strong></td></tr>{str_head}{''.join(list_rows or [])}</table>"
    )


STR_CATEGORY = _row("*Escritural ", "1,00", "2,00", "3,00")
STR_TOTAL = _row("<b>Total do dia</b>", "1,00", "2,00", "3,00")


def _parse(str_body: str, *, str_footer: str = STR_FOOTER) -> pd.DataFrame:
    """Parse a hand-built page of the ``Forma`` cut."""
    return parse_stock_by(f"<html>{str_body}{str_footer}</html>", str_first_label="Forma")


def test_parse_stock_by_rejects_a_day_with_a_total_and_no_category() -> None:
    """A total with no category would vanish from the frame; it fails instead."""
    with pytest.raises(ValueError, match="15/12/2026 has 0 categories and 1"):
        _parse(_block("15/12/2026", list_rows=[STR_TOTAL]))


def test_parse_stock_by_rejects_a_day_with_categories_and_no_total() -> None:
    """Categories without their ``Total do dia`` cannot be reconciled."""
    with pytest.raises(ValueError, match="has 1 categories and 0"):
        _parse(_block("15/12/2026", list_rows=[STR_CATEGORY]))


def test_parse_stock_by_rejects_a_day_with_two_totals() -> None:
    """A second ``Total do dia`` is a layout change."""
    with pytest.raises(ValueError, match="has 1 categories and 2"):
        _parse(_block("15/12/2026", list_rows=[STR_CATEGORY, STR_TOTAL, STR_TOTAL]))


def test_parse_stock_by_keeps_a_header_only_day_empty() -> None:
    """The source prints a day with no stock as a bare header (``Tipo`` on 15/12/2026)."""
    str_pages = _block("15/12/2026") + _block("16/12/2026", list_rows=[STR_CATEGORY, STR_TOTAL])
    assert _parse(str_pages)["DATA_DO_ESTOQUE"].astype(str).tolist() == ["2026-12-16"]


def test_parse_stock_by_rejects_a_page_cut_right_after_a_day_header() -> None:
    """A last block without the footer is a truncated page, not an empty day."""
    with pytest.raises(ValueError, match="no results footer"):
        _parse(_block("15/12/2026"), str_footer="")


def test_parse_stock_by_rejects_a_page_cut_between_days() -> None:
    """The page ends after the first day: no footer, so it fails."""
    str_day = _block("15/12/2026", list_rows=[STR_CATEGORY, STR_TOTAL])
    with pytest.raises(ValueError, match="no results footer"):
        _parse(str_day, str_footer="")


def test_parse_stock_by_no_response_page_needs_no_footer() -> None:
    """The ``Não existe resposta`` page has no stock day, so the footer rule skips it."""
    assert parse_stock_by("<html>Não existe resposta</html>", str_first_label="Forma").empty


def test_parse_stock_by_names_date_column_and_both_sums_on_a_mismatch() -> None:
    """The error says which day and column failed, and what each side added up to."""
    str_total = _row("<b>Total do dia</b>", "1,00", "2,50", "3,00")
    with pytest.raises(ValueError, match=r"on 2026-12-15, column TESOURARIA.*2\.00.*2\.50"):
        _parse(_block("15/12/2026", list_rows=[STR_CATEGORY, str_total]))


def test_parse_stock_by_strips_spaces_left_after_the_asterisk() -> None:
    """``* Escritural`` is ``Escritural``."""
    str_cat = _row("* Escritural ", "1,00", "2,00", "3,00")
    df_stock = _parse(_block("15/12/2026", list_rows=[str_cat, STR_TOTAL]))
    assert df_stock["FORMA"].tolist() == ["Escritural"]


def test_read_stock_by_rejects_a_day_outside_the_range(tmp_path: Path) -> None:
    """The fixture holds 15 and 16/12; asking for 16/12 alone must not return 15/12."""
    with pytest.raises(ValueError, match="2026-12-15, outside the requested 2026-12-16"):
        read_stock_by(
            "Forma",
            dt_start=DT_END,
            dt_end=DT_END,
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_copy_fixture, str_name="estoquepor_r_Forma.html"),
        )


def test_read_stock_by_evicts_a_page_with_a_day_outside_the_range(tmp_path: Path) -> None:
    """A page that answers another range is not kept in the cache."""
    path_page = tmp_path / "snd-stock-by-forma-20261216-20261216_20261221.html"
    path_page.write_bytes((PATH_FIXTURES / "estoquepor_r_Forma.html").read_bytes())
    with pytest.raises(ValueError, match="outside the requested"):
        _read_cached(tmp_path, dt_start=DT_END, dt_end=DT_END)
    assert not path_page.exists()


def test_read_stock_by_rejects_a_currency_other_than_reais(tmp_path: Path) -> None:
    """``moeda=1`` asks for R$; a page in another currency is refused and evicted."""
    path_page = _bad_page(tmp_path, str_old="<strong>R$</strong>", str_new="<strong>US$</strong>")
    with pytest.raises(ValueError, match=r"currency 'US\$', not R\$"):
        _read_cached(tmp_path)
    assert not path_page.exists()


def _cached_empty_page(tmp_path: Path, *, dt_end: date) -> Path:
    """Read the no-response page for a range ending on ``dt_end``; return its cache path."""
    read_stock_by(
        "Forma",
        dt_start=DT_START,
        dt_end=dt_end,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_copy_fixture, str_name="estoquepor_r_Forma_sem_resposta.html"),
    )
    return tmp_path / f"snd-stock-by-forma-20261215-{dt_end:%Y%m%d}_20261221.html"


def test_read_stock_by_does_not_cache_an_empty_answer_reaching_the_reference_day(
    tmp_path: Path,
) -> None:
    """The reference day may not be published yet; its empty answer must be fetched again."""
    assert not _cached_empty_page(tmp_path, dt_end=DT_DAY).exists()


def test_read_stock_by_caches_an_empty_answer_of_a_settled_range(tmp_path: Path) -> None:
    """A range ending before the reference day will not change: its empty answer is kept."""
    assert _cached_empty_page(tmp_path, dt_end=DT_END).exists()


def test_read_stock_by_does_not_cache_a_partly_published_range(tmp_path: Path) -> None:
    """Days up to the 16th came, the 17th (the reference day) did not: asked again later."""
    dt_day = date(2026, 12, 17)
    read_stock_by(
        "Forma",
        dt_start=DT_START,
        dt_end=dt_day,
        dt_reference=dt_day,
        path_cache_dir=tmp_path,
        fn_download=partial(_copy_fixture, str_name="estoquepor_r_Forma.html"),
    )
    assert not (tmp_path / "snd-stock-by-forma-20261215-20261217_20261217.html").exists()


def test_read_stock_by_accepts_pandas_timestamps(tmp_path: Path) -> None:
    """A ``pd.Timestamp`` is a ``date`` subclass that cannot be ordered against a ``date``."""
    df_stock = read_stock_by(
        "Forma",
        dt_start=pd.Timestamp("2026-12-15"),
        dt_end=pd.Timestamp("2026-12-16"),
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_copy_fixture, str_name="estoquepor_r_Forma.html"),
    )
    assert sorted(df_stock["DATA_DO_ESTOQUE"].unique()) == [date(2026, 12, 15), date(2026, 12, 16)]


def _cache_page(tmp_path: Path, *, str_body: str) -> Path:
    """Cache a hand-built ``Forma`` page for 15 to 16/12/2026 and return its path."""
    path_page = tmp_path / "snd-stock-by-forma-20261215-20261216_20261221.html"
    path_page.write_bytes(f"<html>{str_body}{STR_FOOTER}</html>".encode("latin-1"))
    return path_page


def test_read_stock_by_rejects_a_header_only_day_outside_the_range(tmp_path: Path) -> None:
    """A day with no category has no frame row, yet it still must lie in the range asked for."""
    path_page = _cache_page(
        tmp_path,
        str_body=_block("17/12/2026") + _block("16/12/2026", list_rows=[STR_CATEGORY, STR_TOTAL]),
    )
    with pytest.raises(ValueError, match="2026-12-17, outside the requested 2026-12-15 to"):
        _read_cached(tmp_path)
    assert not path_page.exists()


def test_read_stock_by_rejects_a_header_only_day_in_another_currency(tmp_path: Path) -> None:
    """A bare header printed in US$ is refused and evicted like a full day in US$."""
    path_page = _cache_page(tmp_path, str_body=_block("15/12/2026").replace("R$", "US$"))
    with pytest.raises(ValueError, match=r"currency 'US\$', not R\$"):
        _read_cached(tmp_path)
    assert not path_page.exists()


def test_read_stock_by_keeps_a_header_only_day_inside_the_range(tmp_path: Path) -> None:
    """A bare header on a day of the range is the ``Tipo`` shape and is not an error."""
    _cache_page(tmp_path, str_body=_block("15/12/2026"))
    df_stock = read_stock_by(
        "Forma",
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=_fail_download,
    )
    assert df_stock.empty


def test_parse_stock_by_rejects_a_footer_that_precedes_the_last_block() -> None:
    """A footer marker earlier on the page does not vouch for a block printed after it."""
    str_day = _block("15/12/2026", list_rows=[STR_CATEGORY, STR_TOTAL])
    with pytest.raises(ValueError, match="no results footer"):
        _parse(STR_FOOTER + str_day, str_footer="")


def test_parse_stock_by_accepts_the_footer_after_the_last_block() -> None:
    """The footer after every block is the shape of a complete page."""
    str_pages = _block("15/12/2026", list_rows=[STR_CATEGORY, STR_TOTAL]) + _block("16/12/2026")
    assert _parse(str_pages)["DATA_DO_ESTOQUE"].astype(str).tolist() == ["2026-12-15"]


def test_parse_stock_by_names_the_date_printed_twice() -> None:
    """Two blocks of one day fail with the date and the count, before any sum."""
    str_day = _block("15/12/2026", list_rows=[STR_CATEGORY, STR_TOTAL])
    with pytest.raises(ValueError, match="stock day 15/12/2026 2 times"):
        _parse(str_day + str_day)


def test_parse_stock_by_does_not_take_a_starred_total_for_a_total() -> None:
    """``*Total do dia`` never appears live (six cuts, 55 days each); if it did, it is no total."""
    str_starred = _row("<b>*Total do dia</b>", "1,00", "2,00", "3,00")
    with pytest.raises(ValueError, match="has 2 categories and 0"):
        _parse(_block("15/12/2026", list_rows=[STR_CATEGORY, str_starred]))


def test_read_stock_by_evicts_a_page_that_does_not_decode(
    *, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A page the codec refuses is deleted like any refused page (``latin-1`` never fails)."""
    monkeypatch.setattr("opendata_debenturescombr.stock_by.STR_SND_ENCODING", "ascii")
    path_page = _bad_page(tmp_path, str_old="Mercado", str_new="Mercádo")
    with pytest.raises(UnicodeDecodeError):
        _read_cached(tmp_path)
    assert not path_page.exists()
