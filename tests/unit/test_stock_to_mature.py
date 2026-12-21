"""Unit tests for the SND stock to mature reader (fixture-backed, no network)."""

from datetime import date
from decimal import Decimal
from pathlib import Path
import shutil

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import CONTRACT_STOCK_TO_MATURE
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.stock_to_mature_frame import (
    drop_stock_date,
    normalise_stock_to_mature,
)
from opendata_debenturescombr.stock_to_mature import URL_STOCK_TO_MATURE, read_stock_to_mature


PATH_FIXTURE = (
    Path(__file__).parent.parent / "fixtures" / "stock_to_mature" / "estoqueavencer_e.txt"
)
DT_DAY = date(2026, 12, 21)


def _body_lines() -> list[str]:
    """Return the fixture's header and data lines, preamble stripped and date label dropped.

    Returns
    -------
    list of str
        The header line, then one line per asset.
    """
    bytes_body = drop_stock_date(
        strip_preamble(PATH_FIXTURE.read_bytes(), str_first_label="Data do Evento")
    )
    return bytes_body.decode(STR_SND_ENCODING).splitlines()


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
def df_stock(tmp_path: Path) -> pd.DataFrame:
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
    return read_stock_to_mature(
        dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_fake_download
    )


def test_contract_matches_the_source_header() -> None:
    """The pinned contract equals the named header cells the real export carries."""
    list_cells = [str_cell.strip() for str_cell in _body_lines()[0].split("\t")]
    assert tuple(list_cells[:-1]) == CONTRACT_STOCK_TO_MATURE.tuple_required


def test_read_stock_to_mature_keeps_one_row_per_asset(df_stock: pd.DataFrame) -> None:
    """One output row per data line of the export, assets in source order."""
    assert df_stock["ATIVO"].tolist() == [
        str_line.split("\t")[3].strip() for str_line in _body_lines()[1:]
    ]


def test_read_stock_to_mature_drops_the_generation_date_from_the_label(
    df_stock: pd.DataFrame,
) -> None:
    """The ``Estoque em <date>`` label becomes the stable ``ESTOQUE_EM``."""
    assert "ESTOQUE_EM" in df_stock.columns


def test_read_stock_to_mature_drops_the_trailing_empty_column(df_stock: pd.DataFrame) -> None:
    """The header's trailing tab adds no column."""
    assert not any(str_col.startswith("UNNAMED") for str_col in df_stock.columns)


@pytest.mark.parametrize(
    ("str_column", "type_expected"),
    [
        ("DATA_DO_VENCIMENTO", date),
        ("ESTOQUE_EM", Decimal),
        ("ATIVO", str),
    ],
)
def test_read_stock_to_mature_types_the_cells(
    df_stock: pd.DataFrame, *, str_column: str, type_expected: type
) -> None:
    """Dates are ``date``, amounts ``Decimal`` (never float), codes stay text."""
    assert isinstance(df_stock[str_column].iloc[0], type_expected)


def test_read_stock_to_mature_parses_the_decimal_comma(df_stock: pd.DataFrame) -> None:
    """``25.820.313,58`` is read as the exact decimal it writes."""
    assert df_stock["ESTOQUE_EM"].iloc[0] == Decimal("25820313.58")


def test_read_stock_to_mature_turns_the_dash_placeholder_into_missing(
    df_stock: pd.DataFrame,
) -> None:
    """The source writes ``-`` for "no repricing"; it is missing, not text."""
    assert df_stock["DATA_DA_REPACTUACAO"].isna().all()


def test_normalise_stock_to_mature_drops_the_total_row() -> None:
    """The closing ``Total`` line has no asset and is not a row of the output."""
    df_raw = pd.DataFrame({"Ativo": ["ABCD11", None], "Volume Emitido": ["1,50", "9,00"]})
    assert normalise_stock_to_mature(df_raw)["ATIVO"].tolist() == ["ABCD11"]


def test_read_stock_to_mature_stamps_the_source_url(df_stock: pd.DataFrame) -> None:
    """Every row carries the URL it came from."""
    assert set(df_stock["url"]) == {URL_STOCK_TO_MATURE}


def test_normalise_stock_to_mature_refuses_a_decimal_point_amount() -> None:
    """A dot that is not a thousands group is refused, never read as ``1033``."""
    df_raw = pd.DataFrame({"Ativo": ["ABCD11"], "Estoque em": ["103.3"]})
    with pytest.raises(ValueError, match="103.3"):
        normalise_stock_to_mature(df_raw)
