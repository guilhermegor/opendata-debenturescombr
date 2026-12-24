"""Unit tests for the SND debenture register reader (fixture-backed, no network)."""

from datetime import date
from decimal import Decimal
from functools import partial
from pathlib import Path
import shutil

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import CONTRACT_CHARACTERISTICS
from opendata_debenturescombr._internal.utils.characteristics_frame import (
    _to_dot_decimal,
    _to_integer,
)
from opendata_debenturescombr._internal.utils.snd_export import (
    STR_SND_ENCODING,
    strip_preamble,
    to_decimal,
)
from opendata_debenturescombr.characteristics import (
    URL_CHARACTERISTICS,
    URL_CHARACTERISTICS_PRIVATE,
    read_characteristics,
)


PATH_FIXTURES = Path(__file__).parent.parent / "fixtures" / "characteristics"
PATH_FIXTURE = PATH_FIXTURES / "caracteristicas_e.txt"
PATH_FIXTURE_PRIVATE = PATH_FIXTURES / "caracteristicas_e_privadas.txt"
DICT_FIXTURES = {
    URL_CHARACTERISTICS: PATH_FIXTURE,
    URL_CHARACTERISTICS_PRIVATE: PATH_FIXTURE_PRIVATE,
}
DT_DAY = date(2026, 12, 21)


def _fake_download(str_url: str, *, path_dest: Path, int_timeout_s: int = 0) -> Path:
    """Stand in for the HTTP seam by copying the trimmed real export of that URL.

    Parameters
    ----------
    str_url : str
        The URL asked for; an URL outside the two known ones raises ``KeyError``.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    int_timeout_s : int
        Ignored.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the fixture of that URL.
    """
    shutil.copy(DICT_FIXTURES[str_url], path_dest)
    return path_dest


def _serve_text(str_url: str, *, path_dest: Path, int_timeout_s: int = 0, str_text: str) -> Path:
    """Stand in for the download seam, writing ``str_text`` as the export.

    Parameters
    ----------
    str_url : str
        Ignored; the seam's URL argument.
    path_dest : pathlib.Path
        Where the export is written.
    int_timeout_s : int
        Ignored; the seam's timeout argument.
    str_text : str
        The export text, encoded as the source encodes it.

    Returns
    -------
    pathlib.Path
        ``path_dest``.
    """
    path_dest.write_bytes(str_text.encode(STR_SND_ENCODING))
    return path_dest


def _fixture_codes(path_fixture: Path) -> list[str]:
    """Return the ticker of every data line of a fixture, read from its bytes.

    Parameters
    ----------
    path_fixture : pathlib.Path
        A trimmed real export.

    Returns
    -------
    list[str]
        The first column of each line after the header, in source order.
    """
    bytes_body = strip_preamble(path_fixture.read_bytes(), str_first_label="Codigo do Ativo")
    return [
        str_line.split("\t")[0].strip()
        for str_line in bytes_body.decode(STR_SND_ENCODING).splitlines()[1:]
    ]


@pytest.fixture
def df_register(tmp_path: Path) -> pd.DataFrame:
    """Read the fixture through the public function.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Per-test cache directory.

    Returns
    -------
    pd.DataFrame
        The parsed register.
    """
    return read_characteristics(
        dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_fake_download
    )


@pytest.fixture
def df_private(tmp_path: Path) -> pd.DataFrame:
    """Read the private fixture after the public one, sharing one cache directory.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Per-test cache directory, shared by both reads so a common cache key would show.

    Returns
    -------
    pd.DataFrame
        The parsed private register.
    """
    read_characteristics(dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_fake_download)
    return read_characteristics(
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        bool_private=True,
        fn_download=_fake_download,
    )


@pytest.mark.parametrize("path_fixture", [PATH_FIXTURE, PATH_FIXTURE_PRIVATE])
def test_contract_matches_the_source_header(path_fixture: Path) -> None:
    """The pinned contract equals the header both real exports carry (not hand-typed)."""
    bytes_body = strip_preamble(path_fixture.read_bytes(), str_first_label="Codigo do Ativo")
    str_header = bytes_body.decode(STR_SND_ENCODING).splitlines()[0]
    assert tuple(str_col.strip() for str_col in str_header.split("\t")) == (
        CONTRACT_CHARACTERISTICS.tuple_required
    )


def test_read_characteristics_keeps_one_row_per_debenture(df_register: pd.DataFrame) -> None:
    """One output row per data line of the export, codes in source order."""
    bytes_body = strip_preamble(PATH_FIXTURE.read_bytes(), str_first_label="Codigo do Ativo")
    list_lines = bytes_body.decode(STR_SND_ENCODING).splitlines()[1:]
    assert df_register["CODIGO_DO_ATIVO"].tolist() == [
        str_line.split("\t")[0].strip() for str_line in list_lines
    ]


def test_read_characteristics_names_the_repeated_currency_columns(
    df_register: pd.DataFrame,
) -> None:
    """Each ``Unidade Monetaria`` is named after the nominal value it precedes."""
    assert {
        "UNIDADE_MONETARIA_VALOR_NOMINAL_NA_EMISSAO",
        "UNIDADE_MONETARIA_VALOR_NOMINAL_ATUAL",
    } <= set(df_register.columns)


@pytest.mark.parametrize(
    ("str_column", "type_expected"),
    [
        ("DATA_DE_VENCIMENTO", date),
        ("VALOR_NOMINAL_ATUAL", Decimal),
        ("CNPJ", str),
    ],
)
def test_read_characteristics_types_the_cells(
    df_register: pd.DataFrame, *, str_column: str, type_expected: type
) -> None:
    """Dates are ``date``, nominal values ``Decimal`` (never float), codes stay text."""
    assert isinstance(df_register[str_column].iloc[0], type_expected)


def test_read_characteristics_counts_are_nullable_integers(df_register: pd.DataFrame) -> None:
    """Zero-padded counts become ``Int64``."""
    assert str(df_register["QUANTIDADE_EMITIDA"].dtype) == "Int64"


def test_read_characteristics_parses_the_decimal_comma(df_register: pd.DataFrame) -> None:
    """``500,00025`` is read as the exact decimal it writes."""
    assert df_register["VALOR_NOMINAL_ATUAL"].iloc[1] == Decimal("500.00025")


def test_read_characteristics_turns_the_dash_placeholder_into_missing(
    df_register: pd.DataFrame,
) -> None:
    """The source writes ``-`` for "not applicable"; no cell keeps it as text."""
    assert not df_register.astype("string").eq("-").any().any()


def test_read_characteristics_stamps_the_source_url(df_register: pd.DataFrame) -> None:
    """Every row carries the URL it came from."""
    assert set(df_register["url"]) == {URL_CHARACTERISTICS}


def test_read_characteristics_keeps_the_day_count_basis_as_text(df_register: pd.DataFrame) -> None:
    """``Juros Criterio Novo - Prazo`` is a basis ("252", "UTI", "COM"), not a count."""
    assert "UTI" in set(df_register["JUROS_CRITERIO_NOVO_PRAZO"].dropna())


def test_to_integer_reads_a_negative_padded_before_its_sign() -> None:
    """The private register carries ``000000-75000`` in a quantity column."""
    assert _to_integer(pd.Series(["000000-75000"], dtype="string")).tolist() == [-75000]


def test_read_characteristics_private_reads_the_private_rows(df_private: pd.DataFrame) -> None:
    """``bool_private=True`` returns the private export, not the cached public one."""
    assert df_private["CODIGO_DO_ATIVO"].tolist() == _fixture_codes(PATH_FIXTURE_PRIVATE)


def test_read_characteristics_private_reads_the_real_negative_quantity(
    df_private: pd.DataFrame,
) -> None:
    """The real private row ``000000-75000`` is the quantity ``-75000``."""
    df_row = df_private[df_private["CODIGO_DO_ATIVO"] == "VCCS21"]
    assert df_row["QUANTIDADE_EM_MERCADO"].tolist() == [-75000]


def test_read_characteristics_private_stamps_the_private_url(df_private: pd.DataFrame) -> None:
    """The ``url`` column carries the exact ``tip_deb=privadas`` URL that was fetched."""
    assert set(df_private["url"]) == {URL_CHARACTERISTICS_PRIVATE}


def test_read_characteristics_populations_share_no_ticker() -> None:
    """A debenture is public or private, never both, so the two reads concatenate."""
    assert not set(_fixture_codes(PATH_FIXTURE)) & set(_fixture_codes(PATH_FIXTURE_PRIVATE))


def test_read_characteristics_rejects_a_dropped_currency_column(tmp_path: Path) -> None:
    """Losing one ``Unidade Monetaria`` must raise, not mis-name the survivor."""
    str_text = PATH_FIXTURE.read_bytes().decode(STR_SND_ENCODING)
    str_bad = str_text.replace("Unidade Monetaria", "Moeda", 1)

    with pytest.raises(ValueError, match="currency columns"):
        read_characteristics(
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_serve_text, str_text=str_bad),
        )


def test_read_characteristics_rejects_a_moved_currency_column(tmp_path: Path) -> None:
    """A ``Unidade Monetaria`` moved off its nominal value must raise, though none is lost."""
    str_text = PATH_FIXTURE.read_bytes().decode(STR_SND_ENCODING)
    str_bad = str_text.replace(
        "Quantidade Permutada fora do SND\tUnidade Monetaria",
        "Unidade Monetaria\tQuantidade Permutada fora do SND",
        1,
    )

    with pytest.raises(ValueError, match="currency columns"):
        read_characteristics(
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_serve_text, str_text=str_bad),
        )


def test_read_characteristics_rejects_a_trailing_extra_currency_column(tmp_path: Path) -> None:
    """A ``Unidade Monetaria`` appended as the last header label must raise."""
    str_text = PATH_FIXTURE.read_bytes().decode(STR_SND_ENCODING)
    int_header_end = str_text.index("\n", str_text.index("Codigo do Ativo"))
    str_bad = (
        str_text[:int_header_end].rstrip("\r") + "\tUnidade Monetaria" + str_text[int_header_end:]
    )

    with pytest.raises(ValueError, match="currency columns"):
        read_characteristics(
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_serve_text, str_text=str_bad),
        )


def test_to_decimal_rejects_a_malformed_cell_as_value_error() -> None:
    """``3,5%`` raises ``ValueError`` (not ``InvalidOperation``), as documented."""
    with pytest.raises(ValueError, match="malformed decimal"):
        to_decimal(pd.Series(["3,5%"], dtype="string"))


def _last_cell(str_label: str) -> str:
    """Return the fixture's last data line's raw cell under ``str_label``."""
    list_lines = PATH_FIXTURE.read_bytes().decode(STR_SND_ENCODING).splitlines()
    str_header = next(
        str_line for str_line in list_lines if str_line.startswith("Codigo do Ativo")
    )
    list_header = [str_col.strip() for str_col in str_header.split("\t")]
    return list_lines[-1].split("\t")[list_header.index(str_label)].strip()


@pytest.mark.parametrize(
    ("str_column", "str_label"),
    [
        ("PERCENTUAL_MULTIPLICADOR_RENTABILIDADE", "Percentual Multiplicador/Rentabilidade"),
        ("AMORTIZACAO_TAXA", "Amortizacao - Taxa"),
    ],
)
def test_read_characteristics_reads_the_decimal_point_columns(
    df_register: pd.DataFrame, *, str_column: str, str_label: str
) -> None:
    """These two columns write ``100.5``, not ``100,5``: the point is the decimal mark."""
    assert df_register[str_column].iloc[-1] == Decimal(_last_cell(str_label))


@pytest.mark.parametrize("str_cell", ["3.5", "0.035", "12.34,56", "1,2,3"])
def test_to_decimal_rejects_a_shape_that_is_not_decimal_comma(str_cell: str) -> None:
    """A point that is not a thousands group is refused, never dropped (``3.5`` -> 35)."""
    with pytest.raises(ValueError, match="decimal-comma"):
        to_decimal(pd.Series([str_cell], dtype="string"))


def test_to_decimal_keeps_a_thousands_grouped_value() -> None:
    """``1.234,56`` stays valid."""
    assert to_decimal(pd.Series(["1.234,56"], dtype="string")).tolist() == [Decimal("1234.56")]


def test_to_dot_decimal_rejects_a_comma() -> None:
    """A decimal-point column that starts writing commas is a layout change."""
    with pytest.raises(ValueError, match="decimal-point"):
        _to_dot_decimal(pd.Series(["100,5"], dtype="string"))


def test_read_characteristics_rejects_labels_that_collide(tmp_path: Path) -> None:
    """An added ``SERIE`` beside ``Serie`` would give two columns one name."""
    str_text = PATH_FIXTURE.read_bytes().decode(STR_SND_ENCODING)
    str_bad = str_text.replace("\tSerie\t", "\tSerie\tSERIE\t", 1)
    with pytest.raises(ValueError, match="collide"):
        read_characteristics(
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_serve_text, str_text=str_bad),
        )
