"""Unit tests for the SND register-exit readers (fixture-backed, no network)."""

from collections.abc import Iterator
import contextlib
from datetime import date
from decimal import Decimal
from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import shutil
import threading

import pandas as pd
import pytest

from opendata_debenturescombr import register_exits
from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_EARLY_MATURITIES,
    CONTRACT_EXCLUDED_REGISTRATIONS,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.snd_session import download_primed
from opendata_debenturescombr._internal.utils.tabular_reader import ContractError
from opendata_debenturescombr.register_exits import (
    URL_EARLY_MATURITIES,
    URL_EXCLUDED_REGISTRATIONS,
    read_early_maturities,
    read_excluded_registrations,
)


PATH_FIXTURES = Path(__file__).parent.parent / "fixtures" / "register_exits"
PATH_EARLY = PATH_FIXTURES / "vencimentosantecipados_e.txt"
PATH_EXCLUDED = PATH_FIXTURES / "registrosexcluidos_e.txt"
PATH_EXCLUDED_EMPTY = PATH_FIXTURES / "registrosexcluidos_e_empty.txt"
STR_LABEL_EARLY = "Data da Declarações"
STR_LABEL_EXCLUDED = "Data de Saída"
DT_DAY = date(2026, 12, 21)


def _copy_fixture(
    *, path_fixture: Path, list_urls: list[str], str_url: str, path_dest: Path
) -> Path:
    """Stand in for the download seam: record the URL and copy the trimmed real export.

    Parameters
    ----------
    path_fixture : pathlib.Path
        The export to serve.
    list_urls : list of str
        Receives every requested URL.
    str_url : str
        The requested URL.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the fixture.
    """
    list_urls.append(str_url)
    shutil.copy(path_fixture, path_dest)
    return path_dest


def _serve(*, path_fixture: Path, list_urls: list[str]) -> partial[Path]:
    """Build the download seam for one fixture."""
    return partial(_copy_fixture, path_fixture=path_fixture, list_urls=list_urls)


def _body_lines(*, path_fixture: Path, str_first_label: str) -> list[str]:
    """Return the fixture's lines from its header on, decoded."""
    bytes_body = strip_preamble(path_fixture.read_bytes(), str_first_label=str_first_label)
    return bytes_body.decode(STR_SND_ENCODING).splitlines()


def _data_rows(*, path_fixture: Path, str_first_label: str) -> list[list[str]]:
    """Return the fixture's data rows as stripped cells, taken from the real bytes."""
    return [
        [str_cell.strip() for str_cell in str_line.split("\t")]
        for str_line in _body_lines(path_fixture=path_fixture, str_first_label=str_first_label)[1:]
        if not str_line.startswith(("Total", "Não existe"))
    ]


def _read_early(tmp_path: Path, *, list_urls: list[str] | None = None) -> pd.DataFrame:
    """Read the early-maturity fixture through the public function."""
    return read_early_maturities(
        dt_start=date(2000, 1, 1),
        dt_end=DT_DAY,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=_serve(
            path_fixture=PATH_EARLY, list_urls=[] if list_urls is None else list_urls
        ),
    )


def _read_excluded(
    tmp_path: Path, *, path_fixture: Path = PATH_EXCLUDED, list_urls: list[str] | None = None
) -> pd.DataFrame:
    """Read an excluded-registrations fixture through the public function."""
    return read_excluded_registrations(
        dt_start=date(2020, 1, 15),
        dt_end=date(2020, 3, 1),
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=_serve(
            path_fixture=path_fixture, list_urls=[] if list_urls is None else list_urls
        ),
    )


def test_early_contract_matches_the_source_header() -> None:
    """The pinned early-maturity contract equals the real header (not hand-typed)."""
    str_header = _body_lines(path_fixture=PATH_EARLY, str_first_label=STR_LABEL_EARLY)[0]
    assert tuple(str_col.strip() for str_col in str_header.split("\t")) == (
        CONTRACT_EARLY_MATURITIES.tuple_required
    )


def test_excluded_contract_matches_the_source_header() -> None:
    """The pinned excluded-registrations contract equals the real header."""
    str_header = _body_lines(path_fixture=PATH_EXCLUDED, str_first_label=STR_LABEL_EXCLUDED)[0]
    assert tuple(str_col.strip() for str_col in str_header.split("\t")) == (
        CONTRACT_EXCLUDED_REGISTRATIONS.tuple_required
    )


def test_read_early_maturities_drops_the_total_line(tmp_path: Path) -> None:
    """One row per declaration; the closing ``Total`` line is not a row."""
    assert _read_early(tmp_path)["ATIVO"].tolist() == [
        list_cells[1]
        for list_cells in _data_rows(path_fixture=PATH_EARLY, str_first_label=STR_LABEL_EARLY)
    ]


def test_read_early_maturities_types_the_dates(tmp_path: Path) -> None:
    """Declaration and issue dates are ``date``."""
    assert isinstance(_read_early(tmp_path)["DATA_DA_DECLARACOES"].iloc[0], date)


def test_read_early_maturities_parses_the_issued_volume_as_decimal(tmp_path: Path) -> None:
    """``70.000.000,00`` is the exact ``Decimal``, never a float."""
    str_cell = _data_rows(path_fixture=PATH_EARLY, str_first_label=STR_LABEL_EARLY)[0][5]
    assert _read_early(tmp_path)["VOLUME_EMITIDO"].iloc[0] == Decimal(
        str_cell.replace(".", "").replace(",", ".")
    )


def test_read_early_maturities_names_columns_after_the_source(tmp_path: Path) -> None:
    """Source labels become UPPER_SNAKE, untranslated and without accents."""
    assert list(_read_early(tmp_path).columns[:7]) == [
        "DATA_DA_DECLARACOES",
        "ATIVO",
        "EMISSOR",
        "DATA_EMISSAO",
        "UNIDADE_MONETARIA",
        "VOLUME_EMITIDO",
        "ESTOQUE_EM_R",
    ]


def test_read_early_maturities_stamps_the_export_url(tmp_path: Path) -> None:
    """Every row carries the URL it came from."""
    assert set(_read_early(tmp_path)["url"]) == {URL_EARLY_MATURITIES}


def test_read_early_maturities_asks_with_dd_mm_aaaa_dates(tmp_path: Path) -> None:
    """The export URL carries the dates as ``dd/mm/aaaa``."""
    list_urls: list[str] = []
    _read_early(tmp_path, list_urls=list_urls)
    assert "dt_ini=01/01/2000&dt_fim=21/12/2026" in list_urls[0]


def test_read_excluded_registrations_keeps_one_row_per_asset(tmp_path: Path) -> None:
    """One output row per data line, codes in source order."""
    assert _read_excluded(tmp_path)["ATIVO"].tolist() == [
        list_cells[1]
        for list_cells in _data_rows(
            path_fixture=PATH_EXCLUDED, str_first_label=STR_LABEL_EXCLUDED
        )
    ]


def test_read_excluded_registrations_types_the_exit_date(tmp_path: Path) -> None:
    """``Data de Saída`` is a ``date``."""
    assert isinstance(_read_excluded(tmp_path)["DATA_DE_SAIDA"].iloc[0], date)


def test_read_excluded_registrations_reads_a_blank_reason_as_missing(tmp_path: Path) -> None:
    """The source leaves ``Motivo`` blank for these rows; blank is missing, not text."""
    assert _read_excluded(tmp_path)["MOTIVO"].isna().all()


def test_read_excluded_registrations_asks_by_month(tmp_path: Path) -> None:
    """The source takes ``MM/AAAA``, so the days of the dates are dropped."""
    list_urls: list[str] = []
    _read_excluded(tmp_path, list_urls=list_urls)
    assert list_urls[0] == f"{URL_EXCLUDED_REGISTRATIONS}?mes_ini=01/2020&mes_fim=03/2020"


def test_read_excluded_registrations_reads_the_notice_as_an_empty_frame(tmp_path: Path) -> None:
    """``Não existe consulta ...`` is no rows, not an error."""
    assert len(_read_excluded(tmp_path, path_fixture=PATH_EXCLUDED_EMPTY)) == 0


def test_read_excluded_registrations_keeps_the_columns_when_empty(tmp_path: Path) -> None:
    """An empty read still carries every source column, so callers can concatenate."""
    assert list(_read_excluded(tmp_path, path_fixture=PATH_EXCLUDED_EMPTY).columns[:4]) == [
        "DATA_DE_SAIDA",
        "ATIVO",
        "EMISSOR",
        "MOTIVO",
    ]


class _PrimedHandler(BaseHTTPRequestHandler):
    """Local stand-in for the SND: the export answers 500 until the priming POST set a cookie."""

    def do_POST(self) -> None:  # noqa: N802
        """Hand out the session cookie; say "no results" when the form asks for 2099."""
        bytes_form = self.rfile.read(int(self.headers["Content-Length"]))
        bytes_page = "Não existe resposta".encode("latin-1") if b"2099" in bytes_form else b"ok"
        self.send_response(200)
        self.send_header("Set-Cookie", "ASPSESSIONID=abc; path=/")
        self.send_header("Content-Length", str(len(bytes_page)))
        self.end_headers()
        self.wfile.write(bytes_page)

    def do_GET(self) -> None:  # noqa: N802
        """Serve the export only to a request carrying the cookie."""
        bool_primed = "ASPSESSIONID=abc" in self.headers.get("Cookie", "")
        bytes_body = PATH_EARLY.read_bytes() if bool_primed else b"500"
        self.send_response(200 if bool_primed else 500)
        self.send_header("Content-Length", str(len(bytes_body)))
        self.end_headers()
        self.wfile.write(bytes_body)

    def log_message(self, *args: object) -> None:  # noqa: PLR6301
        """Keep the test output quiet."""


@pytest.fixture
def str_local_base() -> Iterator[str]:
    """Run the stand-in server for one test.

    Yields
    ------
    str
        Its base URL.
    """
    cls_server = HTTPServer(("127.0.0.1", 0), _PrimedHandler)
    threading.Thread(target=cls_server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{cls_server.server_port}"
    cls_server.shutdown()
    cls_server.server_close()


@pytest.mark.allow_network
def test_download_primed_reuses_the_session_cookie(*, tmp_path: Path, str_local_base: str) -> None:
    """The export is fetched with the cookie the priming POST set (else the server says 500)."""
    path_out = download_primed(
        str_url=f"{str_local_base}/e",
        path_dest=tmp_path / "out.txt",
        str_prime_url=f"{str_local_base}/r",
        dict_prime_form={"dt_ini": "01/01/2000"},
        bytes_if_empty=b"unused",
    )
    assert path_out.read_bytes() == PATH_EARLY.read_bytes()


@pytest.mark.allow_network
def test_read_early_maturities_defaults_to_the_primed_download(
    *, tmp_path: Path, str_local_base: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no injected seam the reader primes the session, then fetches the export."""
    monkeypatch.setattr(register_exits, "URL_EARLY_MATURITIES", f"{str_local_base}/e")
    monkeypatch.setattr(register_exits, "_URL_EARLY_MATURITIES_PRIME", f"{str_local_base}/r")
    df_early = read_early_maturities(
        dt_start=date(2000, 1, 1), dt_end=DT_DAY, dt_reference=DT_DAY, path_cache_dir=tmp_path
    )
    assert len(df_early) == len(
        _data_rows(path_fixture=PATH_EARLY, str_first_label=STR_LABEL_EARLY)
    )


def test_read_early_maturities_reads_a_short_thousands_group_exactly(tmp_path: Path) -> None:
    """``719.200,00`` (one dot group) is 719200.00, not 719.2 or 71920000."""
    list_row = _data_rows(path_fixture=PATH_EARLY, str_first_label=STR_LABEL_EARLY)[4]
    assert _read_early(tmp_path)["VOLUME_EMITIDO"].iloc[4] == Decimal(
        list_row[5].replace(".", "").replace(",", ".")
    )


@pytest.mark.allow_network
def test_download_primed_writes_the_empty_export_when_the_query_has_no_results(
    *, tmp_path: Path, str_local_base: str
) -> None:
    """The source answers 500 on an empty query; the seam writes the header-only export."""
    path_out = download_primed(
        str_url=f"{str_local_base}/e",
        path_dest=tmp_path / "out.txt",
        str_prime_url=f"{str_local_base}/r",
        dict_prime_form={"dt_ini": "01/01/2099"},
        bytes_if_empty=b"header-only",
    )
    assert path_out.read_bytes() == b"header-only"


class _CutHandler(BaseHTTPRequestHandler):
    """Declare more bytes than it sends, as a connection dropped mid-body does."""

    def do_POST(self) -> None:  # noqa: N802
        """Answer the priming POST with a cookie and a page without the empty notice."""
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def do_GET(self) -> None:  # noqa: N802
        """Send 5 of the 50 declared bytes, then close."""
        self.send_response(200)
        self.send_header("Content-Length", "50")
        self.end_headers()
        self.wfile.write(b"short")
        self.close_connection = True

    def log_message(self, *args: object) -> None:  # noqa: PLR6301
        """Keep the test output quiet."""


@pytest.mark.allow_network
def test_download_primed_refuses_a_body_cut_short_of_its_content_length(tmp_path: Path) -> None:
    """A truncated export is an ``OSError``, raised before anything is written."""
    cls_server = HTTPServer(("127.0.0.1", 0), _CutHandler)
    threading.Thread(target=cls_server.serve_forever, daemon=True).start()
    str_base = f"http://127.0.0.1:{cls_server.server_port}"
    try:
        with pytest.raises(OSError, match="cut short"):
            download_primed(
                str_url=f"{str_base}/e",
                path_dest=tmp_path / "out.txt",
                str_prime_url=f"{str_base}/r",
                dict_prime_form={},
                bytes_if_empty=b"unused",
            )
    finally:
        cls_server.shutdown()
        cls_server.server_close()


def _write_bytes(*, bytes_body: bytes, str_url: str, path_dest: Path) -> Path:
    """Download seam that writes fixed bytes."""
    path_dest.write_bytes(bytes_body)
    return path_dest


def _early_header_only() -> bytes:
    """Return the synthetic export the primed download writes for an empty range."""
    return "\t".join(CONTRACT_EARLY_MATURITIES.tuple_required).encode(STR_SND_ENCODING)


def _read_early_bytes(tmp_path: Path, *, bytes_export: bytes) -> pd.DataFrame:
    """Read the early maturities from fixed export bytes."""
    return read_early_maturities(
        dt_start=date(2000, 1, 1),
        dt_end=DT_DAY,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_write_bytes, bytes_body=bytes_export),
    )


def _read_excluded_bytes(tmp_path: Path, *, bytes_export: bytes) -> pd.DataFrame:
    """Read the excluded registrations from fixed export bytes."""
    return read_excluded_registrations(
        dt_start=date(2020, 1, 1),
        dt_end=date(2020, 2, 1),
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_write_bytes, bytes_body=bytes_export),
    )


def test_read_early_maturities_empty_export_has_zero_rows(tmp_path: Path) -> None:
    """The header-only export the primed download writes for an empty range is no rows."""
    assert len(_read_early_bytes(tmp_path, bytes_export=_early_header_only())) == 0


def test_read_early_maturities_empty_export_keeps_the_date_column_typed(tmp_path: Path) -> None:
    """A zero-row frame parses its date column too, so it is ``object`` like a populated one."""
    assert (
        _read_early_bytes(tmp_path, bytes_export=_early_header_only())["DATA_EMISSAO"].dtype
        == "object"
    )


def test_read_early_maturities_empty_export_keeps_the_decimal_column_typed(
    tmp_path: Path,
) -> None:
    """A zero-row frame parses its decimal columns too."""
    assert (
        _read_early_bytes(tmp_path, bytes_export=_early_header_only())["VOLUME_EMITIDO"].dtype
        == "object"
    )


def test_read_early_maturities_unparsable_date_is_refused(tmp_path: Path) -> None:
    """A date cell of another shape raises."""
    bytes_bad = _early_header_only() + b"\r\nnot-a-date\tA\tB\t01/01/2000\tR$\t1,00\t0,00"
    with pytest.raises(ValueError):  # noqa: PT011
        _read_early_bytes(tmp_path, bytes_export=bytes_bad)


def test_read_early_maturities_unparsable_date_evicts_the_cached_export(tmp_path: Path) -> None:
    """The refused export is deleted so the next call downloads again."""
    bytes_bad = _early_header_only() + b"\r\nnot-a-date\tA\tB\t01/01/2000\tR$\t1,00\t0,00"
    with contextlib.suppress(ValueError):
        _read_early_bytes(tmp_path, bytes_export=bytes_bad)
    assert not list(tmp_path.rglob("*.txt"))


def test_read_excluded_registrations_extra_header_column_is_refused(tmp_path: Path) -> None:
    """A column the contract does not list raises instead of flowing through."""
    bytes_bad = "Data de Saída\tAtivo\tEmissor\tMotivo\tExtra\r\n".encode(STR_SND_ENCODING)
    with pytest.raises(ValueError, match="header differs"):
        _read_excluded_bytes(tmp_path, bytes_export=bytes_bad)


def test_read_excluded_registrations_extra_header_column_evicts_the_export(
    tmp_path: Path,
) -> None:
    """The export with another header is deleted from the cache."""
    bytes_bad = "Data de Saída\tAtivo\tEmissor\tMotivo\tExtra\r\n".encode(STR_SND_ENCODING)
    with contextlib.suppress(ValueError):
        _read_excluded_bytes(tmp_path, bytes_export=bytes_bad)
    assert not list(tmp_path.rglob("*.txt"))


def test_read_excluded_registrations_missing_column_is_a_contract_error(tmp_path: Path) -> None:
    """A renamed or dropped required column raises ``ContractError``."""
    bytes_bad = "Data de Saída\tAtivo\tEmissor\tRazão\r\n".encode(STR_SND_ENCODING)
    with pytest.raises(ContractError):
        _read_excluded_bytes(tmp_path, bytes_export=bytes_bad)


def test_read_excluded_registrations_missing_column_evicts_the_export(tmp_path: Path) -> None:
    """The export that failed the contract is deleted from the cache."""
    bytes_bad = "Data de Saída\tAtivo\tEmissor\tRazão\r\n".encode(STR_SND_ENCODING)
    with contextlib.suppress(ContractError):
        _read_excluded_bytes(tmp_path, bytes_export=bytes_bad)
    assert not list(tmp_path.rglob("*.txt"))


def test_read_excluded_registrations_wider_row_is_refused(tmp_path: Path) -> None:
    """A data row wider than the header raises instead of being cut."""
    bytes_bad = ("Data de Saída\tAtivo\tEmissor\tMotivo\r\n03/01/2020\tA\tB\tC\tEXTRA\r\n").encode(
        STR_SND_ENCODING
    )
    with pytest.raises(ValueError):  # noqa: PT011
        _read_excluded_bytes(tmp_path, bytes_export=bytes_bad)


def test_read_early_maturities_reversed_range_is_refused(tmp_path: Path) -> None:
    """``dt_end`` before ``dt_start`` raises."""
    with pytest.raises(ValueError, match="precedes"):
        read_early_maturities(
            dt_start=date(2020, 12, 31), dt_end=date(2020, 1, 1), path_cache_dir=tmp_path
        )


def test_read_early_maturities_reversed_range_never_downloads(tmp_path: Path) -> None:
    """The reversed range is refused before the seam is called."""
    list_urls: list[str] = []
    with contextlib.suppress(ValueError):
        read_early_maturities(
            dt_start=date(2020, 12, 31),
            dt_end=date(2020, 1, 1),
            path_cache_dir=tmp_path,
            fn_download=_serve(path_fixture=PATH_EARLY, list_urls=list_urls),
        )
    assert list_urls == []


def test_read_excluded_registrations_reversed_months_are_refused(tmp_path: Path) -> None:
    """A later start month raises."""
    with pytest.raises(ValueError, match="precedes"):
        read_excluded_registrations(
            dt_start=date(2020, 6, 1), dt_end=date(2020, 1, 31), path_cache_dir=tmp_path
        )


def test_read_excluded_registrations_days_of_one_month_are_not_reversed(tmp_path: Path) -> None:
    """The source takes months, so a later start day within the month is a valid range."""
    df_month = read_excluded_registrations(
        dt_start=date(2020, 1, 31),
        dt_end=date(2020, 1, 1),
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=_serve(path_fixture=PATH_EXCLUDED, list_urls=[]),
    )
    assert len(df_month) > 0
