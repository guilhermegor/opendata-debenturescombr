"""Unit tests for the SND per-asset history readers (fixture-backed, no network)."""

from collections.abc import Callable
from datetime import date, datetime
from functools import partial, partialmethod
from pathlib import Path
import re

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import CONTRACT_DEFAULTS
from opendata_debenturescombr._internal.utils.register_history_frame import (
    _TableCollector,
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
BYTES_NOTICE_TRAP = (
    b'<script>var s = "N\xe3o existe resposta";</script><!-- N\xe3o existe resposta -->'
)


def _record_unlink(
    path_self: Path,
    *,
    missing_ok: bool = False,
    list_seen: list[tuple[str, bool]],
    fn_unlink: Callable[..., None],
) -> None:
    """Append ``(file name, existed)`` for one ``Path.unlink`` call, then delete as usual.

    Parameters
    ----------
    path_self : pathlib.Path
        The file being unlinked.
    missing_ok : bool
        Passed on to the real ``unlink``.
    list_seen : list[tuple[str, bool]]
        Where the call is recorded.
    fn_unlink : Callable
        The real ``Path.unlink``.
    """
    list_seen.append((path_self.name, path_self.exists()))
    fn_unlink(path_self, missing_ok=missing_ok)


@pytest.fixture
def list_unlinks(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, bool]]:
    """Record every ``Path.unlink`` call as ``(file name, existed)``.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Patches ``Path.unlink`` for the test.

    Returns
    -------
    list[tuple[str, bool]]
        The calls made so far, filled while the test runs.
    """
    list_seen: list[tuple[str, bool]] = []
    monkeypatch.setattr(
        Path,
        "unlink",
        partialmethod(_record_unlink, list_seen=list_seen, fn_unlink=Path.unlink),
    )
    return list_seen


def _assert_evicted(list_unlinks: list[tuple[str, bool]], *, tmp_path: Path) -> None:
    """Assert the cached ``snd-*.html`` page existed, was removed once, and is gone.

    The ``.part`` staging file the cache also unlinks is ignored.

    Parameters
    ----------
    list_unlinks : list[tuple[str, bool]]
        The ``list_unlinks`` fixture.
    tmp_path : pathlib.Path
        The cache directory of the test.
    """
    list_pages = [
        bool_seen
        for str_name, bool_seen in list_unlinks
        if str_name.startswith("snd-") and str_name.endswith(".html")
    ]
    assert list_pages == [True]
    assert not list(tmp_path.rglob("snd-*"))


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
    *, fn_read: Callable[..., pd.DataFrame], tmp_path: Path, list_unlinks: list[tuple[str, bool]]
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
    _assert_evicted(list_unlinks, tmp_path=tmp_path)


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


def _in_body(bytes_page: bytes, *, fn_edit: Callable[[bytes], bytes]) -> bytes:
    """Apply an edit to the body table only (the part after its opening tag)."""
    bytes_head, bytes_mark, bytes_body = bytes_page.partition(BYTES_BODY_MARK)
    return bytes_head + bytes_mark + fn_edit(bytes_body)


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
    """Cut the page after the last complete row of the result table, before it closes."""
    return _in_body(
        bytes_page,
        fn_edit=lambda bytes_body: bytes_body[
            : bytes_body.rindex(b"</tr>", 0, bytes_body.index(b"</table>")) + len(b"</tr>")
        ],
    )


def _blank_first_date(bytes_page: bytes) -> bytes:
    """Empty the first date of the body table."""
    return _in_body(
        bytes_page,
        fn_edit=lambda bytes_body: re.sub(rb">\s*\d\d/\d\d/\d{4}\s*<", b"><", bytes_body, count=1),
    )


def _missing_row_close(bytes_page: bytes) -> bytes:
    """Drop the first ``</tr>`` of the body table, so the next ``<tr>`` opens inside a row."""
    return _in_body(bytes_page, fn_edit=lambda bytes_body: bytes_body.replace(b"</tr>", b"", 1))


def _missing_row_open(bytes_page: bytes) -> bytes:
    """Drop the first ``<tr>`` of the body table, leaving its cells without a row."""
    return _in_body(
        bytes_page, fn_edit=lambda bytes_body: re.sub(rb"<tr\b[^>]*>", b"", bytes_body, count=1)
    )


def _serve_page(
    fn_read: Callable[..., pd.DataFrame], *, bytes_page: bytes, tmp_path: Path
) -> pd.DataFrame:
    """Read a page body through a public reader, with the cache in ``tmp_path``."""
    return fn_read(
        dt_start=DT_START,
        dt_end=DT_DAY,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_serve, bytes_body=bytes_page),
    )


@pytest.mark.parametrize(
    ("fn_read", "str_name"),
    [(read_defaults, "inadimplencias_r.html"), (read_renegotiations, "repactuacoes_r.html")],
)
@pytest.mark.parametrize(
    ("fn_break", "str_match"),
    [
        (_stray_close, "not the pinned layout"),
        (_nested_table, "opened before the previous one closed"),
        (_cut_inside_table, "ended inside a table or row"),
        (_blank_first_date, "blank date"),
        (_missing_row_close, "opened before the previous one closed"),
        (_missing_row_open, "outside any row"),
    ],
)
def test_read_refuses_and_evicts_a_structurally_broken_page(
    *,
    fn_read: Callable[..., pd.DataFrame],
    str_name: str,
    fn_break: Callable[[bytes], bytes],
    str_match: str,
    tmp_path: Path,
    list_unlinks: list[tuple[str, bool]],
) -> None:
    """Broken markup or a blank date raises ``ValueError`` and leaves no cached page."""
    bytes_page = fn_break((PATH_FIXTURES / str_name).read_bytes())
    with pytest.raises(ValueError, match=str_match):
        _serve_page(fn_read, bytes_page=bytes_page, tmp_path=tmp_path)
    _assert_evicted(list_unlinks, tmp_path=tmp_path)


@pytest.mark.parametrize(
    ("fn_read", "str_name"),
    [(read_defaults, "inadimplencias_r.html"), (read_renegotiations, "repactuacoes_r.html")],
)
def test_read_ignores_the_notice_phrase_in_a_script_when_rows_exist(
    *, fn_read: Callable[..., pd.DataFrame], str_name: str, tmp_path: Path
) -> None:
    """The phrase in a script or comment never turns a page with rows into an empty frame."""
    bytes_page = (
        (PATH_FIXTURES / str_name)
        .read_bytes()
        .replace(
            b"<body",
            BYTES_NOTICE_TRAP + b"<body",
            1,
        )
    )
    df_plain = fn_read(
        dt_start=DT_START,
        dt_end=DT_DAY,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_copy_fixture, str_name=str_name),
    )
    assert len(_serve_page(fn_read, bytes_page=bytes_page, tmp_path=tmp_path / "other")) == len(
        df_plain
    )


def test_read_defaults_notice_phrase_outside_the_visible_text_is_not_a_notice(
    tmp_path: Path,
) -> None:
    """A matching header with no rows and the phrase only in a script or comment raises."""
    bytes_page = (PATH_FIXTURES / "inadimplencias_r.html").read_bytes()
    bytes_page = bytes_page.replace(b"Tab10333333", b"Renamed").replace(
        b"<body",
        BYTES_NOTICE_TRAP + b"<body",
        1,
    )
    with pytest.raises(ValueError, match="no body rows and no notice"):
        _serve_page(read_defaults, bytes_page=bytes_page, tmp_path=tmp_path)


def test_read_renegotiations_no_answer_page_is_an_empty_frame(tmp_path: Path) -> None:
    """The renegotiations "Não existe resposta" page reads as zero rows, columns kept."""
    df_read = _read("repactuacoes_r_vazio.html", tmp_path=tmp_path, fn_read=read_renegotiations)
    assert df_read.empty
    assert list(df_read.columns[:4]) == [
        "DATA_DE_REPACTUACAO",
        "ATIVO",
        "DELIBERACAO",
        "INFERIDO_CODIGO_DO_ATIVO",
    ]


def test_read_defaults_excluded_assets_filter_reaches_the_url(tmp_path: Path) -> None:
    """``bool_include_excluded=False`` asks for ``op_exc=False``; the default asks ``True``."""
    df_read = read_defaults(
        dt_start=DT_START,
        dt_end=DT_DAY,
        bool_include_excluded=False,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_copy_fixture, str_name="inadimplencias_r.html"),
    )
    assert df_read["url"].iloc[0] == (
        f"{URL_DEFAULTS}?op_exc=False&emissor=&ativo=&dt_ini=01/01/2000&dt_fim=21/12/2026"
    )


def test_read_renegotiations_literal_url(tmp_path: Path) -> None:
    """The renegotiations request carries ``op_exc=Nada`` and the dd/mm/yyyy range."""
    df_read = _read("repactuacoes_r.html", tmp_path=tmp_path, fn_read=read_renegotiations)
    assert df_read["url"].iloc[0] == (
        "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
        "repactuacoes_r.asp?op_exc=Nada&emissor=&ativo=&dt_ini=01/01/2000&dt_fim=21/12/2026"
    )


@pytest.mark.parametrize(
    ("fn_read", "str_name"),
    [(read_defaults, "inadimplencias_r.html"), (read_renegotiations, "repactuacoes_r.html")],
)
def test_read_refuses_and_evicts_dates_outside_the_requested_range(
    *,
    fn_read: Callable[..., pd.DataFrame],
    str_name: str,
    tmp_path: Path,
    list_unlinks: list[tuple[str, bool]],
) -> None:
    """A page whose dates fall before ``dt_start`` raises and leaves no cached page."""
    with pytest.raises(ValueError, match="dates outside"):
        fn_read(
            dt_start=date(2010, 1, 1),
            dt_end=DT_DAY,
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_copy_fixture, str_name=str_name),
        )
    _assert_evicted(list_unlinks, tmp_path=tmp_path)


def test_read_renegotiations_range_bounds_are_inclusive(tmp_path: Path) -> None:
    """A range whose ends are the first and last returned dates is accepted."""
    df_read = read_renegotiations(
        dt_start=date(2000, 2, 1),
        dt_end=date(2000, 12, 31),
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_copy_fixture, str_name="repactuacoes_r.html"),
    )
    assert df_read["DATA_DE_REPACTUACAO"].min() == date(2000, 2, 1)
    assert df_read["DATA_DE_REPACTUACAO"].max() <= date(2000, 12, 31)


def test_read_accepts_datetime_bounds(tmp_path: Path) -> None:
    """``datetime`` bounds (a ``date`` subclass) compare fine with the returned dates."""
    df_read = read_renegotiations(
        dt_start=datetime(2000, 1, 1),
        dt_end=datetime(2026, 12, 21),
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_copy_fixture, str_name="repactuacoes_r.html"),
    )
    assert df_read["DATA_DE_REPACTUACAO"].iloc[0] == date(2000, 2, 1)


def test_read_keeps_the_first_day_for_a_datetime_start_with_a_date_end(tmp_path: Path) -> None:
    """A ``datetime`` start late on the first returned day still keeps that day's rows."""
    df_read = read_renegotiations(
        dt_start=datetime(2000, 2, 1, 18, 0),
        dt_end=date(2000, 12, 31),
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_copy_fixture, str_name="repactuacoes_r.html"),
    )
    assert df_read["DATA_DE_REPACTUACAO"].min() == date(2000, 2, 1)


def _raise_assertion(*, str_html: str) -> None:
    """Stand in for ``HTMLParser.feed`` failing on a ``<![`` section."""
    raise AssertionError(str_html[:1])


def test_read_evicts_the_page_when_the_parser_asserts(
    *, tmp_path: Path, list_unlinks: list[tuple[str, bool]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """An ``AssertionError`` from ``HTMLParser`` becomes ``ValueError`` and evicts the page."""
    monkeypatch.setattr(
        _TableCollector, "feed", lambda cls_self, str_html: _raise_assertion(str_html=str_html)
    )
    with pytest.raises(ValueError, match="not the pinned layout"):
        _read("inadimplencias_r.html", tmp_path=tmp_path, fn_read=read_defaults)
    _assert_evicted(list_unlinks, tmp_path=tmp_path)


def test_read_defaults_refuses_a_notice_phrase_only_in_the_title(tmp_path: Path) -> None:
    """The phrase in ``<title>`` is not the notice: header, no rows and no notice raises."""
    bytes_page = (
        (PATH_FIXTURES / "inadimplencias_r.html")
        .read_bytes()
        .replace(b"Tab10333333", b"Renamed")
        .replace(b"<title>", b"<title>N\xe3o existe resposta ", 1)
    )
    with pytest.raises(ValueError, match="no body rows and no notice"):
        _serve_page(read_defaults, bytes_page=bytes_page, tmp_path=tmp_path)


def test_read_defaults_refuses_an_asset_cell_without_a_code(
    *, tmp_path: Path, list_unlinks: list[tuple[str, bool]]
) -> None:
    """An ``ATIVO`` cell lacking `` - CODE`` raises instead of becoming the asset code."""
    bytes_page = re.sub(
        rb"LORENZ\s+- LORZ12",
        b"LORENZ",
        (PATH_FIXTURES / "inadimplencias_r.html").read_bytes(),
        count=1,
    )
    with pytest.raises(ValueError, match="not EMITTER - CODE"):
        _serve_page(read_defaults, bytes_page=bytes_page, tmp_path=tmp_path)
    _assert_evicted(list_unlinks, tmp_path=tmp_path)


def test_read_renegotiations_keeps_a_0x85_byte_in_a_cell(tmp_path: Path) -> None:
    """A latin-1 ``0x85`` in an HTML cell is data, not whitespace squeezed away."""
    bytes_page = (
        (PATH_FIXTURES / "repactuacoes_r.html")
        .read_bytes()
        .replace(b"RCA - 13/01/2000", b"RCA\x85 - 13/01/2000", 1)
    )
    df_read = _serve_page(read_renegotiations, bytes_page=bytes_page, tmp_path=tmp_path)
    assert df_read["DELIBERACAO"].iloc[0] == "RCA\x85 - 13/01/2000"


_BYTES_JOURNAL_HEAD = (
    b"Diario\r\n\r\nAtivo     :\tABCD11\r\n"
    b"S\xe9rie     :\t001\tSitua\xe7\xe3o  :\tX\tCrit\xe9rio de C\xe1lculo :\tY\r\n\r\n"
)


def test_read_daily_journal_keeps_inner_quotes_verbatim() -> None:
    """``"A" e "B"`` keeps its wrapping quotes instead of becoming ``A" e "B``."""
    bytes_export = _BYTES_JOURNAL_HEAD + b'Data      :\t01/02/2003\r\nTexto     :\r\n"A" e "B"\r\n'
    df_read = read_daily_journal("ABCD11", fn_download=partial(_serve, bytes_body=bytes_export))
    assert df_read["TEXTO"].iloc[0] == '"A" e "B"'


def test_read_daily_journal_refuses_a_second_asset_block() -> None:
    """A second ``Ativo`` header would label its entries with the first asset, so it raises."""
    bytes_export = (
        _BYTES_JOURNAL_HEAD
        + b'Data      :\t01/02/2003\r\nTexto     :\r\n"um"\r\n\r\n'
        + _BYTES_JOURNAL_HEAD.replace(b"ABCD11", b"EFGH12")
        + b'Data      :\t01/03/2003\r\nTexto     :\r\n"dois"\r\n'
    )
    with pytest.raises(ValueError, match="more than one asset block"):
        read_daily_journal("ABCD11", fn_download=partial(_serve, bytes_body=bytes_export))


def test_read_daily_journal_data_tab_line_inside_the_text_fails_loudly() -> None:
    """Documented limit: a free-text line starting ``Data`` + tab reads as a header."""
    bytes_export = _BYTES_JOURNAL_HEAD + (
        b'Data      :\t01/02/2003\r\nTexto     :\r\n"linha\r\nData:\tnao e cabecalho\r\n"\r\n'
    )
    with pytest.raises(ValueError, match="do not match"):
        read_daily_journal("ABCD11", fn_download=partial(_serve, bytes_body=bytes_export))


@pytest.mark.parametrize(
    ("fn_read", "str_name"),
    [(read_defaults, "inadimplencias_r.html"), (read_renegotiations, "repactuacoes_r.html")],
)
def test_read_refuses_and_evicts_dates_after_the_upper_bound(
    *,
    fn_read: Callable[..., pd.DataFrame],
    str_name: str,
    tmp_path: Path,
    list_unlinks: list[tuple[str, bool]],
) -> None:
    """A page whose dates fall after ``dt_end`` raises and leaves no cached page."""
    with pytest.raises(ValueError, match="dates outside"):
        fn_read(
            dt_start=DT_START,
            dt_end=date(2000, 1, 2),
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_copy_fixture, str_name=str_name),
        )
    _assert_evicted(list_unlinks, tmp_path=tmp_path)


@pytest.mark.parametrize("fn_read", [read_defaults, read_renegotiations])
@pytest.mark.parametrize("bytes_blank", [b" ", b"\n\r\n "])
def test_read_refuses_a_blank_html_body_and_leaves_no_cached_page(
    *,
    fn_read: Callable[..., pd.DataFrame],
    bytes_blank: bytes,
    tmp_path: Path,
    list_unlinks: list[tuple[str, bool]],
) -> None:
    """A blank page is neither the notice nor a table, so it is not an empty frame."""
    with pytest.raises(ValueError, match="page body is blank"):
        _serve_page(fn_read, bytes_page=bytes_blank, tmp_path=tmp_path)
    _assert_evicted(list_unlinks, tmp_path=tmp_path)


@pytest.mark.parametrize(
    ("fn_read", "str_name"),
    [(read_defaults, "inadimplencias_r.html"), (read_renegotiations, "repactuacoes_r.html")],
)
def test_read_accepts_a_datetime_end_with_a_date_start(
    *, fn_read: Callable[..., pd.DataFrame], str_name: str, tmp_path: Path
) -> None:
    """Mixed ``date``/``datetime`` bounds compare as days instead of raising ``TypeError``."""
    df_read = fn_read(
        dt_start=DT_START,
        dt_end=datetime(2026, 12, 21, 15, 30),
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_copy_fixture, str_name=str_name),
    )
    assert len(df_read) > 0


@pytest.mark.parametrize("fn_read", [read_defaults, read_renegotiations])
def test_read_rejects_a_reversed_mixed_range_before_any_download(
    *, fn_read: Callable[..., pd.DataFrame]
) -> None:
    """A ``datetime`` start after a ``date`` end is the reversed-range error, not a TypeError."""
    with pytest.raises(ValueError, match="precedes"):
        fn_read(
            dt_start=datetime(2026, 12, 22, 8, 0),
            dt_end=DT_DAY,
            fn_download=_forbidden_download,
        )


def test_read_daily_journal_refuses_a_quoted_pair_that_splits_a_quoted_text() -> None:
    """A ``Data``/``Texto`` pair inside a quoted text leaves the first half's quote open."""
    bytes_export = _BYTES_JOURNAL_HEAD + (
        b'Data      :\t01/02/2003\r\nTexto     :\r\n"antes\r\n'
        b"Data      :\t05/05/2005\r\nTexto     :\r\n"
        b'depois"\r\n'
    )
    with pytest.raises(ValueError, match="dated 01/02/2003 and the next one"):
        read_daily_journal("ABCD11", fn_download=partial(_serve, bytes_body=bytes_export))


def test_read_daily_journal_unquoted_pair_in_the_text_is_split_silently() -> None:
    """Documented limit: an unquoted text holding a full pair gives an extra row, no error."""
    bytes_export = _BYTES_JOURNAL_HEAD + (
        b"Data      :\t01/02/2003\r\nTexto     :\r\nantes\r\n"
        b"Data      :\t05/05/2005\r\nTexto     :\r\n"
        b"depois\r\n"
    )
    df_read = read_daily_journal("ABCD11", fn_download=partial(_serve, bytes_body=bytes_export))
    assert list(zip(df_read["DATA"], df_read["TEXTO"], strict=True)) == [
        (date(2003, 2, 1), "antes"),
        (date(2005, 5, 5), "depois"),
    ]


def test_read_daily_journal_refuses_a_split_whose_first_half_ends_in_an_inner_quote() -> None:
    """A first half ending in a quote still has an odd quote count, so the split is caught."""
    bytes_export = _BYTES_JOURNAL_HEAD + (
        b'Data      :\t01/02/2003\r\nTexto     :\r\n"conforme "AGD"\r\n'
        b"Data      :\t05/05/2005\r\nTexto     :\r\n"
        b'depois"\r\n'
    )
    with pytest.raises(ValueError, match="dated 01/02/2003 and the next one"):
        read_daily_journal("ABCD11", fn_download=partial(_serve, bytes_body=bytes_export))


def test_read_daily_journal_keeps_an_unwrapped_text_that_starts_with_a_quote() -> None:
    """``"AGD" realizada`` opens with a quote and does not end with one, yet is one valid text."""
    bytes_export = _BYTES_JOURNAL_HEAD + (
        b'Data      :\t01/02/2003\r\nTexto     :\r\n"AGD" realizada em 10/05\r\n'
        b'Data      :\t05/05/2005\r\nTexto     :\r\n"segundo"\r\n'
    )
    df_read = read_daily_journal("ABCD11", fn_download=partial(_serve, bytes_body=bytes_export))
    assert df_read["TEXTO"].tolist() == ['"AGD" realizada em 10/05', "segundo"]


def test_read_daily_journal_split_by_two_pairs_is_silent() -> None:
    """Documented limit: a quoted text cut by two embedded pairs has no adjacent halves."""
    bytes_export = _BYTES_JOURNAL_HEAD + (
        b'Data      :\t01/02/2003\r\nTexto     :\r\n"antes\r\n'
        b"Data      :\t05/05/2005\r\nTexto     :\r\nmeio\r\n"
        b"Data      :\t06/06/2006\r\nTexto     :\r\n"
        b'depois"\r\n'
    )
    df_read = read_daily_journal("ABCD11", fn_download=partial(_serve, bytes_body=bytes_export))
    assert df_read["TEXTO"].tolist() == ['"antes', "meio", 'depois"']


def test_read_daily_journal_split_with_even_quote_counts_is_silent() -> None:
    """Documented limit: halves holding an even number of quotes are not told from valid texts."""
    bytes_export = _BYTES_JOURNAL_HEAD + (
        b'Data      :\t01/02/2003\r\nTexto     :\r\n"conforme "AGD" e "RCA\r\n'
        b"Data      :\t05/05/2005\r\nTexto     :\r\n"
        b'depois"\r\n'
    )
    df_read = read_daily_journal("ABCD11", fn_download=partial(_serve, bytes_body=bytes_export))
    assert df_read["TEXTO"].tolist() == ['"conforme "AGD" e "RCA', 'depois"']
