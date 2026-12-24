"""Unit tests for what the SND stock export readers refuse (fixture-backed, no network)."""

from datetime import date, datetime
from functools import partial
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import STR_FIRST_LABEL_STOCK
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.snd_export import strip_preamble
from opendata_debenturescombr._internal.utils.stock_exports_frame import require_days_within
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


@pytest.mark.parametrize("bytes_blank", [b"", b"   "])
def test_read_stock_by_asset_refuses_a_blank_status(*, tmp_path: Path, bytes_blank: bytes) -> None:
    """An empty or space-only status is a changed preamble, not a blank status."""
    with pytest.raises(ValueError, match="and a status"):
        _read_asset(BYTES_ASSET.replace(b"Registrado", bytes_blank, 1), path_cache_dir=tmp_path)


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


def test_read_stock_by_period_evicts_a_cut_export_and_downloads_again(tmp_path: Path) -> None:
    """After a refused export, a second read downloads again instead of reusing the cache."""
    list_urls: list[str] = []
    dict_range = {"dt_start": DT_START, "dt_end": DT_END, "dt_reference": DT_END}
    with pytest.raises(ValueError, match="cut off"):
        read_stock_by_period(
            **dict_range,
            path_cache_dir=tmp_path,
            fn_download=_serve_bytes(BYTES_PERIOD.rstrip(b"\r\n"), list_urls=list_urls),
        )
    df_period = read_stock_by_period(
        **dict_range,
        path_cache_dir=tmp_path,
        fn_download=_serve_bytes(BYTES_PERIOD, list_urls=list_urls),
    )
    assert len(list_urls) == 2
    assert not df_period.empty


def test_read_stock_by_asset_evicts_a_changed_header_and_downloads_again(tmp_path: Path) -> None:
    """After a refused header, a second read downloads again."""
    list_urls: list[str] = []
    dict_range = {"dt_start": DT_START, "dt_end": DT_END, "dt_reference": DT_END}
    with pytest.raises(ValueError, match="header changed"):
        read_stock_by_asset(
            "EPRR11",
            **dict_range,
            path_cache_dir=tmp_path,
            fn_download=_serve_bytes(
                BYTES_ASSET.replace(b"Quantidade", b"Qtd", 1), list_urls=list_urls
            ),
        )
    read_stock_by_asset(
        "EPRR11",
        **dict_range,
        path_cache_dir=tmp_path,
        fn_download=_serve_bytes(BYTES_ASSET, list_urls=list_urls),
    )
    assert len(list_urls) == 2


@pytest.mark.parametrize(
    ("bytes_old", "bytes_new", "str_match"),
    [
        (b"1.541.758.232,08", b"1.541.758.232,0x", "malformed decimal-comma cell"),
        (b"18/12/2026", b"32/13/2026", "time data|does not match|out of range|day is out"),
    ],
)
def test_read_stock_by_period_evicts_a_malformed_cell_and_downloads_again(
    *, tmp_path: Path, bytes_old: bytes, bytes_new: bytes, str_match: str
) -> None:
    """A bad volume or date raises ``ValueError``, leaves nothing cached, and a retry downloads."""
    list_urls: list[str] = []
    with pytest.raises(ValueError, match=str_match):
        read_stock_by_period(
            dt_start=DT_START,
            dt_end=DT_END,
            dt_reference=DT_END,
            path_cache_dir=tmp_path,
            fn_download=_serve_bytes(
                BYTES_PERIOD.replace(bytes_old, bytes_new, 1), list_urls=list_urls
            ),
        )
    assert not list(tmp_path.glob("*.txt"))
    read_stock_by_period(
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_END,
        path_cache_dir=tmp_path,
        fn_download=_serve_bytes(BYTES_PERIOD, list_urls=list_urls),
    )
    assert len(list_urls) == 2


@pytest.mark.parametrize(
    ("bytes_old", "bytes_new", "str_match"),
    [
        (b"100.713,13", b"100.713,1x", "malformed decimal-comma cell"),
        (b"18/12/2026", b"32/13/2026", "time data|does not match|out of range|day is out"),
    ],
)
def test_read_stock_by_asset_evicts_a_malformed_cell(
    *, tmp_path: Path, bytes_old: bytes, bytes_new: bytes, str_match: str
) -> None:
    """A bad volume or date in the per-asset export raises and leaves nothing cached."""
    with pytest.raises(ValueError, match=str_match):
        _read_asset(BYTES_ASSET.replace(bytes_old, bytes_new, 1), path_cache_dir=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_stock_by_period_refuses_a_day_outside_the_range(tmp_path: Path) -> None:
    """A day before ``dt_start`` raises and the export is evicted."""
    with pytest.raises(ValueError, match="outside 2026-12-19..2026-12-21"):
        read_stock_by_period(
            dt_start=date(2026, 12, 19),
            dt_end=DT_END,
            dt_reference=DT_END,
            path_cache_dir=tmp_path,
            fn_download=_serve_bytes(BYTES_PERIOD, list_urls=[]),
        )
    assert not list(tmp_path.glob("*.txt"))


def test_read_stock_by_asset_refuses_a_day_outside_the_range(tmp_path: Path) -> None:
    """A day after ``dt_end`` raises and the export is evicted."""
    with pytest.raises(ValueError, match="outside 2026-12-01..2026-12-17"):
        read_stock_by_asset(
            "EPRR11",
            dt_start=DT_START,
            dt_end=date(2026, 12, 17),
            dt_reference=DT_END,
            path_cache_dir=tmp_path,
            fn_download=_serve_bytes(BYTES_ASSET, list_urls=[]),
        )
    assert not list(tmp_path.glob("*.txt"))


def test_read_stock_by_asset_shares_one_cache_entry_across_letter_cases(tmp_path: Path) -> None:
    """``eprr11`` and ``EPRR11`` download once."""
    list_urls: list[str] = []
    fn_download = _serve_bytes(BYTES_ASSET, list_urls=list_urls)
    dict_range = {"dt_start": DT_START, "dt_end": DT_END, "dt_reference": DT_END}
    read_stock_by_asset("EPRR11", **dict_range, path_cache_dir=tmp_path, fn_download=fn_download)
    df_lower = read_stock_by_asset(
        "eprr11", **dict_range, path_cache_dir=tmp_path, fn_download=fn_download
    )
    assert len(list_urls) == 1
    assert set(df_lower["url"]) == {list_urls[0]}
    assert "&ativo=EPRR11&" in list_urls[0]


def test_read_stock_by_period_accepts_datetime_bounds(tmp_path: Path) -> None:
    """A ``datetime`` is a ``date``: the range check compares days, not mixed types."""
    df_period = read_stock_by_period(
        dt_start=datetime(2026, 12, 1, 9, 30),
        dt_end=datetime(2026, 12, 21, 18, 0),
        dt_reference=DT_END,
        path_cache_dir=tmp_path,
        fn_download=_serve_bytes(BYTES_PERIOD, list_urls=[]),
    )
    assert not df_period.empty


def test_read_stock_by_asset_reads_a_code_with_a_space(tmp_path: Path) -> None:
    """``SNB 11`` is in the register: the space is URL-encoded and the preamble matches whole."""
    list_urls: list[str] = []
    df_asset = read_stock_by_asset(
        "SNB 11",
        dt_start=DT_START,
        dt_end=DT_END,
        dt_reference=DT_END,
        path_cache_dir=tmp_path,
        fn_download=_serve_bytes(
            BYTES_ASSET.replace(b"EPRR11 ", b"SNB 11 ", 1), list_urls=list_urls
        ),
    )
    assert set(df_asset["ATIVO"]) == {"SNB 11"}
    assert "&ativo=SNB%2011&" in list_urls[0]


def test_read_stock_by_asset_ignores_an_asset_line_outside_the_preamble(tmp_path: Path) -> None:
    """An ``Ativo:`` line after the header does not stand in for the preamble's."""
    bytes_export = (
        BYTES_ASSET.replace(b"Ativo:", b"Xtivo:", 1) + b"Ativo: EPRR11\t\tSitua\xe7\xe3o:x\r\n"
    )
    with pytest.raises(ValueError, match="does not name"):
        _read_asset(bytes_export, path_cache_dir=tmp_path)


def test_require_days_within_accepts_date_max_as_an_open_end() -> None:
    """``date.max`` is a valid bound: it must not overflow ``pd.Timestamp`` and evict an export."""
    df_stock = pd.DataFrame({"DATA": [date(2026, 12, 21)]})
    assert require_days_within(df_stock, dt_start=date.min, dt_end=date.max) is df_stock


@pytest.mark.parametrize("bytes_export", [BYTES_PERIOD, BYTES_ASSET])
def test_strip_preamble_returns_an_exact_suffix_of_the_export(bytes_export: bytes) -> None:
    """The asset reader slices its preamble by length, so the body must be a pure suffix."""
    bytes_body = strip_preamble(bytes_export, str_first_label=STR_FIRST_LABEL_STOCK)
    assert bytes_export.endswith(bytes_body)
    assert bytes_body.startswith(b"Data\t")
    assert len(bytes_body) < len(bytes_export)


def test_read_stock_by_period_accepts_a_date_start_and_a_datetime_end(tmp_path: Path) -> None:
    """A ``date`` mixed with a ``datetime`` is compared as days, not a ``TypeError``."""
    df_period = read_stock_by_period(
        dt_start=DT_START,
        dt_end=datetime(2026, 12, 21, 18, 0),
        dt_reference=DT_END,
        path_cache_dir=tmp_path,
        fn_download=_serve_bytes(BYTES_PERIOD, list_urls=[]),
    )
    assert df_period["DATA"].max() == date(2026, 12, 18)


def test_read_stock_by_asset_accepts_a_same_day_range_from_afternoon_to_morning(
    tmp_path: Path,
) -> None:
    """The same day, 18:00 to 09:30, is one day, not a reversed range."""
    list_urls: list[str] = []
    int_row = BYTES_ASSET.index(b"18/12/2026")
    bytes_one_day = BYTES_ASSET[: BYTES_ASSET.index(b"\n", int_row) + 1]
    df_day = read_stock_by_asset(
        "EPRR11",
        dt_start=datetime(2026, 12, 18, 18, 0),
        dt_end=datetime(2026, 12, 18, 9, 30),
        dt_reference=DT_END,
        path_cache_dir=tmp_path,
        fn_download=_serve_bytes(bytes_one_day, list_urls=list_urls),
    )
    assert list(df_day["DATA"]) == [date(2026, 12, 18)]
    assert "dt_ini=18/12/2026&dt_fim=18/12/2026&" in list_urls[0]


def test_read_stock_by_period_still_refuses_a_reversed_datetime_range(tmp_path: Path) -> None:
    """Cutting to days keeps a truly reversed range refused, before any download."""
    mock_download = Mock()
    with pytest.raises(ValueError, match="precedes"):
        read_stock_by_period(
            dt_start=datetime(2026, 12, 19, 9, 30),
            dt_end=datetime(2026, 12, 18, 18, 0),
            path_cache_dir=tmp_path,
            fn_download=mock_download,
        )
    mock_download.assert_not_called()


def test_read_stock_by_period_formats_a_date_max_end_into_the_url(tmp_path: Path) -> None:
    """``date.max`` is an open end: it reaches the URL as 31/12/9999 and the read succeeds."""
    list_urls: list[str] = []
    df_period = read_stock_by_period(
        dt_start=DT_START,
        dt_end=date.max,
        dt_reference=DT_END,
        path_cache_dir=tmp_path,
        fn_download=_serve_bytes(BYTES_PERIOD, list_urls=list_urls),
    )
    assert "&dt_fim=31/12/9999" in list_urls[0]
    assert not df_period.empty
