"""Unit tests for the SND financial-events agenda reader (fixture-backed, no network)."""

from datetime import date
from decimal import Decimal
from functools import partial
from pathlib import Path
import shutil

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_EVENTS_AGENDA,
    STR_FIRST_LABEL_EVENTS_AGENDA,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr.events_agenda import URL_EVENTS_AGENDA, read_events_agenda


PATH_FIXTURE = Path(__file__).parent.parent / "fixtures" / "events_agenda" / "agenda_e.txt"
DT_DAY = date(2026, 12, 21)


def _fake_download(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Stand in for the HTTP seam by copying the trimmed real export.

    Parameters
    ----------
    str_url : str
        Ignored; the fixture is served whatever the URL.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    int_timeout_s : int
        Ignored.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the fixture.
    """
    shutil.copy(PATH_FIXTURE, path_dest)
    return path_dest


def _body_lines() -> list[str]:
    """Return the fixture's header and data lines, preamble stripped.

    Returns
    -------
    list[str]
        The decoded lines, header first.
    """
    bytes_body = strip_preamble(
        PATH_FIXTURE.read_bytes(), str_first_label=STR_FIRST_LABEL_EVENTS_AGENDA
    )
    return bytes_body.decode(STR_SND_ENCODING).splitlines()


@pytest.fixture
def df_agenda(tmp_path: Path) -> pd.DataFrame:
    """Read the fixture through the public function.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Per-test cache directory.

    Returns
    -------
    pd.DataFrame
        The parsed agenda.
    """
    return read_events_agenda(
        dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_fake_download
    )


def test_contract_matches_the_source_header() -> None:
    """The pinned contract equals the header the real export carries (not hand-typed)."""
    assert tuple(str_col.strip() for str_col in _body_lines()[0].split("\t")) == (
        CONTRACT_EVENTS_AGENDA.tuple_required
    )


def test_read_events_agenda_keeps_one_row_per_event(df_agenda: pd.DataFrame) -> None:
    """One output row per data line of the export, assets in source order."""
    assert df_agenda["ATIVO"].tolist() == [
        str_line.split("\t")[3].strip() for str_line in _body_lines()[1:]
    ]


def test_read_events_agenda_names_the_columns_after_the_labels(df_agenda: pd.DataFrame) -> None:
    """Accented and slashed labels become plain UPPER_SNAKE, never translated."""
    assert list(df_agenda.columns[:8]) == [
        "DATA_DO_EVENTO",
        "DATA_DO_PAGAMENTO",
        "EMISSOR",
        "ATIVO",
        "EVENTO",
        "TIPO",
        "TAXA_PERCENTUAL",
        "LIQUIDACAO",
    ]


@pytest.mark.parametrize(
    ("str_column", "type_expected"),
    [("DATA_DO_EVENTO", date), ("TAXA_PERCENTUAL", Decimal), ("EMISSOR", str)],
)
def test_read_events_agenda_types_the_cells(
    df_agenda: pd.DataFrame, *, str_column: str, type_expected: type
) -> None:
    """Dates are ``date``, the rate ``Decimal`` (never float), names stay text."""
    assert isinstance(df_agenda[str_column].iloc[0], type_expected)


def test_read_events_agenda_parses_the_decimal_comma(df_agenda: pd.DataFrame) -> None:
    """The first rate is read as the exact decimal the export writes."""
    str_rate = _body_lines()[1].split("\t")[6].strip()
    assert df_agenda["TAXA_PERCENTUAL"].iloc[0] == Decimal(str_rate.replace(",", "."))


def test_read_events_agenda_leaves_blank_settlement_missing(df_agenda: pd.DataFrame) -> None:
    """A blank cell is missing, not an empty string."""
    assert df_agenda["LIQUIDACAO"].isna().all()


def test_read_events_agenda_stamps_the_source_url(df_agenda: pd.DataFrame) -> None:
    """Every row carries the URL it came from."""
    assert set(df_agenda["url"]) == {URL_EVENTS_AGENDA}


_BYTES_HEADER = (
    b"Agenda de Eventos Financeiros - Gerado em 22/12/2026 15:50:28\r\n\r\n"
    b"Data do Evento\tData do Pagamento\tEmissor\tAtivo\tEvento\tTipo\tTaxa/Percentual"
    b"\tLiquida\xe7\xe3o\r\n"
)
_BYTES_ROW = b'23/12/2026\t24/12/2026\tACEF S.A.\tACEF13    \tJuros\t--\t1,3500\tLIQ "X\t\r\n'


def _write_export(
    str_url: str,
    *,
    path_dest: Path,
    int_timeout_s: int = 0,
    bytes_export: bytes,
    list_urls: list[str],
) -> Path:
    """Stand in for the HTTP seam by writing fixed bytes and recording the URL.

    Parameters
    ----------
    str_url : str
        Recorded in ``list_urls``.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    int_timeout_s : int
        Ignored.
    bytes_export : bytes
        What the download writes.
    list_urls : list of str
        Receives each requested URL.

    Returns
    -------
    pathlib.Path
        ``path_dest``.
    """
    list_urls.append(str_url)
    path_dest.write_bytes(bytes_export)
    return path_dest


def _read_serving(
    bytes_export: bytes, *, path_cache_dir: Path, list_urls: list[str]
) -> pd.DataFrame:
    """Read an export served from fixed bytes through the public function.

    Parameters
    ----------
    bytes_export : bytes
        What the fake download writes.
    path_cache_dir : pathlib.Path
        Per-test cache directory.
    list_urls : list of str
        Receives each requested URL.

    Returns
    -------
    pd.DataFrame
        The parsed export.
    """
    return read_events_agenda(
        dt_reference=DT_DAY,
        path_cache_dir=path_cache_dir,
        fn_download=partial(_write_export, bytes_export=bytes_export, list_urls=list_urls),
    )


def _read_bytes(bytes_export: bytes, *, path_cache_dir: Path) -> pd.DataFrame:
    """Read an export served from fixed bytes, ignoring the requested URLs.

    Parameters
    ----------
    bytes_export : bytes
        What the fake download writes.
    path_cache_dir : pathlib.Path
        Per-test cache directory.

    Returns
    -------
    pd.DataFrame
        The parsed export.
    """
    return _read_serving(bytes_export, path_cache_dir=path_cache_dir, list_urls=[])


def test_read_events_agenda_requests_the_literal_url(tmp_path: Path) -> None:
    """The download asks for the pinned endpoint, exactly once."""
    list_urls: list[str] = []
    _read_serving(PATH_FIXTURE.read_bytes(), path_cache_dir=tmp_path, list_urls=list_urls)
    assert list_urls == [
        "https://www.debentures.com.br/exploreosnd/consultaadados/eventosfinanceiros/agenda_e.asp"
    ]


def test_read_events_agenda_rejects_a_cut_off_export_and_evicts_it(tmp_path: Path) -> None:
    """A last line without its line break raises, and the retry downloads again."""
    with pytest.raises(ValueError, match="cut off"):
        _read_bytes(PATH_FIXTURE.read_bytes().rstrip(b"\r\n"), path_cache_dir=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_events_agenda_evicts_an_export_with_a_malformed_date(tmp_path: Path) -> None:
    """A date of another shape raises and leaves nothing cached."""
    bytes_bad = _BYTES_HEADER + _BYTES_ROW.replace(b"23/12/2026", b"2026-12-23")
    with pytest.raises(ValueError, match="time data"):
        _read_bytes(bytes_bad, path_cache_dir=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_events_agenda_evicts_an_html_page_served_with_status_200(tmp_path: Path) -> None:
    """An error page cached as the export is refused and removed."""
    with pytest.raises(ValueError, match="header"):
        _read_bytes(b"<html>erro</html>\r\n", path_cache_dir=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


@pytest.mark.parametrize("bytes_tail", [b"", b"\r\n\r\n"])
def test_read_events_agenda_types_the_columns_of_a_header_only_export(
    *, df_agenda: pd.DataFrame, tmp_path: Path, bytes_tail: bytes
) -> None:
    """A header-only export is no error: zero rows, the populated dtypes."""
    df_empty = _read_bytes(_BYTES_HEADER + bytes_tail, path_cache_dir=tmp_path / "empty")
    assert df_empty.dtypes.to_dict() == df_agenda.dtypes.to_dict()


def test_read_events_agenda_keeps_exact_values_and_literal_text(tmp_path: Path) -> None:
    """Dates are not swapped; ``--`` and a stray quote stay as written, as does LIQUIDACAO."""
    df_row = _read_bytes(_BYTES_HEADER + _BYTES_ROW, path_cache_dir=tmp_path)
    assert df_row.iloc[0][
        ["DATA_DO_EVENTO", "DATA_DO_PAGAMENTO", "TIPO", "TAXA_PERCENTUAL", "LIQUIDACAO"]
    ].tolist() == [date(2026, 12, 23), date(2026, 12, 24), "--", Decimal("1.3500"), 'LIQ "X']
