"""Unit tests for the SND per-asset history readers (fixture-backed, no network)."""

from collections.abc import Callable
from datetime import date
from functools import partial
from pathlib import Path
import re

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import CONTRACT_DEFAULTS
from opendata_debenturescombr._internal.utils.register_history_frame import (
    parse_defaults,
)
from opendata_debenturescombr.register_history import (
    URL_DAILY_JOURNAL,
    URL_DEFAULTS,
    read_daily_journal,
    read_defaults,
    read_renegotiations,
)


PATH_FIXTURES = Path(__file__).parent.parent / "fixtures" / "register_history"
DT_DAY = date(2026, 12, 21)
DT_START = date(2000, 1, 1)
BYTES_BODY_MARK = b'class="Tab10333333">'


def _copy_fixture(str_url: str, *, str_name: str, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Stand in for the HTTP seam by copying one trimmed real fixture.

    Parameters
    ----------
    str_url : str
        Ignored; the fixture is served whatever the URL.
    str_name : str
        File name under ``tests/fixtures/register_history``.
    path_dest : pathlib.Path
        Where the caller wants the bytes.
    int_timeout_s : int
        Ignored.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the fixture.
    """
    path_dest.write_bytes((PATH_FIXTURES / str_name).read_bytes())
    return path_dest


def _forbidden_download(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Fail the test, with an error other than ``ValueError``, if the seam is reached.

    Parameters
    ----------
    str_url : str
        The URL that should never be fetched.
    path_dest : pathlib.Path
        Ignored.
    int_timeout_s : int
        Ignored.

    Raises
    ------
    OSError
        Always.
    """
    raise OSError(f"download must not run for {str_url!r}")


def _read(str_name: str, *, tmp_path: Path, fn_read: Callable[..., pd.DataFrame]) -> pd.DataFrame:
    """Read one fixture through a public history reader.

    Parameters
    ----------
    str_name : str
        Fixture file name.
    tmp_path : pathlib.Path
        Per-test cache directory.
    fn_read : Callable
        ``read_defaults`` or ``read_renegotiations``.

    Returns
    -------
    pd.DataFrame
        The parsed frame.
    """
    return fn_read(
        dt_start=DT_START,
        dt_end=DT_DAY,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_copy_fixture, str_name=str_name),
    )


@pytest.fixture
def df_defaults(tmp_path: Path) -> pd.DataFrame:
    """Defaults read from the trimmed real page.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Per-test cache directory.

    Returns
    -------
    pd.DataFrame
        The parsed defaults.
    """
    return _read("inadimplencias_r.html", tmp_path=tmp_path, fn_read=read_defaults)


@pytest.fixture
def df_renegotiations(tmp_path: Path) -> pd.DataFrame:
    """Renegotiations read from the trimmed real page.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Per-test cache directory.

    Returns
    -------
    pd.DataFrame
        The parsed renegotiations.
    """
    return _read("repactuacoes_r.html", tmp_path=tmp_path, fn_read=read_renegotiations)


@pytest.fixture
def df_journal() -> pd.DataFrame:
    """Journal read from the real export of one asset.

    Returns
    -------
    pd.DataFrame
        The parsed journal.
    """
    return read_daily_journal(
        "SBSP13", fn_download=partial(_copy_fixture, str_name="diario_e.txt")
    )


def test_read_defaults_keeps_one_row_per_asset_line(df_defaults: pd.DataFrame) -> None:
    """One row per asset line of the page body (the date-only rows are not assets)."""
    bytes_body = (PATH_FIXTURES / "inadimplencias_r.html").read_bytes().split(BYTES_BODY_MARK)[1]
    assert len(df_defaults) == bytes_body.count(b'<td width="13">')


def test_read_defaults_carries_the_date_to_every_asset_under_it(df_defaults: pd.DataFrame) -> None:
    """Two assets listed under 01/04/2001 both take that date."""
    assert df_defaults["INFERIDO_DATA"].tolist().count(date(2001, 4, 1)) == 2


def test_read_defaults_names_the_source_columns(df_defaults: pd.DataFrame) -> None:
    """Columns are the source labels in UPPER_SNAKE, the unlabelled date inferred."""
    assert list(df_defaults.columns[:4]) == [
        "INFERIDO_DATA",
        "ATIVO",
        "MOTIVO",
        "INFERIDO_CODIGO_DO_ATIVO",
    ]


def test_read_defaults_splits_the_code_after_the_last_dash(df_defaults: pd.DataFrame) -> None:
    """``COMPANHIA LORENZ - LORZ12`` yields the code ``LORZ12``."""
    assert df_defaults["INFERIDO_CODIGO_DO_ATIVO"].iloc[0] == "LORZ12"


def test_read_defaults_stamps_the_query_url(df_defaults: pd.DataFrame) -> None:
    """Every row carries the URL it was read from, query included."""
    assert df_defaults["url"].str.startswith(URL_DEFAULTS + "?op_exc=True").all()


def test_read_defaults_no_answer_page_is_an_empty_frame(tmp_path: Path) -> None:
    """The source's "Não existe resposta" page reads as zero rows."""
    assert _read("inadimplencias_r_vazio.html", tmp_path=tmp_path, fn_read=read_defaults).empty


def test_parse_defaults_rejects_a_changed_header() -> None:
    """A page whose header labels differ from the contract raises."""
    bytes_page = (PATH_FIXTURES / "inadimplencias_r.html").read_bytes()
    bytes_page = bytes_page.replace(b"Motivo", b"Razao")
    with pytest.raises(ValueError, match="labels changed"):
        parse_defaults(bytes_page, cls_contract=CONTRACT_DEFAULTS)


def test_read_renegotiations_keeps_one_row_per_table_row(df_renegotiations: pd.DataFrame) -> None:
    """One row per ``repactuacoes_d.aspx`` link of the page, the row's date cell."""
    bytes_page = (PATH_FIXTURES / "repactuacoes_r.html").read_bytes()
    assert len(df_renegotiations) == bytes_page.count(b"repactuacoes_d.aspx")


def test_read_renegotiations_types_the_date(df_renegotiations: pd.DataFrame) -> None:
    """The first renegotiation date is the page's ``01/02/2000``."""
    assert df_renegotiations["DATA_DE_REPACTUACAO"].iloc[0] == date(2000, 2, 1)


def test_read_renegotiations_keeps_the_resolution_text(df_renegotiations: pd.DataFrame) -> None:
    """``DELIBERACAO`` keeps the source text, stripped."""
    assert df_renegotiations["DELIBERACAO"].iloc[0] == "RCA - 13/01/2000"


def test_read_renegotiations_collapses_the_padded_emitter(df_renegotiations: pd.DataFrame) -> None:
    """The source pads emitter names with spaces; one space is kept."""
    assert "WIEST S/A - WISA11" in df_renegotiations["ATIVO"].tolist()


def test_read_daily_journal_returns_one_row_per_entry(df_journal: pd.DataFrame) -> None:
    """One row per ``Data :`` block of the export."""
    str_text = (PATH_FIXTURES / "diario_e.txt").read_bytes().decode("latin-1")
    assert len(df_journal) == len(re.findall(r"^Data\s*:", str_text, re.MULTILINE))


def test_read_daily_journal_repeats_the_asset_fields(df_journal: pd.DataFrame) -> None:
    """The header fields (series, situation, calculation) repeat on every row."""
    assert df_journal["SITUACAO"].unique().tolist() == ["Excluído - Desbloqueado"]


def test_read_daily_journal_types_the_date(df_journal: pd.DataFrame) -> None:
    """The first entry is dated 24/03/2003."""
    assert df_journal["DATA"].iloc[0] == date(2003, 3, 24)


def test_read_daily_journal_drops_the_wrapping_quotes(df_journal: pd.DataFrame) -> None:
    """The source wraps the text in quotes; the cell holds the text only."""
    assert df_journal["TEXTO"].iloc[0].startswith("CONFORME RCA DATADA DE 12/03/2003")


def test_read_daily_journal_empty_body_is_an_empty_frame() -> None:
    """Most assets answer with a zero-byte body, which reads as zero rows."""
    assert read_daily_journal(
        "PETR26", fn_download=partial(_copy_fixture, str_name="diario_e_vazio.txt")
    ).empty


def test_read_daily_journal_stamps_the_asset_url(df_journal: pd.DataFrame) -> None:
    """The provenance URL names the asset asked for."""
    assert set(df_journal["url"]) == {f"{URL_DAILY_JOURNAL}?op_exc=&emissor=&ativo=SBSP13"}


@pytest.mark.parametrize(
    "fn_read",
    [
        partial(read_defaults, dt_start=DT_START, dt_end=DT_DAY),
        partial(read_renegotiations, dt_start=DT_START, dt_end=DT_DAY),
        read_daily_journal,
    ],
)
def test_read_rejects_a_path_like_asset_code_before_any_download(
    *, fn_read: Callable[..., pd.DataFrame]
) -> None:
    """``../../x`` raises ``ValueError``; reaching the download seam would raise ``OSError``."""
    with pytest.raises(ValueError, match=re.escape("../../x")):
        fn_read(str_asset_code="../../x", fn_download=_forbidden_download)


def _serve(str_url: str, *, bytes_body: bytes, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Stand in for the HTTP seam with a fixed body.

    Parameters
    ----------
    bytes_body : bytes
        The body to serve.
    str_url : str
        Ignored.
    path_dest : pathlib.Path
        Where the caller wants the bytes.
    int_timeout_s : int
        Ignored.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the body.
    """
    path_dest.write_bytes(bytes_body)
    return path_dest


def test_read_defaults_literal_url(tmp_path: Path) -> None:
    """The request carries the source's own query parameters, dates as dd/mm/yyyy."""
    df_read = _read("inadimplencias_r.html", tmp_path=tmp_path, fn_read=read_defaults)
    assert df_read["url"].iloc[0] == (
        "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
        "inadimplencias_r.asp?op_exc=True&emissor=&ativo=&dt_ini=01/01/2000&dt_fim=21/12/2026"
    )


@pytest.mark.parametrize("fn_read", [read_defaults, read_renegotiations])
def test_read_rejects_a_reversed_range_before_any_download(
    *, fn_read: Callable[..., pd.DataFrame]
) -> None:
    """The source answers a reversed range as "no result"; it must not look like an empty one."""
    with pytest.raises(ValueError, match="precedes"):
        fn_read(dt_start=DT_DAY, dt_end=DT_START, fn_download=_forbidden_download)


@pytest.mark.parametrize("fn_read", [read_defaults, read_renegotiations])
def test_read_evicts_the_cached_page_on_a_layout_change(
    *, fn_read: Callable[..., pd.DataFrame], tmp_path: Path
) -> None:
    """A page that fails the contract is deleted so the next call downloads again."""
    str_name = "inadimplencias_r.html" if fn_read is read_defaults else "repactuacoes_r.html"
    bytes_page = (PATH_FIXTURES / str_name).read_bytes().replace(b"Motivo", b"Razao")
    bytes_page = bytes_page.replace("Deliberação".encode("latin-1"), b"Razao")
    with pytest.raises(ValueError, match="labels changed"):
        fn_read(
            dt_start=DT_START,
            dt_end=DT_DAY,
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_serve, bytes_body=bytes_page),
        )
    assert not list(tmp_path.rglob("snd-*"))


def test_read_defaults_header_without_body_rows_raises(tmp_path: Path) -> None:
    """A matching header with no body rows means the layout changed, not "no data"."""
    bytes_page = (PATH_FIXTURES / "inadimplencias_r.html").read_bytes()
    bytes_page = bytes_page.replace(b"Tab10333333", b"Renamed")
    with pytest.raises(ValueError, match="no body rows"):
        read_defaults(
            dt_start=DT_START,
            dt_end=DT_DAY,
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_serve, bytes_body=bytes_page),
        )


def test_read_renegotiations_returns_the_requested_asset_only(tmp_path: Path) -> None:
    """A different asset than the one asked for raises (the match is case-insensitive)."""
    with pytest.raises(ValueError, match="source returned"):
        read_renegotiations(
            dt_start=DT_START,
            dt_end=DT_DAY,
            str_asset_code="ZZZZ99",
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_copy_fixture, str_name="repactuacoes_r.html"),
        )


def test_read_daily_journal_asset_match_ignores_case() -> None:
    """``sbsp13`` asks for the asset the export names ``SBSP13``."""
    df_read = read_daily_journal(
        "sbsp13", fn_download=partial(_copy_fixture, str_name="diario_e.txt")
    )
    assert not df_read.empty


def test_read_daily_journal_rejects_another_asset() -> None:
    """An export for a different asset than the one asked for raises."""
    with pytest.raises(ValueError, match="source returned"):
        read_daily_journal("PETR26", fn_download=partial(_copy_fixture, str_name="diario_e.txt"))


def test_read_daily_journal_keeps_a_data_line_inside_the_text() -> None:
    """Free text starting with ``Data:`` does not cut the entry short."""
    bytes_export = (
        b"Diario\r\n\r\nAtivo     :\tABCD11\r\n"
        b"S\xe9rie     :\t001\tSitua\xe7\xe3o  :\tX\tCrit\xe9rio de C\xe1lculo :\tY\r\n\r\n"
        b'Data      :\t01/02/2003\r\nTexto     :\r\n"linha um\r\nData: nao e cabecalho\r\n'
        b'fim"\r\n'
    )
    df_read = read_daily_journal("ABCD11", fn_download=partial(_serve, bytes_body=bytes_export))
    assert df_read["TEXTO"].tolist() == ["linha um\r\nData: nao e cabecalho\r\nfim"]


def test_read_daily_journal_keeps_a_0x85_byte_inside_the_text() -> None:
    """A latin-1 ``0x85`` is a character of the text, never trimmed away as whitespace."""
    bytes_export = (
        b"Diario\r\n\r\nAtivo     :\tABCD11\r\n"
        b"S\xe9rie     :\t001\tSitua\xe7\xe3o  :\tX\tCrit\xe9rio de C\xe1lculo :\tY\r\n\r\n"
        b'Data      :\t01/02/2003\r\nTexto     :\r\n"\x85fim"\r\n'
    )
    df_read = read_daily_journal("ABCD11", fn_download=partial(_serve, bytes_body=bytes_export))
    assert df_read["TEXTO"].iloc[0] == "\x85fim"


def test_read_daily_journal_malformed_entry_raises() -> None:
    """A ``Data`` line the entry pattern cannot parse is refused, never dropped."""
    bytes_export = (
        b"Diario\r\n\r\nAtivo     :\tABCD11\r\n"
        b"S\xe9rie     :\t001\tSitua\xe7\xe3o  :\tX\tCrit\xe9rio de C\xe1lculo :\tY\r\n\r\n"
        b'Data      :\t01/02/2003\r\nTexto     :\r\n"ok"\r\n'
        b'Data      :\t\r\nTexto     :\r\n"sem data"\r\n'
    )
    with pytest.raises(ValueError, match="do not match"):
        read_daily_journal("ABCD11", fn_download=partial(_serve, bytes_body=bytes_export))


def _stray_close(bytes_page: bytes) -> bytes:
    """Append a closing ``</table>`` no table opened."""
    return bytes_page + b"</table>"


def _nested_table(bytes_page: bytes) -> bytes:
    """Open a row of the body table and put another table inside it."""
    return bytes_page.replace(
        b'class="Tab10333333">',
        b'class="Tab10333333"><tr><td><table class="Z"><tr><td>x</td></tr></table></td></tr>',
        1,
    )


def _cut_inside_table(bytes_page: bytes) -> bytes:
    """Cut the page after the last complete row, before its table closes."""
    return bytes_page[: bytes_page.rindex(b"</tr>") + len(b"</tr>")]


def _blank_first_date(bytes_page: bytes) -> bytes:
    """Empty the first date of the body table."""
    bytes_head, bytes_mark, bytes_body = bytes_page.partition(BYTES_BODY_MARK)
    bytes_tail = re.sub(rb">\s*\d\d/\d\d/\d{4}\s*<", b"><", bytes_body, count=1)
    return bytes_head + bytes_mark + bytes_tail


@pytest.mark.parametrize(
    ("fn_read", "str_name"),
    [(read_defaults, "inadimplencias_r.html"), (read_renegotiations, "repactuacoes_r.html")],
)
@pytest.mark.parametrize(
    "fn_break", [_stray_close, _nested_table, _cut_inside_table, _blank_first_date]
)
def test_read_refuses_and_evicts_a_structurally_broken_page(
    *,
    fn_read: Callable[..., pd.DataFrame],
    str_name: str,
    fn_break: Callable[[bytes], bytes],
    tmp_path: Path,
) -> None:
    """Broken markup or a blank date raises ``ValueError`` and leaves no cached page."""
    bytes_page = fn_break((PATH_FIXTURES / str_name).read_bytes())
    with pytest.raises(ValueError, match="."):
        fn_read(
            dt_start=DT_START,
            dt_end=DT_DAY,
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_serve, bytes_body=bytes_page),
        )
    assert not list(tmp_path.rglob("snd-*"))
