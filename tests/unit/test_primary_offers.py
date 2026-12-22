"""Unit tests for the SND primary-offer reader (fixture-backed, no network)."""

from datetime import date
from decimal import Decimal
from pathlib import Path
import shutil

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_PRIMARY_OFFERS,
    STR_FIRST_LABEL_PRIMARY_OFFERS,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr.primary_offers import URL_PRIMARY_OFFERS, read_primary_offers


PATH_FIXTURE = (
    Path(__file__).parent.parent / "fixtures" / "primary_offers" / "volumeporperiodo_e.txt"
)
DT_DAY = date(2026, 12, 21)
DT_START = date(2026, 12, 1)
DT_END = date(2026, 12, 17)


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


def _download_without_a_code(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Serve the fixture with the first debenture's code and CVM date blanked.

    Parameters
    ----------
    str_url : str
        Ignored.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    int_timeout_s : int
        Ignored.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the altered fixture.
    """
    bytes_raw = PATH_FIXTURE.read_bytes().replace(b"\nASBA11\t", b"\n\t")
    path_dest.write_bytes(bytes_raw.replace(b"\t2/12/2026\t77", b"\t-\t77"))
    return path_dest


def _download_with_empty_date(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Serve the fixture with the CVM date of ``ASBA11`` replaced by ``//``.

    Parameters
    ----------
    str_url : str
        Ignored.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    int_timeout_s : int
        Ignored.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the altered fixture.
    """
    bytes_raw = PATH_FIXTURE.read_bytes().replace(b"\t2/12/2026\t77", b"\t//\t77")
    path_dest.write_bytes(bytes_raw)
    return path_dest


def _body_lines() -> list[str]:
    """Return the fixture's lines from the header on (header, debentures, total line)."""
    bytes_body = strip_preamble(
        PATH_FIXTURE.read_bytes(), str_first_label=STR_FIRST_LABEL_PRIMARY_OFFERS
    )
    return bytes_body.decode(STR_SND_ENCODING).splitlines()


@pytest.fixture
def df_offers(tmp_path: Path) -> pd.DataFrame:
    """Read the fixture through the public function.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Per-test cache directory.

    Returns
    -------
    pd.DataFrame
        The parsed offers.
    """
    return read_primary_offers(
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=_fake_download,
    )


def test_contract_matches_the_source_header() -> None:
    """The pinned contract equals the labelled header cells the real export carries."""
    assert tuple(s.strip() for s in _body_lines()[0].split("\t") if s.strip()) == (
        CONTRACT_PRIMARY_OFFERS.tuple_required
    )


def test_read_primary_offers_keeps_one_row_per_debenture(df_offers: pd.DataFrame) -> None:
    """One output row per data line (the total line is dropped), codes in source order."""
    assert df_offers["CODIGO_DO_ATIVO"].tolist() == [
        str_line.split("\t")[0] for str_line in _body_lines()[1:-1]
    ]


def test_read_primary_offers_names_columns_after_the_source(df_offers: pd.DataFrame) -> None:
    """Column names are the source labels in UPPER_SNAKE, accents dropped."""
    assert list(df_offers.columns[:7]) == [
        "CODIGO_DO_ATIVO",
        "EMISSOR",
        "SITUACAO",
        "DATA_DE_EMISSAO",
        "DATA_DE_REGISTRO_NO_SND",
        "DATA_DE_REGISTRO_NA_CVM",
        "VOLUME_EM_MOEDA_DA_EPOCA",
    ]


@pytest.mark.parametrize(
    ("str_column", "type_expected"),
    [
        ("DATA_DE_EMISSAO", date),
        ("VOLUME_EM_MOEDA_DA_EPOCA", Decimal),
        ("SITUACAO", str),
    ],
)
def test_read_primary_offers_types_the_cells(
    df_offers: pd.DataFrame, *, str_column: str, type_expected: type
) -> None:
    """Dates are ``date``, the volume ``Decimal`` (never float), status stays text."""
    assert isinstance(df_offers[str_column].iloc[0], type_expected)


def test_read_primary_offers_parses_the_decimal_comma(df_offers: pd.DataFrame) -> None:
    """``77.500.000,00`` is read as the exact decimal it writes."""
    assert df_offers["VOLUME_EM_MOEDA_DA_EPOCA"].iloc[0] == Decimal("77500000.00")


def test_read_primary_offers_reads_every_volume_exactly(df_offers: pd.DataFrame) -> None:
    """Each volume is the cell's own digits: thousands dots dropped, the comma the point."""
    assert df_offers["VOLUME_EM_MOEDA_DA_EPOCA"].tolist() == [
        Decimal(str_line.split("\t")[6].replace(".", "").replace(",", "."))
        for str_line in _body_lines()[1:-1]
    ]


def test_read_primary_offers_parses_unpadded_dates(df_offers: pd.DataFrame) -> None:
    """``1/12/2026`` (day unpadded) is read as the first of December."""
    assert df_offers["DATA_DE_EMISSAO"].iloc[0] == date(2026, 12, 1)


def test_read_primary_offers_turns_the_dash_placeholder_into_missing(
    df_offers: pd.DataFrame,
) -> None:
    """The source writes ``-`` for "not registered"; it is missing, not text."""
    assert df_offers["DATA_DE_REGISTRO_NO_SND"].isna().all()


def test_read_primary_offers_stamps_the_requested_url(df_offers: pd.DataFrame) -> None:
    """Every row carries the URL built from the requested range."""
    assert set(df_offers["url"]) == {
        URL_PRIMARY_OFFERS.format(dt_start="01%2F12%2F2026", dt_end="17%2F12%2F2026")
    }


def test_read_primary_offers_refuses_a_row_without_a_code(tmp_path: Path) -> None:
    """A debenture line whose code is blank is not silently taken for the total line."""
    with pytest.raises(ValueError, match="without a debenture code"):
        read_primary_offers(
            dt_start=DT_START,
            dt_end=DT_END,
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=_download_without_a_code,
        )


def test_read_primary_offers_rejects_an_inverted_range(tmp_path: Path) -> None:
    """A start after the end fails before any download."""
    with pytest.raises(ValueError, match="after dt_end"):
        read_primary_offers(dt_start=DT_END, dt_end=DT_START, path_cache_dir=tmp_path)


def test_read_primary_offers_reads_the_empty_date_placeholder_as_missing(tmp_path: Path) -> None:
    """The live export writes ``//`` for a debenture not yet registered with the CVM."""
    df_offers = read_primary_offers(
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=_download_with_empty_date,
    )
    assert pd.isna(df_offers.loc[0, "DATA_DE_REGISTRO_NA_CVM"])


def _download_truncated(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Serve the fixture cut off before its ``Volume Total:`` line.

    Parameters
    ----------
    str_url : str
        Ignored.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    int_timeout_s : int
        Ignored.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the truncated fixture.
    """
    bytes_raw = PATH_FIXTURE.read_bytes()
    path_dest.write_bytes(bytes_raw.split(b"\t\t\t\t\tVolume Total:")[0])
    return path_dest


def _download_html_error_page(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Serve an HTML error page where the export should be.

    Parameters
    ----------
    str_url : str
        Ignored.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    int_timeout_s : int
        Ignored.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding a page without the export's header row.
    """
    path_dest.write_bytes(b"<html><body>Service unavailable</body></html>")
    return path_dest


def _download_empty_period(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Serve the real export of a period without offers (header and total only).

    Parameters
    ----------
    str_url : str
        Ignored.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    int_timeout_s : int
        Ignored.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the empty-period fixture.
    """
    shutil.copy(PATH_FIXTURE.with_name("volumeporperiodo_e_empty.txt"), path_dest)
    return path_dest


def test_read_primary_offers_refuses_an_export_without_the_total_line(tmp_path: Path) -> None:
    """A download cut before ``Volume Total:`` is an error, not a short result."""
    with pytest.raises(ValueError, match="Volume Total"):
        read_primary_offers(
            dt_start=DT_START,
            dt_end=DT_END,
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=_download_truncated,
        )


def test_read_primary_offers_does_not_cache_a_refused_export(tmp_path: Path) -> None:
    """A truncated download is evicted, so the retry on the same day fetches a good file."""
    with pytest.raises(ValueError, match="Volume Total"):
        read_primary_offers(
            dt_start=DT_START,
            dt_end=DT_END,
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=_download_truncated,
        )
    df_retry = read_primary_offers(
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=_fake_download,
    )
    assert len(df_retry) > 0


def test_read_primary_offers_does_not_cache_an_export_without_a_header(tmp_path: Path) -> None:
    """An error page served as the export is evicted too, so the retry fetches a good file."""
    with pytest.raises(ValueError, match="header row"):
        read_primary_offers(
            dt_start=DT_START,
            dt_end=DT_END,
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=_download_html_error_page,
        )
    df_retry = read_primary_offers(
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=_fake_download,
    )
    assert len(df_retry) > 0


def test_read_primary_offers_empty_period_keeps_the_typed_dtypes(tmp_path: Path) -> None:
    """A period without offers is a zero-row frame; the date column is typed like a full one."""
    df_empty = read_primary_offers(
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=_download_empty_period,
    )
    assert (len(df_empty), df_empty["DATA_DE_EMISSAO"].dtype) == (0, object)
