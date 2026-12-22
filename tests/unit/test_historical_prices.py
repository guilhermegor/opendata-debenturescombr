"""Unit tests for the SND historical unit price reader (fixture-backed, no network)."""

from datetime import date
from decimal import Decimal
from functools import partial
from pathlib import Path
import shutil

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import CONTRACT_HISTORICAL_PRICES
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn
from opendata_debenturescombr._internal.utils.snd_export import (
    STR_SND_ENCODING,
    strip_footer,
    strip_preamble,
)
from opendata_debenturescombr.historical_prices import (
    URL_HISTORICAL_PRICES,
    read_historical_prices,
)


PATH_FIXTURE = (
    Path(__file__).parent.parent / "fixtures" / "historical_prices" / "puhistorico_e.txt"
)
DT_START = date(2025, 12, 15)
DT_END = date(2025, 12, 19)


def _fixture_lines() -> list[str]:
    """Return the fixture's header and data lines, preamble stripped.

    Returns
    -------
    list of str
        Header first, then one line per data row.
    """
    bytes_body = strip_footer(
        strip_preamble(PATH_FIXTURE.read_bytes(), str_first_label="Data do PU"),
        str_footer_label="Valores expressos",
    )
    return [
        str_line
        for str_line in bytes_body.decode(STR_SND_ENCODING).splitlines()
        if str_line.strip()
    ]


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


@pytest.fixture
def df_prices(tmp_path: Path) -> pd.DataFrame:
    """Read the fixture through the public function.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Per-test cache directory.

    Returns
    -------
    pd.DataFrame
        The parsed prices.
    """
    return read_historical_prices(
        dt_start=DT_START, dt_end=DT_END, path_cache_dir=tmp_path, fn_download=_fake_download
    )


def test_contract_matches_the_source_header() -> None:
    """The pinned contract equals the header the real export carries (not hand-typed)."""
    list_labels = [str_cell.strip() for str_cell in _fixture_lines()[0].split("\t")]
    assert tuple(list_labels[:-1]) == CONTRACT_HISTORICAL_PRICES.tuple_required


def test_read_historical_prices_keeps_one_row_per_line(df_prices: pd.DataFrame) -> None:
    """One output row per data line of the export, assets in source order."""
    assert df_prices["ATIVO"].tolist() == [
        str_line.split("\t")[1].strip() for str_line in _fixture_lines()[1:]
    ]


def test_read_historical_prices_names_columns_after_the_source(df_prices: pd.DataFrame) -> None:
    """Columns are the source labels in UPPER_SNAKE, then the provenance columns."""
    assert df_prices.columns.tolist()[:8] == [
        "DATA_DO_PU",
        "ATIVO",
        "VALOR_NOMINAL",
        "JUROS",
        "PREMIO",
        "PRECO_UNITARIO",
        "CRITERIO_DE_CALCULO",
        "SITUACAO",
    ]


@pytest.mark.parametrize(
    ("str_column", "type_expected"),
    [("DATA_DO_PU", date), ("PRECO_UNITARIO", Decimal), ("ATIVO", str)],
)
def test_read_historical_prices_types_the_cells(
    df_prices: pd.DataFrame, *, str_column: str, type_expected: type
) -> None:
    """The date is ``date``, prices ``Decimal`` (never float), codes stay text."""
    assert isinstance(df_prices[str_column].iloc[0], type_expected)


def test_read_historical_prices_parses_the_decimal_comma(df_prices: pd.DataFrame) -> None:
    """``1.088,263837`` is read as the exact decimal it writes."""
    assert df_prices["PRECO_UNITARIO"].iloc[0] == Decimal("1088.263837")


def test_read_historical_prices_turns_the_dash_placeholder_into_missing(
    df_prices: pd.DataFrame,
) -> None:
    """The source writes ``-`` for "not applicable"; it is missing, not text."""
    assert pd.isna(df_prices["PREMIO"].iloc[0])


def test_read_historical_prices_stamps_the_range_url(df_prices: pd.DataFrame) -> None:
    """Every row carries the URL of the range it came from."""
    assert set(df_prices["url"]) == {
        URL_HISTORICAL_PRICES.format(dt_start=DT_START, dt_end=DT_END)
    }


def test_read_historical_prices_rejects_an_inverted_range(tmp_path: Path) -> None:
    """An end before the start fails before any download."""
    with pytest.raises(ValueError, match="precedes"):
        read_historical_prices(
            dt_start=DT_END, dt_end=DT_START, path_cache_dir=tmp_path, fn_download=_fake_download
        )


def test_read_historical_prices_ignores_the_footer_legend(df_prices: pd.DataFrame) -> None:
    """The free-text legend closing the real export is no data row."""
    assert not df_prices["ATIVO"].str.startswith("Valores").any()


def test_read_historical_prices_reads_the_premium_exactly(df_prices: pd.DataFrame) -> None:
    """A premium written with a decimal comma keeps every digit the source wrote."""
    str_raw = next(s for s in _fixture_lines() if s.split("\t")[1] == "TUPY15").split("\t")[4]
    ser_premium = df_prices.loc[df_prices["ATIVO"] == "TUPY15", "PREMIO"]
    assert ser_premium.iloc[0] == Decimal(str_raw.replace(",", "."))


def _write_export(
    str_url: str,
    *,
    path_dest: Path,
    int_timeout_s: int = 0,
    bytes_export: bytes,
    list_urls: list[str],
) -> Path:
    """Stand in for the HTTP seam: record the URL and write fixed bytes.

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


def test_read_historical_prices_requests_the_literal_range_url(tmp_path: Path) -> None:
    """The query carries the range as dd/mm/yyyy, start before end."""
    list_urls: list[str] = []
    read_historical_prices(
        dt_start=DT_START,
        dt_end=DT_END,
        path_cache_dir=tmp_path,
        fn_download=_serve(PATH_FIXTURE.read_bytes(), list_urls=list_urls),
    )
    assert "dt_ini=15/12/2025&dt_fim=19/12/2025" in list_urls[0]


def test_read_historical_prices_rejects_a_cut_off_export_and_evicts_it(tmp_path: Path) -> None:
    """Rows without the closing legend raise, and the retry downloads again."""
    bytes_cut = PATH_FIXTURE.read_bytes().split(b"Valores expressos")[0]
    with pytest.raises(ValueError, match="cut off"):
        read_historical_prices(
            dt_start=DT_START,
            dt_end=DT_END,
            path_cache_dir=tmp_path,
            fn_download=_serve(bytes_cut, list_urls=[]),
        )
    assert not list(tmp_path.glob("*.txt"))


def test_read_historical_prices_types_the_columns_of_an_empty_period(
    *, tmp_path: Path, df_prices: pd.DataFrame
) -> None:
    """A header-only export (weekend, holiday) is no error: zero rows, the populated dtypes."""
    bytes_empty = (
        b"PU Hist\xf3rico - Gerado em 22/12/2026 11:22:14\r\n\r\n"
        + "\t".join(CONTRACT_HISTORICAL_PRICES.tuple_required).encode(STR_SND_ENCODING)
        + b"\t\r\n"
    )
    df_empty = read_historical_prices(
        dt_start=DT_START,
        dt_end=DT_START,
        path_cache_dir=tmp_path,
        fn_download=_serve(bytes_empty, list_urls=[]),
    )
    assert df_empty.dtypes.to_dict() == df_prices.dtypes.to_dict()


def test_read_historical_prices_accepts_blank_lines_after_the_header_of_an_empty_period(
    tmp_path: Path,
) -> None:
    """Blank lines after the header are not data rows, so no legend is owed."""
    bytes_empty = (
        b"PU Hist\xf3rico - Gerado em 22/12/2026 11:22:14\r\n\r\n"
        + "\t".join(CONTRACT_HISTORICAL_PRICES.tuple_required).encode(STR_SND_ENCODING)
        + b"\t\r\n\r\n\r\n"
    )
    df_empty = read_historical_prices(
        dt_start=DT_START,
        dt_end=DT_START,
        path_cache_dir=tmp_path,
        fn_download=_serve(bytes_empty, list_urls=[]),
    )
    assert df_empty.empty
