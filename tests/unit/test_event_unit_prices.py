"""Unit tests for the SND event unit prices reader (fixture-backed, no network)."""

from datetime import date
from decimal import Decimal
from functools import partial
from pathlib import Path
import shutil

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import CONTRACT_EVENT_UNIT_PRICES
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr.event_unit_prices import (
    URL_EVENT_UNIT_PRICES,
    read_event_unit_prices,
)


PATH_FIXTURE = (
    Path(__file__).parent.parent / "fixtures" / "event_unit_prices" / "pudeeventos_e.txt"
)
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


def _source_lines() -> list[list[str]]:
    """Return the fixture's lines split into cells, straight from the bytes.

    Returns
    -------
    list of list of str
        The header row first, then one list of cells per data line.
    """
    bytes_body = strip_preamble(PATH_FIXTURE.read_bytes(), str_first_label="Data")
    return [
        [str_cell.strip() for str_cell in str_line.split("\t")]
        for str_line in bytes_body.decode(STR_SND_ENCODING).splitlines()
    ]


@pytest.fixture
def df_events(tmp_path: Path) -> pd.DataFrame:
    """Read the fixture through the public function.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Per-test cache directory.

    Returns
    -------
    pd.DataFrame
        The parsed export.
    """
    return read_event_unit_prices(
        dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_fake_download
    )


def test_contract_matches_the_source_header() -> None:
    """The pinned contract equals the header the real export carries (not hand-typed)."""
    assert tuple(_source_lines()[0]) == CONTRACT_EVENT_UNIT_PRICES.tuple_required


def test_read_event_unit_prices_keeps_one_row_per_event(df_events: pd.DataFrame) -> None:
    """One output row per data line of the export, assets in source order."""
    assert df_events["ATIVO"].tolist() == [list_cells[1] for list_cells in _source_lines()[1:]]


def test_read_event_unit_prices_names_columns_after_the_source(df_events: pd.DataFrame) -> None:
    """Labels become UPPER_SNAKE without accents or the doubled space."""
    assert df_events.columns.tolist()[:6] == [
        "DATA",
        "ATIVO",
        "TIPO_DE_EVENTO",
        "PU_DE_EVENTO",
        "SITUACAO",
        "LIQUIDACAO",
    ]


@pytest.mark.parametrize(
    ("str_column", "type_expected"),
    [("DATA", date), ("PU_DE_EVENTO", Decimal), ("TIPO_DE_EVENTO", str)],
)
def test_read_event_unit_prices_types_the_cells(
    df_events: pd.DataFrame, *, str_column: str, type_expected: type
) -> None:
    """The date is ``date``, the PU ``Decimal`` (never float), the event type text."""
    assert isinstance(df_events[str_column].iloc[0], type_expected)


@pytest.mark.parametrize("int_row", [0, -1])
def test_read_event_unit_prices_parses_the_decimal_comma(
    df_events: pd.DataFrame, *, int_row: int
) -> None:
    """A comma PU and a whole-number PU are read as the exact decimal the source writes."""
    str_pu = _source_lines()[1:][int_row][3]
    assert df_events["PU_DE_EVENTO"].iloc[int_row] == Decimal(str_pu.replace(",", "."))


def test_read_event_unit_prices_stamps_the_source_url(df_events: pd.DataFrame) -> None:
    """Every row carries the URL it came from."""
    assert set(df_events["url"]) == {URL_EVENT_UNIT_PRICES}


_BYTES_HEADER = (
    b"PU de Eventos - Gerado em 22/12/2026 13:54:41\r\n\r\n"
    b"Data\tAtivo\tTipo de Evento\tPU   de Evento\t Situa\xe7\xe3o\tLiquida\xe7\xe3o\r\n"
)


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


def _serve(bytes_export: bytes, *, list_urls: list[str]) -> DownloadFn:
    """Bind ``_write_export`` to fixed bytes and a URL recorder.

    Parameters
    ----------
    bytes_export : bytes
        What every download writes.
    list_urls : list of str
        Receives each requested URL.

    Returns
    -------
    DownloadFn
        The seam.
    """
    return partial(_write_export, bytes_export=bytes_export, list_urls=list_urls)


def _read_bytes(bytes_export: bytes, *, path_cache_dir: Path) -> pd.DataFrame:
    """Read an export served from fixed bytes through the public function.

    Parameters
    ----------
    bytes_export : bytes
        The export the fake download writes.
    path_cache_dir : pathlib.Path
        Per-test cache directory.

    Returns
    -------
    pd.DataFrame
        The parsed export.
    """
    return read_event_unit_prices(
        dt_reference=DT_DAY,
        path_cache_dir=path_cache_dir,
        fn_download=_serve(bytes_export, list_urls=[]),
    )


def test_read_event_unit_prices_requests_the_literal_url(tmp_path: Path) -> None:
    """The download asks for the pinned endpoint, exactly once."""
    list_urls: list[str] = []
    read_event_unit_prices(
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=_serve(PATH_FIXTURE.read_bytes(), list_urls=list_urls),
    )
    assert list_urls == [
        "https://www.debentures.com.br/exploreosnd/consultaadados/eventosfinanceiros/"
        "pudeeventos_e.asp"
    ]


def test_read_event_unit_prices_reuses_the_day_cache(tmp_path: Path) -> None:
    """A second read on the same day does not download again."""
    list_urls: list[str] = []
    fn_download = _serve(PATH_FIXTURE.read_bytes(), list_urls=list_urls)
    read_event_unit_prices(dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=fn_download)
    read_event_unit_prices(dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=fn_download)
    assert len(list_urls) == 1


def test_read_event_unit_prices_refreshes_when_the_cache_is_bypassed(tmp_path: Path) -> None:
    """``bool_use_cache=False`` downloads even when the day is cached."""
    list_urls: list[str] = []
    fn_download = _serve(PATH_FIXTURE.read_bytes(), list_urls=list_urls)
    read_event_unit_prices(dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=fn_download)
    read_event_unit_prices(
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        bool_use_cache=False,
        fn_download=fn_download,
    )
    assert len(list_urls) == 2


def test_read_event_unit_prices_rejects_a_cut_off_export_and_evicts_it(tmp_path: Path) -> None:
    """A last line without its line break raises, and the retry downloads again."""
    bytes_cut = PATH_FIXTURE.read_bytes().rstrip(b"\r\n")
    with pytest.raises(ValueError, match="cut off"):
        _read_bytes(bytes_cut, path_cache_dir=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_event_unit_prices_evicts_an_export_with_a_malformed_date(tmp_path: Path) -> None:
    """A date of another shape raises and leaves nothing cached."""
    bytes_bad = _BYTES_HEADER + b"2026-12-21\tAEGPB1\tJuros\t38,14\tRegistrado\tX\t\r\n"
    with pytest.raises(ValueError, match="time data"):
        _read_bytes(bytes_bad, path_cache_dir=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_event_unit_prices_turns_blank_and_dash_cells_into_missing(tmp_path: Path) -> None:
    """A blank PU and a ``-`` settlement are missing, not text."""
    bytes_missing = _BYTES_HEADER + b"21/12/2026\tAEGPB1\tJuros\t \tRegistrado\t-\t\r\n"
    df_missing = _read_bytes(bytes_missing, path_cache_dir=tmp_path)
    assert df_missing[["PU_DE_EVENTO", "LIQUIDACAO"]].isna().all(axis=None)


def test_read_event_unit_prices_accepts_unpadded_dates(tmp_path: Path) -> None:
    """The source writes ``1/2/2001`` without zero padding."""
    bytes_old = _BYTES_HEADER + b"1/2/2001\tFIBL13\tRepactua\xe7\xe3o\t10000\tExclu\xeddo\tX\t\r\n"
    df_old = _read_bytes(bytes_old, path_cache_dir=tmp_path)
    assert df_old["DATA"].iloc[0] == date(2001, 2, 1)


@pytest.mark.parametrize("bytes_tail", [b"", b"\r\n\r\n"])
def test_read_event_unit_prices_types_the_columns_of_a_header_only_export(
    *, df_events: pd.DataFrame, tmp_path: Path, bytes_tail: bytes
) -> None:
    """A header-only export is no error: zero rows, the populated dtypes."""
    df_empty = _read_bytes(_BYTES_HEADER + bytes_tail, path_cache_dir=tmp_path / "empty")
    assert df_empty.dtypes.to_dict() == df_events.dtypes.to_dict()
