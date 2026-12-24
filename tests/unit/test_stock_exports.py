"""Unit tests for the SND stock export readers (fixture-backed, no network)."""

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from functools import partial
from pathlib import Path
import re
import shutil
from unittest.mock import Mock

import pandas as pd
import pytest

from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING
from opendata_debenturescombr.stock_exports import read_stock_by_asset, read_stock_by_period


PATH_FIXTURES = Path(__file__).parent.parent / "fixtures" / "stock_exports"
PATH_PERIOD = PATH_FIXTURES / "estoqueporperiodo_e.txt"
PATH_ASSET = PATH_FIXTURES / "estoqueporativo_e.txt"
DT_START = date(2026, 12, 1)
DT_END = date(2026, 12, 21)


def _copy_fixture(*, str_url: str, path_dest: Path, path_fixture: Path) -> Path:
    """Stand in for the HTTP seam by copying ``path_fixture`` whatever the URL."""
    shutil.copy(path_fixture, path_dest)
    return path_dest


def _serve(path_fixture: Path) -> DownloadFn:
    """Build a download seam serving ``path_fixture``."""
    return partial(_copy_fixture, path_fixture=path_fixture)


def _data_cells(path_fixture: Path, *, int_skip: int) -> list[list[str]]:
    """Split the fixture's data rows (after ``int_skip`` header lines) into cells."""
    list_lines = path_fixture.read_bytes().decode(STR_SND_ENCODING).splitlines()
    int_header = next(i for i, str_line in enumerate(list_lines) if str_line.startswith("Data\t"))
    return [str_line.split("\t") for str_line in list_lines[int_header + int_skip :]]


def _decimal(str_cell: str) -> Decimal:
    """Parse a decimal-comma cell the way the source writes it."""
    return Decimal(str_cell.replace(".", "").replace(",", "."))


@pytest.fixture
def df_period(tmp_path: Path) -> pd.DataFrame:
    """Read the per-period fixture through the public function."""
    return read_stock_by_period(
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_END,
        path_cache_dir=tmp_path,
        fn_download=_serve(PATH_PERIOD),
    )


@pytest.fixture
def df_asset(tmp_path: Path) -> pd.DataFrame:
    """Read the per-asset fixture through the public function."""
    return read_stock_by_asset(
        "EPRR11",
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_END,
        path_cache_dir=tmp_path,
        fn_download=_serve(PATH_ASSET),
    )


def test_read_stock_by_period_keeps_one_row_per_day(df_period: pd.DataFrame) -> None:
    """One output row per data line, days in source order."""
    list_cells = _data_cells(PATH_PERIOD, int_skip=1)
    assert [dt_day.strftime("%d/%m/%Y") for dt_day in df_period["DATA"]] == [
        list_cells_row[0] for list_cells_row in list_cells
    ]


def test_read_stock_by_period_parses_the_total_exactly(df_period: pd.DataFrame) -> None:
    """The first ``Total`` equals the decimal the fixture writes, as ``Decimal``."""
    assert df_period["TOTAL"].iloc[0] == _decimal(_data_cells(PATH_PERIOD, int_skip=1)[0][4])


def test_read_stock_by_period_keeps_the_currency_as_text(df_period: pd.DataFrame) -> None:
    """``Moeda`` is the source's own text, not a number."""
    assert df_period["MOEDA"].iloc[0] == _data_cells(PATH_PERIOD, int_skip=1)[0][1]


def test_read_stock_by_period_stamps_the_requested_url(df_period: pd.DataFrame) -> None:
    """The provenance URL carries the dd/mm/yyyy range the call asked for."""
    assert set(df_period["url"]) == {
        "https://www.debentures.com.br/exploreosnd/consultaadados/estoque/"
        "estoqueporperiodo_e.asp?moeda=1&dt_ini=01/12/2026&dt_fim=21/12/2026"
    }


def test_read_stock_by_asset_names_the_two_row_header(df_asset: pd.DataFrame) -> None:
    """Group and sub-label join into one UPPER_SNAKE name, after the preamble columns."""
    assert df_asset.columns[:5].tolist() == [
        "ATIVO",
        "SITUACAO",
        "DATA",
        "MERCADO_QUANTIDADE",
        "MERCADO_VOLUME_R_MIL",
    ]


def test_read_stock_by_asset_reads_the_asset_from_the_preamble(df_asset: pd.DataFrame) -> None:
    """``Ativo: EPRR11`` in the preamble fills ``ATIVO`` on every row."""
    assert set(df_asset["ATIVO"]) == {"EPRR11"}


def test_read_stock_by_asset_reads_the_status_from_the_preamble(df_asset: pd.DataFrame) -> None:
    """``Situação:Registrado`` in the preamble fills ``SITUACAO``."""
    assert set(df_asset["SITUACAO"]) == {"Registrado"}


def test_read_stock_by_asset_parses_the_volume_exactly(df_asset: pd.DataFrame) -> None:
    """The first market volume equals the decimal the fixture writes, as ``Decimal``."""
    assert df_asset["MERCADO_VOLUME_R_MIL"].iloc[0] == _decimal(
        _data_cells(PATH_ASSET, int_skip=2)[0][2]
    )


def test_read_stock_by_asset_keeps_one_row_per_day(df_asset: pd.DataFrame) -> None:
    """One output row per data line."""
    assert len(df_asset) == len(_data_cells(PATH_ASSET, int_skip=2))


def test_read_stock_by_asset_rejects_a_changed_header(tmp_path: Path) -> None:
    """A renamed sub-label raises instead of mis-naming the columns."""
    str_bad = PATH_ASSET.read_bytes().decode(STR_SND_ENCODING).replace("Quantidade", "Qtd", 1)
    path_bad = tmp_path / "bad.txt"
    path_bad.write_bytes(str_bad.encode(STR_SND_ENCODING))
    with pytest.raises(ValueError, match="header changed"):
        read_stock_by_asset(
            "EPRR11",
            dt_start=DT_START,
            dt_end=DT_END,
            dt_reference=DT_END,
            path_cache_dir=tmp_path / "cache",
            fn_download=_serve(path_bad),
        )


def test_read_stock_by_asset_rejects_a_path_like_code_before_any_download(tmp_path: Path) -> None:
    """``../../x`` would escape the cache directory through the cache key."""
    mock_download = Mock(spec=download_file)
    with pytest.raises(ValueError, match=re.escape("../../x")):
        read_stock_by_asset(
            "../../x",
            dt_start=DT_START,
            dt_end=DT_END,
            path_cache_dir=tmp_path,
            fn_download=mock_download,
        )
    mock_download.assert_not_called()


def test_read_stock_by_asset_cuts_a_tz_aware_bound_to_its_own_wall_clock_day(
    tmp_path: Path,
) -> None:
    """A tz-aware bound keeps its own calendar day in the URL, whatever its offset (#103)."""
    mock_download = Mock(side_effect=_serve(PATH_ASSET))
    read_stock_by_asset(
        "EPRR11",
        dt_start=datetime(2026, 12, 1, 0, 30, tzinfo=UTC),
        dt_end=datetime(2026, 12, 21, 23, 30, tzinfo=timezone(timedelta(hours=-3))),
        dt_reference=DT_END,
        path_cache_dir=tmp_path,
        fn_download=mock_download,
    )
    assert "dt_ini=01/12/2026&dt_fim=21/12/2026" in mock_download.call_args.kwargs["str_url"]
