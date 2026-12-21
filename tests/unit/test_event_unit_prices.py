"""Unit tests for the SND event unit prices reader (fixture-backed, no network)."""

from datetime import date
from decimal import Decimal
from pathlib import Path
import shutil

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import CONTRACT_EVENT_UNIT_PRICES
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
