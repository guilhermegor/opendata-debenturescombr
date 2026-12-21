"""Unit tests for the SND financial-events agenda reader (fixture-backed, no network)."""

from datetime import date
from decimal import Decimal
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
