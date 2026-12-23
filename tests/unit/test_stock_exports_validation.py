"""Unit tests for what the SND stock export readers refuse (fixture-backed, no network)."""

from datetime import date
from functools import partial
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest

from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr.stock_exports import read_stock_by_asset, read_stock_by_period


PATH_FIXTURES = Path(__file__).parent.parent / "fixtures" / "stock_exports"
BYTES_PERIOD = (PATH_FIXTURES / "estoqueporperiodo_e.txt").read_bytes()
BYTES_ASSET = (PATH_FIXTURES / "estoqueporativo_e.txt").read_bytes()
DT_START = date(2026, 12, 1)
DT_END = date(2026, 12, 21)


def _write_bytes(
    *, str_url: str, path_dest: Path, bytes_export: bytes, list_urls: list[str]
) -> Path:
    """Stand in for the HTTP seam: record the URL and write ``bytes_export``."""
    list_urls.append(str_url)
    path_dest.write_bytes(bytes_export)
    return path_dest


def _serve_bytes(bytes_export: bytes, *, list_urls: list[str]) -> DownloadFn:
    """Build a download seam that records each URL and serves ``bytes_export``."""
    return partial(_write_bytes, bytes_export=bytes_export, list_urls=list_urls)


def _read_asset(
    bytes_export: bytes, *, path_cache_dir: Path, str_asset: str = "EPRR11"
) -> pd.DataFrame:
    """Read ``bytes_export`` through the per-asset reader, caching under ``path_cache_dir``."""
    return read_stock_by_asset(
        str_asset,
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_END,
        path_cache_dir=path_cache_dir,
        fn_download=_serve_bytes(bytes_export, list_urls=[]),
    )


def _read_period(bytes_export: bytes, *, path_cache_dir: Path) -> pd.DataFrame:
    """Read ``bytes_export`` through the per-period reader, caching under ``path_cache_dir``."""
    return read_stock_by_period(
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_END,
        path_cache_dir=path_cache_dir,
        fn_download=_serve_bytes(bytes_export, list_urls=[]),
    )


def test_read_stock_by_asset_downloads_the_literal_url(tmp_path: Path) -> None:
    """The per-asset read asks for the report's own query, with the asset code."""
    list_urls: list[str] = []
    read_stock_by_asset(
        "EPRR11",
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_END,
        path_cache_dir=tmp_path,
        fn_download=_serve_bytes(BYTES_ASSET, list_urls=list_urls),
    )
    assert list_urls == [
        "https://www.debentures.com.br/exploreosnd/consultaadados/estoque/"
        "estoqueporativo_e.asp?dt_ini=01/12/2026&dt_fim=21/12/2026&ativo=EPRR11"
        "&moeda=1&Op_exc=False&cab="
    ]


def test_read_stock_by_period_downloads_the_literal_url(tmp_path: Path) -> None:
    """The per-period read asks for the report's own query."""
    list_urls: list[str] = []
    read_stock_by_period(
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_END,
        path_cache_dir=tmp_path,
        fn_download=_serve_bytes(BYTES_PERIOD, list_urls=list_urls),
    )
    assert list_urls == [
        "https://www.debentures.com.br/exploreosnd/consultaadados/estoque/"
        "estoqueporperiodo_e.asp?moeda=1&dt_ini=01/12/2026&dt_fim=21/12/2026"
    ]


def test_read_stock_reversed_range_raises_before_any_download(tmp_path: Path) -> None:
    """The source redirects a reversed range, so both readers refuse it first."""
    mock_download = Mock(spec=download_file)
    with pytest.raises(ValueError, match="precedes"):
        read_stock_by_period(
            dt_start=DT_END, dt_end=DT_START, path_cache_dir=tmp_path, fn_download=mock_download
        )
    with pytest.raises(ValueError, match="precedes"):
        read_stock_by_asset(
            "EPRR11",
            dt_start=DT_END,
            dt_end=DT_START,
            path_cache_dir=tmp_path,
            fn_download=mock_download,
        )
    mock_download.assert_not_called()


def test_read_stock_by_period_rejects_a_cut_off_export_and_evicts_it(tmp_path: Path) -> None:
    """A last line without its line break raises, and the retry downloads again."""
    with pytest.raises(ValueError, match="cut off"):
        _read_period(BYTES_PERIOD.rstrip(b"\r\n"), path_cache_dir=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_stock_by_asset_rejects_a_cut_off_export_and_evicts_it(tmp_path: Path) -> None:
    """A last line without its line break raises, and the retry downloads again."""
    with pytest.raises(ValueError, match="cut off"):
        _read_asset(BYTES_ASSET.rstrip(b"\r\n"), path_cache_dir=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_stock_by_asset_evicts_a_changed_header(tmp_path: Path) -> None:
    """A refused header leaves nothing cached."""
    with pytest.raises(ValueError, match="header changed"):
        _read_asset(BYTES_ASSET.replace(b"Quantidade", b"Qtd", 1), path_cache_dir=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_stock_by_period_rejects_an_added_column(tmp_path: Path) -> None:
    """A sixth header label fails the header check instead of being cut."""
    bytes_bad = BYTES_PERIOD.replace(b"Total\t\r\n", b"Total\tExtra\t\r\n", 1)
    with pytest.raises(ValueError, match="header changed"):
        _read_period(bytes_bad, path_cache_dir=tmp_path)


def test_read_stock_by_period_rejects_a_row_with_data_past_the_header(tmp_path: Path) -> None:
    """A data row wider than the header raises instead of losing its extra cell."""
    bytes_bad = BYTES_PERIOD.replace(b"1.541.758.232,08", b"1.541.758.232,08\t9,00", 1)
    with pytest.raises(ValueError, match="unexpected width"):
        _read_period(bytes_bad, path_cache_dir=tmp_path)


def test_read_stock_by_period_rejects_a_short_row(tmp_path: Path) -> None:
    """A data row shorter than the header raises instead of getting missing values."""
    with pytest.raises(ValueError, match="unexpected width"):
        _read_period(BYTES_PERIOD.replace(b"\t1.541.758.232,08", b"", 1), path_cache_dir=tmp_path)


def test_read_stock_by_asset_names_a_truncated_header_instead_of_indexing(
    tmp_path: Path,
) -> None:
    """An export cut after the group row raises ``ValueError``, not ``IndexError``."""
    bytes_cut = BYTES_ASSET.split(b"\r\n\tQuantidade")[0] + b"\r\n"
    with pytest.raises(ValueError, match="header changed"):
        _read_asset(bytes_cut, path_cache_dir=tmp_path)


def test_read_stock_by_asset_rejects_another_asset_and_evicts_it(tmp_path: Path) -> None:
    """A preamble naming another asset than the one asked for raises."""
    with pytest.raises(ValueError, match="ZZZZ99"):
        _read_asset(BYTES_ASSET, path_cache_dir=tmp_path, str_asset="ZZZZ99")
    assert not list(tmp_path.glob("*.txt"))


def test_read_stock_by_asset_matches_the_asset_ignoring_case(tmp_path: Path) -> None:
    """The source upper-cases the code, so a lower-case request still matches."""
    df_asset = _read_asset(BYTES_ASSET, path_cache_dir=tmp_path, str_asset="eprr11")
    assert set(df_asset["ATIVO"]) == {"EPRR11"}


def test_read_stock_by_asset_refuses_a_blank_asset_in_the_preamble(tmp_path: Path) -> None:
    """A blank asset field raises instead of capturing the status text."""
    with pytest.raises(ValueError, match="EPRR11"):
        _read_asset(
            BYTES_ASSET.replace(b"EPRR11    \t\t", b"    \t\t", 1), path_cache_dir=tmp_path
        )


def test_read_stock_by_asset_keeps_a_blank_status_blank(tmp_path: Path) -> None:
    """A blank status stays blank, never the next line's text."""
    df_blank = _read_asset(BYTES_ASSET.replace(b"Registrado", b"", 1), path_cache_dir=tmp_path)
    assert set(df_blank["SITUACAO"]) == {""}


def test_read_stock_by_asset_types_the_columns_of_a_header_only_export(tmp_path: Path) -> None:
    """A header-only export is no error: zero rows, the populated dtypes."""
    df_full = _read_asset(BYTES_ASSET, path_cache_dir=tmp_path / "full")
    df_empty = _read_asset(
        BYTES_ASSET[: BYTES_ASSET.index(b"18/12/2026")], path_cache_dir=tmp_path / "empty"
    )
    assert df_empty.empty
    assert df_empty.dtypes.to_dict() == df_full.dtypes.to_dict()


def test_read_stock_by_period_types_the_columns_of_a_header_only_export(tmp_path: Path) -> None:
    """A header-only export is no error: zero rows, the populated dtypes."""
    df_full = _read_period(BYTES_PERIOD, path_cache_dir=tmp_path / "full")
    df_empty = _read_period(
        BYTES_PERIOD[: BYTES_PERIOD.index(b"18/12/2026")], path_cache_dir=tmp_path / "empty"
    )
    assert df_empty.empty
    assert df_empty.dtypes.to_dict() == df_full.dtypes.to_dict()
