"""Unit tests for the SND average-term reader (fixture-backed, no network)."""

from datetime import date, datetime
from decimal import Decimal
from functools import partial
from pathlib import Path
import shutil
from unittest.mock import MagicMock

import pandas as pd
import pytest

from opendata_debenturescombr import average_term
from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_AVERAGE_TERM,
    STR_FIRST_LABEL_AVERAGE_TERM,
)
from opendata_debenturescombr._internal.utils.retry import LogEmitter
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr.average_term import URL_AVERAGE_TERM, read_average_term


PATH_FIXTURE = Path(__file__).parent.parent / "fixtures" / "average_term" / "prazo-medio_e.txt"
DT_DAY = date(2026, 12, 21)


def _fixture_lines() -> list[list[str]]:
    """Return the fixture's header and data rows, split on tabs (derived, not typed)."""
    bytes_body = strip_preamble(
        PATH_FIXTURE.read_bytes(), str_first_label=STR_FIRST_LABEL_AVERAGE_TERM
    )
    return [str_line.split("\t") for str_line in bytes_body.decode(STR_SND_ENCODING).splitlines()]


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


def _serve_no_header(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Serve an export that lacks the ``Emissor`` header row."""
    path_dest.write_bytes(b"Nada\r\n")
    return path_dest


@pytest.fixture
def df_term(tmp_path: Path) -> pd.DataFrame:
    """Read the fixture through the public function.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Per-test cache directory.

    Returns
    -------
    pd.DataFrame
        The parsed average-term frame.
    """
    return read_average_term(
        dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_fake_download
    )


def test_contract_matches_the_source_header() -> None:
    """The pinned contract equals the header the real export carries (not hand-typed)."""
    assert tuple(str_col.strip() for str_col in _fixture_lines()[0]) == (
        CONTRACT_AVERAGE_TERM.tuple_required
    )


def test_read_average_term_keeps_one_row_per_asset(df_term: pd.DataFrame) -> None:
    """One output row per data line of the export, codes in source order."""
    assert df_term["ATIVO"].tolist() == [list_row[1].strip() for list_row in _fixture_lines()[1:]]


def test_read_average_term_names_columns_after_the_source_labels(df_term: pd.DataFrame) -> None:
    """Accents and the ordinal drop out, the words stay the source's."""
    assert {"DATA_DA_1A_REPACTUACAO", "PRAZO_EM_ANOS_DE_VENCIMENTO"} <= set(df_term.columns)


@pytest.mark.parametrize(
    ("str_column", "type_expected"),
    [
        ("DATA_DE_VENCIMENTO", date),
        ("PRAZO_EM_ANOS_DE_VENCIMENTO", Decimal),
        ("EMISSOR", str),
    ],
)
def test_read_average_term_types_the_cells(
    df_term: pd.DataFrame, *, str_column: str, type_expected: type
) -> None:
    """Dates are ``date``, terms ``Decimal`` (never float), names stay text."""
    assert isinstance(df_term[str_column].iloc[0], type_expected)


def test_read_average_term_parses_the_decimal_comma(df_term: pd.DataFrame) -> None:
    """The term of the last row is the exact decimal its cell writes."""
    str_cell = _fixture_lines()[-1][6].strip()
    assert df_term["PRAZO_EM_ANOS_DE_VENCIMENTO"].iloc[-1] == Decimal(str_cell.replace(",", "."))


def test_read_average_term_turns_the_dash_placeholder_into_missing(df_term: pd.DataFrame) -> None:
    """The first row has no renegotiation date: ``-`` is missing, not text."""
    assert pd.isna(df_term["DATA_DA_1A_REPACTUACAO"].iloc[0])


def test_read_average_term_stamps_the_url_with_the_filters(tmp_path: Path) -> None:
    """The excluded flag and the dates reach the URL the provenance records."""
    df_filtered = read_average_term(
        bool_excluded=True,
        dt_issue_start=date(2020, 1, 2),
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=_fake_download,
    )
    assert df_filtered["url"].iloc[0] == (
        f"{URL_AVERAGE_TERM}?Ativo=&Emissor=&dataCVM=e&dt_ini=02%2F01%2F2020&dt_fim="
        "&anoini=&anofim=&ComRepactuacao=&Op_exc=True"
    )


def _serve_other_text_in_a_date(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Serve the fixture with a non-date text where ``Indeterminada`` stood."""
    path_dest.write_bytes(PATH_FIXTURE.read_bytes().replace(b"Indeterminada", b"Perpetua", 1))
    return path_dest


def test_read_average_term_reads_a_perpetual_maturity_as_missing(df_term: pd.DataFrame) -> None:
    """``Indeterminada`` in the maturity column is missing, not a date that fails to parse."""
    list_rows = _fixture_lines()[1:]
    int_row = next(i for i, list_row in enumerate(list_rows) if list_row[5] == "Indeterminada")
    assert pd.isna(df_term["DATA_DE_VENCIMENTO"].iloc[int_row])


def test_read_average_term_reads_a_dash_registration_date_as_missing(
    df_term: pd.DataFrame,
) -> None:
    """The source writes ``-`` when a debenture has no CVM registration date."""
    list_rows = _fixture_lines()[1:]
    int_row = next(i for i, list_row in enumerate(list_rows) if list_row[2] == "-")
    assert pd.isna(df_term["DATA_DE_REGISTRO_CVM"].iloc[int_row])


def test_read_average_term_rejects_other_text_in_a_date_column(tmp_path: Path) -> None:
    """Only ``Indeterminada`` is excused; any other non-date text still raises."""
    with pytest.raises(ValueError, match="Perpetua"):
        read_average_term(
            dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_serve_other_text_in_a_date
        )


def _serve_point_decimal(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Serve the fixture with a decimal point where the first term had a comma."""
    path_dest.write_bytes(PATH_FIXTURE.read_bytes().replace(b"\t0,1\t", b"\t0.1\t", 1))
    return path_dest


def test_read_average_term_parses_the_renegotiation_term(df_term: pd.DataFrame) -> None:
    """The first renegotiation term in the fixture is the exact decimal its cell writes."""
    list_rows = _fixture_lines()[1:]
    int_row = next(i for i, list_row in enumerate(list_rows) if list_row[7] != "-")
    str_cell = list_rows[int_row][7].strip()
    assert df_term["PRAZO_EM_ANOS_DE_REPACTUACAO"].iloc[int_row] == Decimal(
        str_cell.replace(",", ".")
    )


def test_read_average_term_rejects_a_decimal_point_term(tmp_path: Path) -> None:
    """A term written ``0.1`` is a layout change: the strict comma parser raises, not ``01``."""
    with pytest.raises(ValueError, match="decimal"):
        read_average_term(
            dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_serve_point_decimal
        )


def test_read_average_term_rejects_a_missing_header(tmp_path: Path) -> None:
    """An export without the ``Emissor`` header row raises instead of guessing."""
    with pytest.raises(ValueError, match="header row"):
        read_average_term(
            dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_serve_no_header
        )


def _record_and_serve(
    str_url: str,
    *,
    path_dest: Path,
    bytes_export: bytes,
    list_urls: list[str],
    int_timeout_s: int = 0,
) -> Path:
    """Record the requested URL and serve ``bytes_export``."""
    list_urls.append(str_url)
    path_dest.write_bytes(bytes_export)
    return path_dest


def _read_bytes(
    bytes_export: bytes, *, path_cache_dir: Path, list_urls: list[str]
) -> pd.DataFrame:
    """Read ``bytes_export`` through the public function, recording the requested URLs."""
    return read_average_term(
        dt_reference=DT_DAY,
        path_cache_dir=path_cache_dir,
        fn_download=partial(_record_and_serve, bytes_export=bytes_export, list_urls=list_urls),
    )


def test_read_average_term_downloads_the_literal_url(tmp_path: Path) -> None:
    """The unfiltered read asks for the report's own empty-parameter address."""
    list_urls: list[str] = []
    _read_bytes(PATH_FIXTURE.read_bytes(), path_cache_dir=tmp_path, list_urls=list_urls)
    assert list_urls == [
        "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
        "prazo-medio_e.asp?Ativo=&Emissor=&dataCVM=e&dt_ini=&dt_fim=&anoini=&anofim="
        "&ComRepactuacao=&Op_exc=Nada"
    ]


def test_read_average_term_rejects_a_cut_off_export_and_evicts_it(tmp_path: Path) -> None:
    """A last line without its line break raises, and the retry downloads again."""
    with pytest.raises(ValueError, match="cut off"):
        _read_bytes(
            PATH_FIXTURE.read_bytes().rstrip(b"\r\n"), path_cache_dir=tmp_path, list_urls=[]
        )
    assert not list(tmp_path.glob("*.txt"))


def test_read_average_term_evicts_an_html_page_served_with_status_200(tmp_path: Path) -> None:
    """An error page cached as the export is refused and removed."""
    with pytest.raises(ValueError, match="header row"):
        _read_bytes(b"<html>erro</html>\r\n", path_cache_dir=tmp_path, list_urls=[])
    assert not list(tmp_path.glob("*.txt"))


def test_read_average_term_evicts_an_export_with_a_malformed_date(tmp_path: Path) -> None:
    """A date of another shape raises and leaves nothing cached."""
    with pytest.raises(ValueError, match="Perpetua"):
        _read_bytes(
            PATH_FIXTURE.read_bytes().replace(b"Indeterminada", b"Perpetua", 1),
            path_cache_dir=tmp_path,
            list_urls=[],
        )
    assert not list(tmp_path.glob("*.txt"))


def test_read_average_term_types_the_columns_of_a_header_only_export(tmp_path: Path) -> None:
    """A header-only dated export is no error: zero rows, the dtypes of the populated frame.

    Without a date range the export covers thousands of assets, so there it is refused (#47).
    """
    bytes_full = PATH_FIXTURE.read_bytes()
    bytes_header = b"".join(bytes_full.splitlines(keepends=True)[:7])
    df_full = _read_bytes(bytes_full, path_cache_dir=tmp_path / "full", list_urls=[])
    df_empty = read_average_term(
        dt_issue_start=date(2026, 1, 1),
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path / "empty",
        fn_download=partial(_record_and_serve, bytes_export=bytes_header, list_urls=[]),
    )
    assert (len(df_empty), df_empty.dtypes.to_dict()) == (0, df_full.dtypes.to_dict())


def test_read_average_term_types_the_issue_date(df_term: pd.DataFrame) -> None:
    """The issue date is a ``date``, so a mistyped parser key cannot leave it as text."""
    assert isinstance(df_term["DATA_DE_EMISSAO"].iloc[0], date)


def _empty_export() -> bytes:
    """Return the fixture cut down to its preamble and header (no data rows)."""
    return b"".join(PATH_FIXTURE.read_bytes().splitlines(keepends=True)[:7])


def _read_recording(tmp_path: Path, **dict_filter: bool | date) -> list[str]:
    """Read the fixture with ``dict_filter`` and return the URLs requested."""
    list_urls: list[str] = []
    read_average_term(
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(
            _record_and_serve, bytes_export=PATH_FIXTURE.read_bytes(), list_urls=list_urls
        ),
        **dict_filter,
    )
    return list_urls


def test_read_average_term_rejects_an_empty_unfiltered_export_and_evicts_it(
    tmp_path: Path,
) -> None:
    """Zero rows without any filter means a broken source: raise and leave nothing cached."""
    with pytest.raises(ValueError, match="no rows"):
        _read_bytes(_empty_export(), path_cache_dir=tmp_path, list_urls=[])
    assert not list(tmp_path.glob("*.txt"))


@pytest.mark.parametrize(
    "dict_filter",
    [
        {"dt_issue_start": date(2026, 1, 1)},
        {"dt_issue_end": date(1999, 12, 31)},
    ],
)
def test_read_average_term_accepts_an_empty_filtered_export(
    tmp_path: Path, *, dict_filter: dict[str, bool | date]
) -> None:
    """A date range can legitimately match nothing: zero rows are not an error there."""
    df_empty = read_average_term(
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_record_and_serve, bytes_export=_empty_export(), list_urls=[]),
        **dict_filter,
    )
    assert (len(df_empty), list(tmp_path.glob("*.txt"))) == (0, [])


@pytest.mark.parametrize("bool_excluded", [False, True])
def test_read_average_term_rejects_an_empty_status_only_export(
    tmp_path: Path, *, bool_excluded: bool
) -> None:
    """Either status alone still covers thousands of assets: zero rows is a broken source."""
    with pytest.raises(ValueError, match="no rows"):
        read_average_term(
            bool_excluded=bool_excluded,
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_record_and_serve, bytes_export=_empty_export(), list_urls=[]),
        )
    assert not list(tmp_path.glob("*.txt"))


def test_read_average_term_compares_a_range_by_day_not_by_time(tmp_path: Path) -> None:
    """Two datetimes on one day are a valid range whatever their times."""
    list_urls = _read_recording(
        tmp_path,
        dt_issue_start=datetime(2026, 1, 5, 18, 0),
        dt_issue_end=datetime(2026, 1, 5, 9, 0),
    )
    assert "&dt_ini=05%2F01%2F2026&dt_fim=05%2F01%2F2026&" in list_urls[0]


def test_read_average_term_rejects_a_reversed_mixed_datetime_range(tmp_path: Path) -> None:
    """A datetime start after a plain-date end is rejected as ValueError, not TypeError."""
    with pytest.raises(ValueError, match="after dt_issue_end"):
        _read_recording(
            tmp_path, dt_issue_start=datetime(2026, 2, 1, 0, 0), dt_issue_end=date(2026, 1, 1)
        )


def test_read_average_term_rejects_a_reversed_range_before_any_download(tmp_path: Path) -> None:
    """A start after the end raises before the download seam is touched."""
    list_urls: list[str] = []
    with pytest.raises(ValueError, match="after dt_issue_end"):
        read_average_term(
            dt_issue_start=date(2026, 2, 1),
            dt_issue_end=date(2026, 1, 1),
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(
                _record_and_serve, bytes_export=PATH_FIXTURE.read_bytes(), list_urls=list_urls
            ),
        )
    assert list_urls == []


def test_read_average_term_accepts_a_one_day_range(tmp_path: Path) -> None:
    """Equal start and end is a valid single-day range."""
    list_urls = _read_recording(
        tmp_path, dt_issue_start=date(2026, 1, 5), dt_issue_end=date(2026, 1, 5)
    )
    assert "&dt_ini=05%2F01%2F2026&dt_fim=05%2F01%2F2026&" in list_urls[0]


def test_read_average_term_rejects_indeterminada_outside_the_maturity_column(
    tmp_path: Path,
) -> None:
    """``Indeterminada`` is excused only in the maturity date, not in the issue date."""
    list_lines = PATH_FIXTURE.read_bytes().splitlines(keepends=True)
    list_fields = list_lines[7].split(b"\t")
    list_fields[3] = b"Indeterminada"
    list_lines[7] = b"\t".join(list_fields)
    bytes_export = b"".join(list_lines)
    with pytest.raises(ValueError, match="Indeterminada"):
        _read_bytes(bytes_export, path_cache_dir=tmp_path, list_urls=[])
    assert not list(tmp_path.glob("*.txt"))


def test_read_average_term_end_date_alone_reaches_the_url(tmp_path: Path) -> None:
    """An end date with no start fills only ``dt_fim``."""
    list_urls = _read_recording(tmp_path, dt_issue_end=date(1999, 12, 31))
    assert "&dt_ini=&dt_fim=31%2F12%2F1999&" in list_urls[0]


def test_read_average_term_excluded_false_reaches_the_url(tmp_path: Path) -> None:
    """``bool_excluded=False`` asks for the registered assets only (``Op_exc=False``)."""
    assert _read_recording(tmp_path, bool_excluded=False)[0].endswith("&Op_exc=False")


def test_read_average_term_keys_the_cache_by_date_range(tmp_path: Path) -> None:
    """Different ``dt_issue_start``/``dt_issue_end`` never share a cache file."""
    list_urls = [
        *_read_recording(tmp_path, dt_issue_start=date(2026, 1, 1)),
        *_read_recording(tmp_path, dt_issue_start=date(2026, 1, 2)),
        *_read_recording(tmp_path, dt_issue_end=date(2026, 1, 1)),
        *_read_recording(tmp_path, dt_issue_start=date(2026, 1, 1)),
    ]
    assert (len(list_urls), len(list(tmp_path.glob("*.txt")))) == (3, 3)


def test_read_average_term_caches_one_file_per_filter_set(tmp_path: Path) -> None:
    """Different filters never share a cache file; the same filter set downloads once."""
    list_urls = [
        *_read_recording(tmp_path),
        *_read_recording(tmp_path, bool_excluded=False),
        *_read_recording(tmp_path, bool_excluded=True),
        *_read_recording(tmp_path),
    ]
    assert (len(list_urls), len(list(tmp_path.glob("*.txt")))) == (3, 3)


@pytest.mark.parametrize("str_column", ["DATA_DE_REGISTRO_CVM", "DATA_DA_1A_REPACTUACAO"])
def test_read_average_term_types_the_other_dates(
    *, df_term: pd.DataFrame, str_column: str
) -> None:
    """The registration and renegotiation dates parse to ``date`` when present."""
    ser_present = df_term[str_column].dropna()
    assert (len(ser_present) > 0, {type(obj) for obj in ser_present}) == (True, {date})


def test_read_average_term_keys_the_cache_by_the_end_of_the_range(tmp_path: Path) -> None:
    """Two ranges sharing a start and differing only in the end never share a cache file."""
    list_urls = [
        *_read_recording(
            tmp_path, dt_issue_start=date(2026, 1, 1), dt_issue_end=date(2026, 1, 31)
        ),
        *_read_recording(
            tmp_path, dt_issue_start=date(2026, 1, 1), dt_issue_end=date(2026, 2, 28)
        ),
    ]
    assert (len(list_urls), len(list(tmp_path.glob("*.txt")))) == (2, 2)


def test_read_average_term_logs_an_empty_dated_result(
    tmp_path: Path, *, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A header-only dated reply leaves a warning, so a run of them marks a broken source."""
    mock_emitter = MagicMock(return_value=MagicMock(spec=LogEmitter))
    monkeypatch.setattr(average_term, "LogEmitter", mock_emitter)
    read_average_term(
        dt_issue_start=date(2026, 1, 1),
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_record_and_serve, bytes_export=_empty_export(), list_urls=[]),
    )
    dict_logged = mock_emitter.return_value.log_message.call_args.kwargs
    assert (dict_logged["str_level"], dict_logged["str_message"].rsplit(": ", 1)[0]) == (
        "warning",
        "SND average term returned no rows for a dated range",
    )
