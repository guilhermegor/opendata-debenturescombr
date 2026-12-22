"""Unit tests for the SND secondary-market prices reader (fixture-backed, no network)."""

from datetime import date
from decimal import Decimal
from pathlib import Path
import shutil

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import CONTRACT_SECONDARY_MARKET
from opendata_debenturescombr._internal.utils.secondary_market_frame import (
    normalise_secondary_market,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr.secondary_market import (
    URL_SECONDARY_MARKET,
    read_secondary_market,
)


PATH_FIXTURE = (
    Path(__file__).parent.parent / "fixtures" / "secondary_market" / "precosdenegociacao_e.txt"
)
STR_FIRST_LABEL = "Data"
DT_START = date(2026, 12, 15)
DT_END = date(2026, 12, 18)


def _body_lines() -> list[str]:
    """Return the fixture's lines from the header on, decoded as the source encoding.

    Returns
    -------
    list of str
        Header first, then one line per data row.
    """
    bytes_body = strip_preamble(PATH_FIXTURE.read_bytes(), str_first_label=STR_FIRST_LABEL)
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
    return read_secondary_market(
        dt_start=DT_START, dt_end=DT_END, path_cache_dir=tmp_path, fn_download=_fake_download
    )


def test_contract_matches_the_source_header() -> None:
    """The pinned contract equals the header the real export carries (not hand-typed)."""
    assert tuple(str_col.strip() for str_col in _body_lines()[0].split("\t")) == (
        CONTRACT_SECONDARY_MARKET.tuple_required
    )


def test_read_secondary_market_keeps_one_row_per_trade_line(df_prices: pd.DataFrame) -> None:
    """One output row per data line of the export, codes in source order."""
    assert df_prices["CODIGO_DO_ATIVO"].tolist() == [
        str_line.split("\t")[2].strip() for str_line in _body_lines()[1:]
    ]


def test_read_secondary_market_names_columns_after_the_source_labels(
    df_prices: pd.DataFrame,
) -> None:
    """Labels become UPPER_SNAKE without accents or the ``%`` sign, never translated."""
    assert list(df_prices.columns[:10]) == [
        "DATA",
        "EMISSOR",
        "CODIGO_DO_ATIVO",
        "ISIN",
        "QUANTIDADE",
        "NUMERO_DE_NEGOCIOS",
        "PU_MINIMO",
        "PU_MEDIO",
        "PU_MAXIMO",
        "PU_DA_CURVA",
    ]


@pytest.mark.parametrize(
    ("str_column", "type_expected"),
    [("DATA", date), ("PU_MEDIO", Decimal), ("ISIN", str)],
)
def test_read_secondary_market_types_the_cells(
    df_prices: pd.DataFrame, *, str_column: str, type_expected: type
) -> None:
    """Dates are ``date``, prices ``Decimal`` (never float), codes stay text."""
    assert isinstance(df_prices[str_column].iloc[0], type_expected)


def test_read_secondary_market_counts_are_nullable_integers(df_prices: pd.DataFrame) -> None:
    """Plain-digit counts become ``Int64``."""
    assert str(df_prices["QUANTIDADE"].dtype) == "Int64"


def test_read_secondary_market_parses_the_decimal_comma(df_prices: pd.DataFrame) -> None:
    """The first row's minimum price is read as the exact decimal the source writes."""
    str_cell = _body_lines()[1].split("\t")[6]
    assert df_prices["PU_MINIMO"].iloc[0] == Decimal(str_cell.replace(".", "").replace(",", "."))


def test_read_secondary_market_drops_the_thousands_dot(df_prices: pd.DataFrame) -> None:
    """``1.023,378156`` is one thousand and change, not a malformed number."""
    assert df_prices["PU_MINIMO"].iloc[1] == Decimal("1023.378156")


def test_read_secondary_market_prices_round_trip_to_the_source_text(
    df_prices: pd.DataFrame,
) -> None:
    """Every price formats back to the exact cell the source wrote (no mark was misread)."""
    list_cells = [str_line.split("\t")[7] for str_line in _body_lines()[1:]]
    assert [
        f"{decimal_price:,.6f}".translate(str.maketrans(",.", ".,"))
        for decimal_price in df_prices["PU_MEDIO"]
    ] == list_cells


def test_read_secondary_market_turns_nd_into_missing(df_prices: pd.DataFrame) -> None:
    """The source writes ``ND`` when it has no curve percentage; it is missing, not text."""
    int_nd = sum(str_line.endswith("\tND") for str_line in _body_lines())
    assert df_prices["PU_DA_CURVA"].isna().sum() == int_nd


def test_read_secondary_market_stamps_the_requested_range_url(df_prices: pd.DataFrame) -> None:
    """Every row carries the URL of the range it came from, in the yyyymmdd the site needs."""
    assert set(df_prices["url"]) == {
        URL_SECONDARY_MARKET.format(dt_start="20261215", dt_end="20261218")
    }


def test_read_secondary_market_rejects_an_inverted_range(tmp_path: Path) -> None:
    """A start after the end is a caller error, raised before any download."""
    with pytest.raises(ValueError, match="after dt_end"):
        read_secondary_market(dt_start=DT_END, dt_end=DT_START, path_cache_dir=tmp_path)


@pytest.mark.parametrize("str_count", ["1.000", "10.000", "1.234", "1e3"])
def test_normalise_secondary_market_rejects_a_non_digit_count(str_count: str) -> None:
    """A dotted or exponent count is a layout change, never a silently rescaled integer."""
    df_raw = pd.DataFrame({"Quantidade": [str_count]})
    with pytest.raises(ValueError, match="plain digits"):
        normalise_secondary_market(df_raw)


def test_normalise_secondary_market_types_a_header_only_frame() -> None:
    """A no-trades range keeps the documented ``Int64`` dtype instead of raw text."""
    df_raw = pd.DataFrame({"Quantidade": pd.Series([], dtype="string")})
    assert str(normalise_secondary_market(df_raw)["QUANTIDADE"].dtype) == "Int64"
