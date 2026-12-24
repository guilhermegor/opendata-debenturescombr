"""Unit tests for the SND conversions and swaps reader (fixture-backed, no network)."""

from datetime import date
from functools import partial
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
from opendata_debenturescombr._internal.utils.tabular_reader import ContractError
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


_STR_HEAD = (
    "Titulo\r\n\r\nC\xf3digo do Ativo\tNome da Empresa\tInicio (dd/mm/aaaa)\t"
    "Fim (dd/mm/aaaa)\tClasse\tParidade\tSitua\xe7\xe3o\t\r\n"
)
_STR_ROW = "AAAA11\tEMP\t01/11/2002\t{fim}\t-\tx\tRegistrado\r\n"


def _download_text(
    str_url: str, *, path_dest: Path, int_timeout_s: int = 0, str_text: str = ""
) -> Path:
    """Write fixed latin-1 text to the cache path (bind ``str_text`` with ``partial``)."""
    path_dest.write_bytes(str_text.encode(STR_SND_ENCODING))
    return path_dest


def _download_recording(
    str_url: str, *, path_dest: Path, int_timeout_s: int = 0, list_urls: list[str]
) -> Path:
    """Record the requested URL, then serve the fixture (bind ``list_urls`` with ``partial``)."""
    list_urls.append(str_url)
    return _fake_download(str_url, path_dest=path_dest)


def _read_text(str_text: str, *, path_cache: Path) -> pd.DataFrame:
    """Read a synthetic export through the public function."""
    return read_conversions_swaps(
        dt_reference=DT_DAY,
        path_cache_dir=path_cache,
        fn_download=partial(_download_text, str_text=str_text),
    )


def test_read_conversions_swaps_lists_the_literal_codes(df_swaps: pd.DataFrame) -> None:
    """The six fixture codes, not derived from the helpers under test."""
    assert df_swaps["CODIGO_DO_ATIVO"].tolist() == [f"TCTB{i}2" for i in range(1, 7)]


def test_read_conversions_swaps_downloads_the_literal_url(tmp_path: Path) -> None:
    """The reader asks for the real export URL."""
    list_urls: list[str] = []
    read_conversions_swaps(
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_download_recording, list_urls=list_urls),
    )
    assert list_urls == [
        "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
        "conversoes-permutas_e.asp"
    ]


def test_read_conversions_swaps_parses_a_closed_window(tmp_path: Path) -> None:
    """A real end date becomes a ``date``."""
    df_out = _read_text(_STR_HEAD + _STR_ROW.format(fim="31/12/2030"), path_cache=tmp_path)
    assert df_out["FIM"].iloc[0] == date(2030, 12, 31)


def test_read_conversions_swaps_turns_a_blank_end_into_missing(tmp_path: Path) -> None:
    """A blank ``Fim`` is missing."""
    df_out = _read_text(_STR_HEAD + _STR_ROW.format(fim=""), path_cache=tmp_path)
    assert df_out["FIM"].isna().all()


def test_read_conversions_swaps_rejects_a_malformed_date_and_evicts(tmp_path: Path) -> None:
    """A date of another shape raises and the cached file is removed."""
    with pytest.raises(ValueError, match="time data"):
        _read_text(_STR_HEAD + _STR_ROW.format(fim="2030-12-31"), path_cache=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_conversions_swaps_evicts_on_a_missing_column(tmp_path: Path) -> None:
    """A header lacking a required column raises ``ContractError`` and evicts the file."""
    str_cut = _STR_HEAD.replace("\tSitua\xe7\xe3o", "")
    with pytest.raises(ContractError):
        _read_text(
            str_cut + _STR_ROW.format(fim="").rsplit("\t", 1)[0] + "\r\n", path_cache=tmp_path
        )
    assert not list(tmp_path.glob("*.txt"))


def test_read_conversions_swaps_rejects_an_extra_header_column(tmp_path: Path) -> None:
    """A new named column raises instead of passing through, and evicts the file."""
    str_wide = _STR_HEAD.replace("Situa\xe7\xe3o\t", "Situa\xe7\xe3o\tExtra")
    with pytest.raises(ValueError, match="header differs"):
        _read_text(str_wide + _STR_ROW.format(fim=""), path_cache=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_conversions_swaps_rejects_a_short_row(tmp_path: Path) -> None:
    """A row with fewer cells than the header raises instead of padding."""
    with pytest.raises(ValueError, match="unexpected width"):
        _read_text(_STR_HEAD + "AAAA11\tEMP\t01/11/2002\r\n", path_cache=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_conversions_swaps_rejects_data_past_the_last_column(tmp_path: Path) -> None:
    """A row with data in the trailing cell raises instead of being dropped."""
    with pytest.raises(ValueError, match="unexpected width"):
        _read_text(
            _STR_HEAD + _STR_ROW.format(fim="").rstrip() + "\textra\r\n", path_cache=tmp_path
        )


def test_read_conversions_swaps_keeps_typed_columns_when_empty(tmp_path: Path) -> None:
    """A header-only export is an empty frame with the full column list and its dtypes."""
    df_out = _read_text(_STR_HEAD + "NOTAS: x\r\n", path_cache=tmp_path)
    assert (len(df_out), [(str_col, str(dtype)) for str_col, dtype in df_out.dtypes.items()]) == (
        0,
        LIST_EMPTY_DTYPES,
    )


LIST_EMPTY_DTYPES = [
    ("CODIGO_DO_ATIVO", "string"),
    ("NOME_DA_EMPRESA", "string"),
    ("INICIO", "object"),
    ("FIM", "object"),
    ("CLASSE", "string"),
    ("PARIDADE", "string"),
    ("SITUACAO", "string"),
    ("url", "string"),
    ("updated_at", "datetime64[ns, UTC]"),
    ("source_key", "string"),
    ("package_version", "string"),
    ("ingestion_run_id", "string"),
    ("content_hash", "string"),
]


@pytest.mark.parametrize("str_code", ["C", "CP", "NCP"])
def test_read_conversions_swaps_keeps_a_real_class_code(*, tmp_path: Path, str_code: str) -> None:
    """A real ``Classe`` code is kept as text, not treated as the ``-`` placeholder."""
    df_out = _read_text(
        _STR_HEAD + _STR_ROW.format(fim="").replace("\t-\t", f"\t{str_code}\t"),
        path_cache=tmp_path,
    )
    assert df_out["CLASSE"].tolist() == [str_code]


@pytest.mark.parametrize(
    "str_open", ["Indeterminada", "Indeterminado", "INDETERMINADA", "indeterminado"]
)
def test_read_conversions_swaps_accepts_open_ended_variants(
    *, tmp_path: Path, str_open: str
) -> None:
    """Gender and letter-case variants of the open-ended marker are missing, not errors."""
    df_out = _read_text(_STR_HEAD + _STR_ROW.format(fim=str_open), path_cache=tmp_path)
    assert df_out["FIM"].isna().tolist() == [True]


def test_read_conversions_swaps_rejects_a_trailing_tab_moved_to_the_rows(tmp_path: Path) -> None:
    """Rows wider than a header without trailing tab raise instead of shifting columns."""
    str_head = _STR_HEAD.replace("\t\r\n", "\r\n")
    str_row = _STR_ROW.format(fim="").replace("\r\n", "\t\r\n")
    with pytest.raises(ValueError, match="unexpected width"):
        _read_text(str_head + str_row, path_cache=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


@pytest.mark.parametrize(
    ("str_old", "str_new", "str_col"),
    [
        ("AAAA11", '"AAAA11"', "CODIGO_DO_ATIVO"),
        ("EMP", '"EMP X', "NOME_DA_EMPRESA"),
        ("01/11/2002", '"01/11/2002', "INICIO"),
        ("\tx\t", '\t"x\t', "PARIDADE"),
        ("Registrado", 'Registrado"', "SITUACAO"),
    ],
)
def test_read_conversions_swaps_rejects_a_quote_in_any_text_column(
    *, tmp_path: Path, str_old: str, str_new: str, str_col: str
) -> None:
    """A quoted data cell keeps its quotes under ``QUOTE_NONE``, so any column's is refused."""
    str_row = _STR_ROW.format(fim="").replace(str_old, str_new)
    with pytest.raises(ValueError, match=f"cell with a quote in column {str_col}$"):
        _read_text(_STR_HEAD + str_row, path_cache=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_conversions_swaps_wraps_a_later_wider_row_parser_error(tmp_path: Path) -> None:
    """A normal row then a wider one fails in the pandas parse as an SND-context ValueError."""
    str_wide = _STR_ROW.format(fim="").rstrip() + "\tx\ty\tz\r\n"
    with pytest.raises(
        ValueError,
        match=r"export could not be parsed \(line numbers count from the header row\)",
    ) as info:
        _read_text(_STR_HEAD + _STR_ROW.format(fim="") + str_wide, path_cache=tmp_path)
    assert type(info.value) is ValueError
    assert isinstance(info.value.__cause__, pd.errors.ParserError)
    assert not list(tmp_path.glob("*.txt"))


def test_read_conversions_swaps_rejects_a_row_wider_than_the_header(
    tmp_path: Path,
) -> None:
    """Pandas shifts such a row into an index, so the width check is what rejects it."""
    with pytest.raises(ValueError, match="unexpected width"):
        _read_text(
            _STR_HEAD + _STR_ROW.format(fim="").rstrip() + "\tx\ty\tz\r\n", path_cache=tmp_path
        )
    assert not list(tmp_path.glob("*.txt"))


@pytest.mark.parametrize(
    ("str_line", "str_message"),
    [
        ("\t\t\t\t\t\t", "without an asset code"),
        ("   ", "unexpected width"),
        ("-\tEMP\t01/11/2002\t\t-\tx\tRegistrado", "without an asset code"),
    ],
)
def test_read_conversions_swaps_rejects_a_row_without_an_asset_code(
    *, tmp_path: Path, str_line: str, str_message: str
) -> None:
    """Tab-only, spaces-only and ``-`` code rows are rejected and the cache is evicted."""
    with pytest.raises(ValueError, match=str_message):
        _read_text(_STR_HEAD + str_line + "\r\n", path_cache=tmp_path)
    assert not list(tmp_path.glob("*.txt"))


def test_read_conversions_swaps_treats_trailing_whitespace_as_padding(tmp_path: Path) -> None:
    """Spaces after the last column are padding, not data."""
    df_out = _read_text(
        _STR_HEAD + _STR_ROW.format(fim="").rstrip() + "\t  \r\n", path_cache=tmp_path
    )
    assert df_out["CODIGO_DO_ATIVO"].tolist() == ["AAAA11"]


def test_read_conversions_swaps_evicts_on_a_headerless_export(tmp_path: Path) -> None:
    """The no-header path leaves nothing in the cache."""
    with pytest.raises(ValueError, match="without a header row"):
        read_conversions_swaps(
            dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_serve_bad
        )
    assert not list(tmp_path.glob("*.txt"))


def test_read_conversions_swaps_keeps_a_latin1_next_line_byte_inside_a_cell(
    tmp_path: Path,
) -> None:
    """Byte ``0x85`` in a text cell is not a line break."""
    df_out = _read_text(
        _STR_HEAD + _STR_ROW.format(fim="").replace("EMP", "A\x85B"), path_cache=tmp_path
    )
    assert df_out["NOME_DA_EMPRESA"].iloc[0] == "A\x85B"
