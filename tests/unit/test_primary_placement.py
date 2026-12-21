"""Unit tests for the SND primary-market placement readers (fixture-backed, no network)."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from functools import partial
from pathlib import Path
import shutil

import pandas as pd
import pytest

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_DISTRIBUTION_PROGRAMS,
    CONTRACT_PLACEMENT_COMMISSION,
    CONTRACT_PLACEMENT_DESTINATION,
    STR_FIRST_LABEL_COMMISSION,
    STR_FIRST_LABEL_DESTINATION,
    STR_FIRST_LABEL_PROGRAMS,
)
from opendata_debenturescombr._internal.utils.primary_placement_frame import (
    merge_destination_header,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr.primary_placement import (
    URL_DISTRIBUTION_PROGRAMS,
    URL_PLACEMENT_COMMISSION,
    URL_PLACEMENT_DESTINATION,
    read_distribution_programs,
    read_placement_commission,
    read_placement_destination,
)


PATH_FIXTURES = Path(__file__).parent.parent / "fixtures" / "primary_placement"
PATH_COMMISSION = PATH_FIXTURES / "colocacao_comissao_e.txt"
PATH_DESTINATION = PATH_FIXTURES / "destinodecolocacao_e.txt"
PATH_PROGRAMS = PATH_FIXTURES / "programa_distribuicao_e.txt"
DT_DAY = date(2026, 12, 21)


def _fake_download(
    str_url: str, *, path_dest: Path, path_fixture: Path, int_timeout_s: int = 0
) -> Path:
    """Stand in for the HTTP seam by copying one trimmed real export.

    Parameters
    ----------
    str_url : str
        Ignored; the fixture is served whatever the URL.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    path_fixture : pathlib.Path
        The fixture to serve.
    int_timeout_s : int
        Ignored.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the fixture.
    """
    shutil.copy(path_fixture, path_dest)
    return path_dest


def _serve(path_fixture: Path) -> Callable[..., Path]:
    """Bind the download seam to one fixture."""
    return partial(_fake_download, path_fixture=path_fixture)


def _body_lines(path_fixture: Path, *, str_first_label: str) -> list[list[str]]:
    """Return the fixture's header and data lines split into stripped cells, preamble gone."""
    bytes_body = strip_preamble(path_fixture.read_bytes(), str_first_label=str_first_label)
    return [
        [str_cell.strip() for str_cell in str_line.split("\t")]
        for str_line in bytes_body.decode(STR_SND_ENCODING).splitlines()
    ]


@pytest.fixture
def df_commission(tmp_path: Path) -> pd.DataFrame:
    """Read the commission fixture through the public function."""
    return read_placement_commission(
        dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_serve(PATH_COMMISSION)
    )


@pytest.fixture
def df_destination(tmp_path: Path) -> pd.DataFrame:
    """Read the destination fixture through the public function."""
    return read_placement_destination(
        dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_serve(PATH_DESTINATION)
    )


@pytest.fixture
def df_programs(tmp_path: Path) -> pd.DataFrame:
    """Read the programs fixture through the public function."""
    return read_distribution_programs(
        dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=_serve(PATH_PROGRAMS)
    )


def test_commission_contract_matches_the_source_header() -> None:
    """The pinned contract equals the header the real export carries."""
    list_lines = _body_lines(PATH_COMMISSION, str_first_label=STR_FIRST_LABEL_COMMISSION)
    assert tuple(list_lines[0]) == CONTRACT_PLACEMENT_COMMISSION.tuple_required


def test_programs_contract_matches_the_source_header() -> None:
    """The pinned contract equals the header the real export carries."""
    list_lines = _body_lines(PATH_PROGRAMS, str_first_label=STR_FIRST_LABEL_PROGRAMS)
    assert tuple(list_lines[0]) == CONTRACT_DISTRIBUTION_PROGRAMS.tuple_required


@pytest.mark.parametrize(("int_col", "int_group_col"), [(21, 21), (22, 21), (47, 47), (48, 47)])
def test_destination_contract_joins_class_and_column_labels(
    *, int_col: int, int_group_col: int
) -> None:
    """Each pair column is named by the class label above it plus its own label."""
    list_lines = _body_lines(PATH_DESTINATION, str_first_label=STR_FIRST_LABEL_DESTINATION)
    assert CONTRACT_PLACEMENT_DESTINATION.tuple_required[int_col] == (
        f"{list_lines[0][int_group_col]} {list_lines[1][int_col]}"
    )


def test_destination_header_keeps_the_label_only_in_the_first_row() -> None:
    """The last column has a first-row label only (``Observacao:``) and keeps it."""
    bytes_body = strip_preamble(
        PATH_DESTINATION.read_bytes(), str_first_label=STR_FIRST_LABEL_DESTINATION
    )
    str_header = merge_destination_header(bytes_body).decode(STR_SND_ENCODING).splitlines()[0]
    assert str_header.split("\t")[-1] == "Observação:"


def test_commission_keeps_one_row_per_asset(df_commission: pd.DataFrame) -> None:
    """One output row per data line, asset codes in source order."""
    list_lines = _body_lines(PATH_COMMISSION, str_first_label=STR_FIRST_LABEL_COMMISSION)[1:]
    assert df_commission["CODIGO_DO_ATIVO"].tolist() == [row[1] for row in list_lines]


def test_commission_registration_date_is_a_date(df_commission: pd.DataFrame) -> None:
    """``dd/mm/yyyy`` becomes ``date``."""
    str_raw = _body_lines(PATH_COMMISSION, str_first_label=STR_FIRST_LABEL_COMMISSION)[1][3]
    day, month, year = (int(str_part) for str_part in str_raw.split("/"))
    assert df_commission["DATA_DE_REGISTRO_CVM"].iloc[0] == date(year, month, day)


def test_commission_volume_is_an_exact_decimal(df_commission: pd.DataFrame) -> None:
    """The decimal comma is read as the exact decimal the source writes."""
    str_raw = _body_lines(PATH_COMMISSION, str_first_label=STR_FIRST_LABEL_COMMISSION)[1][12]
    assert df_commission["VOLUME_EM_MOEDA_DA_EMISSAO"].iloc[0] == Decimal(
        str_raw.replace(".", "").replace(",", ".")
    )


def test_commission_names_percent_and_dollar_labels(df_commission: pd.DataFrame) -> None:
    """``%`` and ``US$`` labels get a readable UPPER_SNAKE name."""
    assert {"PERCENT_TOTAL_DE_COMISSAO", "VOLUME_EM_US"} <= set(df_commission.columns)


def test_commission_stamps_the_source_url(df_commission: pd.DataFrame) -> None:
    """Every row carries the URL it came from."""
    assert set(df_commission["url"]) == {URL_PLACEMENT_COMMISSION}


def test_destination_keeps_one_row_per_asset(df_destination: pd.DataFrame) -> None:
    """One output row per data line (the two header rows are not data)."""
    list_lines = _body_lines(PATH_DESTINATION, str_first_label=STR_FIRST_LABEL_DESTINATION)[2:]
    assert df_destination["ATIVO"].tolist() == [row[0] for row in list_lines]


def test_destination_names_the_class_columns_after_both_labels(
    df_destination: pd.DataFrame,
) -> None:
    """The investor-class label prefixes its pair of columns."""
    assert {
        "PESSOAS_FISICAS_PUBLICO_EM_GERAL_QUANTIDADE_DE_SUBSCRITORES",
        "PESSOAS_FISICAS_PUBLICO_EM_GERAL_QUANTIDADE_SUBSCRITA",
    } <= set(df_destination.columns)


def test_destination_counts_are_nullable_integers(df_destination: pd.DataFrame) -> None:
    """Counts written with ``.`` thousands separators become ``Int64``."""
    assert str(df_destination["QUANTIDADE_EMITIDA"].dtype) == "Int64"


def test_destination_parses_the_thousands_separator(df_destination: pd.DataFrame) -> None:
    """``17.000`` is seventeen thousand, not 17."""
    str_raw = _body_lines(PATH_DESTINATION, str_first_label=STR_FIRST_LABEL_DESTINATION)[2][4]
    assert df_destination["QUANTIDADE_EMITIDA"].iloc[0] == int(str_raw.replace(".", ""))


def test_destination_turns_the_dash_placeholder_into_missing(
    df_destination: pd.DataFrame,
) -> None:
    """The source writes ``-`` for "none"; it is missing, not text."""
    assert df_destination["QUANTIDADE_CANCELADA"].isna().all()


def test_destination_nominal_value_is_an_exact_decimal(df_destination: pd.DataFrame) -> None:
    """``10.000,000000`` is read as the exact decimal it writes."""
    str_raw = _body_lines(PATH_DESTINATION, str_first_label=STR_FIRST_LABEL_DESTINATION)[2][3]
    assert df_destination["VALOR_NOMINAL_NA_DATA_DE_EMISSAO"].iloc[0] == Decimal(
        str_raw.replace(".", "").replace(",", ".")
    )


def test_destination_start_date_is_a_date(df_destination: pd.DataFrame) -> None:
    """``dd/mm/yyyy`` becomes ``date``."""
    assert isinstance(df_destination["DATA_DO_INICIO_DE_DISTRIBUICAO"].iloc[0], date)


def test_destination_stamps_the_source_url(df_destination: pd.DataFrame) -> None:
    """Every row carries the URL it came from."""
    assert set(df_destination["url"]) == {URL_PLACEMENT_DESTINATION}


def test_programs_keep_one_row_per_program(df_programs: pd.DataFrame) -> None:
    """One output row per data line, program codes in source order."""
    list_lines = _body_lines(PATH_PROGRAMS, str_first_label=STR_FIRST_LABEL_PROGRAMS)[1:]
    assert df_programs["PROGRAMA_DISTRIBUICAO"].tolist() == [row[0] for row in list_lines]


def test_programs_volume_is_an_exact_decimal(df_programs: pd.DataFrame) -> None:
    """The volume is a ``Decimal``, never a float."""
    str_raw = _body_lines(PATH_PROGRAMS, str_first_label=STR_FIRST_LABEL_PROGRAMS)[1][3]
    assert df_programs["VOLUME_TOTAL"].iloc[0] == Decimal(str_raw)


def test_commission_thousands_grouped_volume_keeps_its_magnitude(
    df_commission: pd.DataFrame,
) -> None:
    """``155.659,00`` is read as 155659.00: the dot is a thousands group, not a decimal mark."""
    str_raw = _body_lines(PATH_COMMISSION, str_first_label=STR_FIRST_LABEL_COMMISSION)[-1][12]
    assert df_commission["VOLUME_EM_MOEDA_DA_EMISSAO"].iloc[-1] == Decimal(
        str_raw.replace(".", "").replace(",", ".")
    )


def test_programs_stamp_the_source_url(df_programs: pd.DataFrame) -> None:
    """Every row carries the URL it came from."""
    assert set(df_programs["url"]) == {URL_DISTRIBUTION_PROGRAMS}
