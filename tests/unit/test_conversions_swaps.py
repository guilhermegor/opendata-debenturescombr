"""Unit tests for the SND conversions and swaps reader (fixture-backed, no network)."""

from datetime import date
from pathlib import Path
import shutil

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts.conversions_swaps import (
    CONTRACT_CONVERSIONS_SWAPS,
    STR_FIRST_LABEL_CONVERSIONS,
)
from opendata_debenturescombr._internal.utils.snd_export import (
    STR_SND_ENCODING,
    strip_footer,
    strip_preamble,
)
from opendata_debenturescombr.conversions_swaps import (
    URL_CONVERSIONS_SWAPS,
    read_conversions_swaps,
)


PATH_FIXTURE = (
    Path(__file__).parent.parent / "fixtures" / "conversions_swaps" / "conversoes-permutas_e.txt"
)
DT_DAY = date(2026, 12, 21)


def _fake_download(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Stand in for the HTTP seam by copying the real export.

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


def _serve_bad(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Serve an export with no header row.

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
        ``path_dest``, now holding text without a header.
    """
    path_dest.write_bytes(b"nothing here\r\n")
    return path_dest


def _data_lines() -> list[list[str]]:
    """Split the fixture's data rows (between header and ``NOTAS:``) into cells.

    Returns
    -------
    list of list of str
        One list of tab-separated cells per data row.
    """
    bytes_body = strip_footer(
        strip_preamble(PATH_FIXTURE.read_bytes(), str_first_label=STR_FIRST_LABEL_CONVERSIONS),
        str_footer_label="NOTAS:",
    )
    return [
        str_line.split("\t") for str_line in bytes_body.decode(STR_SND_ENCODING).splitlines()[1:]
    ]


@pytest.fixture
def df_swaps(tmp_path: Path) -> pd.DataFrame:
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
    return read_conversions_swaps(
        dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_fake_download
    )


def test_contract_matches_the_source_header() -> None:
    """The pinned contract equals the header the real export carries (not hand-typed)."""
    bytes_body = strip_preamble(
        PATH_FIXTURE.read_bytes(), str_first_label=STR_FIRST_LABEL_CONVERSIONS
    )
    str_header = bytes_body.decode(STR_SND_ENCODING).splitlines()[0]
    assert tuple(str_col.strip() for str_col in str_header.split("\t") if str_col.strip()) == (
        CONTRACT_CONVERSIONS_SWAPS.tuple_required
    )


def test_read_conversions_swaps_keeps_one_row_per_asset_without_the_legend(
    df_swaps: pd.DataFrame,
) -> None:
    """One output row per data line; the ``NOTAS:`` legend is not a row."""
    assert df_swaps["CODIGO_DO_ATIVO"].tolist() == [list_cells[0] for list_cells in _data_lines()]


def test_read_conversions_swaps_names_columns_after_the_source(df_swaps: pd.DataFrame) -> None:
    """UPPER_SNAKE source labels, date format hints dropped, no unnamed trailing column."""
    assert df_swaps.columns.tolist()[:7] == [
        "CODIGO_DO_ATIVO",
        "NOME_DA_EMPRESA",
        "INICIO",
        "FIM",
        "CLASSE",
        "PARIDADE",
        "SITUACAO",
    ]


def test_read_conversions_swaps_parses_the_start_date(df_swaps: pd.DataFrame) -> None:
    """``01/11/2002`` becomes a ``date``."""
    assert df_swaps["INICIO"].iloc[0] == date(2002, 11, 1)


def test_read_conversions_swaps_turns_indeterminada_into_missing(df_swaps: pd.DataFrame) -> None:
    """An open-ended window has no end date, not a parse error."""
    assert df_swaps["FIM"].isna().all()


def test_read_conversions_swaps_turns_the_dash_placeholder_into_missing(
    df_swaps: pd.DataFrame,
) -> None:
    """``Classe`` ``-`` is missing, not text."""
    assert df_swaps["CLASSE"].isna().all()


def test_read_conversions_swaps_keeps_accented_text(df_swaps: pd.DataFrame) -> None:
    """latin-1 text is decoded, not mangled."""
    assert df_swaps["PARIDADE"].iloc[0] == "Fração ideal do empreendimento"


def test_read_conversions_swaps_stamps_the_source_url(df_swaps: pd.DataFrame) -> None:
    """Every row carries the URL it came from."""
    assert set(df_swaps["url"]) == {URL_CONVERSIONS_SWAPS}


def test_read_conversions_swaps_rejects_an_export_without_header(tmp_path: Path) -> None:
    """A changed layout raises instead of guessing."""
    with pytest.raises(ValueError, match="without a header row"):
        read_conversions_swaps(
            dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_serve_bad
        )
