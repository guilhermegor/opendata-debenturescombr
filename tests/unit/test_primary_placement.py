"""Unit tests for the SND primary-market placement readers (fixture-backed, no network)."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from functools import partial
import logging
from pathlib import Path
import re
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
    _to_integer,
    merge_destination_header,
)
from opendata_debenturescombr._internal.utils.retry import LogEmitter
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
    decimal_volume = df_commission["VOLUME_EM_MOEDA_DA_EMISSAO"].iloc[0]
    assert (type(decimal_volume), decimal_volume) == (
        Decimal,
        Decimal(str_raw.replace(".", "").replace(",", ".")),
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


def test_destination_investor_class_pair_holds_the_exact_source_counts(
    df_destination: pd.DataFrame,
) -> None:
    """``AGRU12`` has 1.608 subscribers holding 253.118 under the first investor class."""
    str_class = "PESSOAS_FISICAS_PUBLICO_EM_GERAL"
    ser_row = df_destination.set_index("ATIVO").loc[
        "AGRU12", [f"{str_class}_QUANTIDADE_DE_SUBSCRITORES", f"{str_class}_QUANTIDADE_SUBSCRITA"]
    ]
    assert ser_row.tolist() == [1608, 253118]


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
    decimal_nominal = df_destination["VALOR_NOMINAL_NA_DATA_DE_EMISSAO"].iloc[0]
    assert (type(decimal_nominal), decimal_nominal) == (
        Decimal,
        Decimal(str_raw.replace(".", "").replace(",", ".")),
    )


def test_destination_start_date_is_a_date(df_destination: pd.DataFrame) -> None:
    """``dd/mm/yyyy`` becomes ``date``."""
    assert df_destination["DATA_DO_INICIO_DE_DISTRIBUICAO"].iloc[0] == date(2013, 3, 28)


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
    decimal_volume = df_programs["VOLUME_TOTAL"].iloc[0]
    assert (type(decimal_volume), decimal_volume) == (Decimal, Decimal(str_raw))


def test_commission_thousands_grouped_volume_keeps_its_magnitude(
    df_commission: pd.DataFrame,
) -> None:
    """``155.659,00`` is read as 155659.00: the dot is a thousands group, not a decimal mark."""
    str_raw = _body_lines(PATH_COMMISSION, str_first_label=STR_FIRST_LABEL_COMMISSION)[-1][12]
    decimal_volume = df_commission["VOLUME_EM_MOEDA_DA_EMISSAO"].iloc[-1]
    assert (type(decimal_volume), decimal_volume) == (
        Decimal,
        Decimal(str_raw.replace(".", "").replace(",", ".")),
    )


def test_programs_stamp_the_source_url(df_programs: pd.DataFrame) -> None:
    """Every row carries the URL it came from."""
    assert set(df_programs["url"]) == {URL_DISTRIBUTION_PROGRAMS}


_DICT_READERS = {
    "commission": (read_placement_commission, PATH_COMMISSION, 3),
    "destination": (read_placement_destination, PATH_DESTINATION, 4),
    "programs": (read_distribution_programs, PATH_PROGRAMS, 3),
}
_LIST_KINDS = sorted(_DICT_READERS)
_DICT_EXPORT_NAMES = {
    "commission": "snd-placement-commission",
    "destination": "snd-placement-destination",
    "programs": "snd-distribution-programs",
}
_URL_BASE = "https://www.debentures.com.br/exploreosnd/consultaadados/mercadoprimario/"


def _write_export(
    str_url: str,
    *,
    path_dest: Path,
    int_timeout_s: int = 0,
    bytes_export: bytes,
    list_urls: list[str],
) -> Path:
    """Stand in for the HTTP seam by writing fixed bytes and recording the URL.

    Parameters
    ----------
    str_url : str
        Recorded in ``list_urls``.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    int_timeout_s : int
        Ignored.
    bytes_export : bytes
        What the download writes.
    list_urls : list of str
        Receives each requested URL.

    Returns
    -------
    pathlib.Path
        ``path_dest``.
    """
    list_urls.append(str_url)
    path_dest.write_bytes(bytes_export)
    return path_dest


def _read_bytes(
    str_kind: str, *, bytes_export: bytes, path_cache_dir: Path, list_urls: list[str]
) -> pd.DataFrame:
    """Read one export kind served from fixed bytes through its public function.

    Parameters
    ----------
    str_kind : str
        ``commission``, ``destination`` or ``programs``.
    bytes_export : bytes
        What the fake download writes.
    path_cache_dir : pathlib.Path
        Per-test cache directory.
    list_urls : list of str
        Receives each requested URL.

    Returns
    -------
    pd.DataFrame
        The parsed export.
    """
    return _DICT_READERS[str_kind][0](
        dt_reference=DT_DAY,
        path_cache_dir=path_cache_dir,
        fn_download=partial(_write_export, bytes_export=bytes_export, list_urls=list_urls),
    )


@pytest.mark.parametrize(
    ("str_kind", "str_url"),
    [
        ("commission", _URL_BASE + "Colocacao-comissao_e.asp"),
        ("destination", _URL_BASE + "destinodecolocacao_e.asp"),
        ("programs", _URL_BASE + "programa_distribuicao_e.asp"),
    ],
)
def test_placement_readers_request_their_literal_url(
    *, str_kind: str, str_url: str, tmp_path: Path
) -> None:
    """Each reader asks for its pinned endpoint, exactly once."""
    list_urls: list[str] = []
    _read_bytes(
        str_kind,
        bytes_export=_DICT_READERS[str_kind][1].read_bytes(),
        path_cache_dir=tmp_path,
        list_urls=list_urls,
    )
    assert list_urls == [str_url]


@pytest.mark.parametrize("str_kind", _LIST_KINDS)
def test_placement_readers_reject_a_cut_off_export_and_evict_it(
    *, str_kind: str, tmp_path: Path
) -> None:
    """A last line without its line break raises, and the retry downloads again."""
    bytes_cut = _DICT_READERS[str_kind][1].read_bytes().rstrip(b"\r\n")
    with pytest.raises(ValueError, match="cut off"):
        _read_bytes(str_kind, bytes_export=bytes_cut, path_cache_dir=tmp_path, list_urls=[])
    assert not list(tmp_path.glob("*.txt"))


@pytest.mark.parametrize("str_kind", _LIST_KINDS)
def test_placement_readers_evict_an_html_page_served_with_status_200(
    *, str_kind: str, tmp_path: Path
) -> None:
    """An error page cached as the export is refused and removed."""
    with pytest.raises(ValueError, match="header"):
        _read_bytes(
            str_kind, bytes_export=b"<html>erro</html>\r\n", path_cache_dir=tmp_path, list_urls=[]
        )
    assert not list(tmp_path.glob("*.txt"))


def test_commission_evicts_an_export_with_a_malformed_date(tmp_path: Path) -> None:
    """A date of another shape raises and leaves nothing cached."""
    bytes_bad = PATH_COMMISSION.read_bytes().replace(b"29/11/2021", b"2021-11-29", 1)
    with pytest.raises(ValueError):  # noqa: PT011 -- the message is pandas' own wording
        _read_bytes("commission", bytes_export=bytes_bad, path_cache_dir=tmp_path, list_urls=[])
    assert not list(tmp_path.glob("*.txt"))


@pytest.mark.parametrize("str_kind", _LIST_KINDS)
def test_placement_readers_type_the_columns_of_a_header_only_export(
    *, str_kind: str, tmp_path: Path
) -> None:
    """A header-only export is no error: zero rows, the dtypes of the populated frame."""
    _, path_fixture, int_header_lines = _DICT_READERS[str_kind]
    bytes_full = path_fixture.read_bytes()
    bytes_header = b"".join(bytes_full.splitlines(keepends=True)[:int_header_lines])
    df_full = _read_bytes(
        str_kind, bytes_export=bytes_full, path_cache_dir=tmp_path / "full", list_urls=[]
    )
    df_empty = _read_bytes(
        str_kind, bytes_export=bytes_header, path_cache_dir=tmp_path / "empty", list_urls=[]
    )
    assert df_empty.dtypes.to_dict() == df_full.dtypes.to_dict()


def test_destination_with_only_its_first_header_row_is_refused(tmp_path: Path) -> None:
    """One header row is a cut-off export, a ``ValueError`` rather than an ``IndexError``."""
    bytes_one_row = b"".join(PATH_DESTINATION.read_bytes().splitlines(keepends=True)[:3])
    with pytest.raises(ValueError, match="second header row"):
        _read_bytes(
            "destination", bytes_export=bytes_one_row, path_cache_dir=tmp_path, list_urls=[]
        )


@pytest.mark.parametrize(
    ("str_kind", "bytes_old", "bytes_new"),
    [
        ("commission", b"399,98", b"399,9x"),
        ("destination", b"10.000,000000", b"10.000,00x"),
        ("programs", b"1300000000", b"13000x0000"),
    ],
)
def test_placement_readers_evict_an_export_with_a_malformed_decimal(
    *, str_kind: str, bytes_old: bytes, bytes_new: bytes, tmp_path: Path
) -> None:
    """A decimal cell of another shape raises the reader's own error, per reader, uncached."""
    bytes_good = _DICT_READERS[str_kind][1].read_bytes()
    str_cell = re.escape(repr(bytes_new.decode()))
    with pytest.raises(ValueError, match=f"malformed decimal-comma cell: {str_cell}"):
        _read_bytes(
            str_kind,
            bytes_export=bytes_good.replace(bytes_old, bytes_new, 1),
            path_cache_dir=tmp_path,
            list_urls=[],
        )
    assert not list(tmp_path.glob("*.txt"))


def test_destination_refuses_a_count_with_bad_thousands_grouping(tmp_path: Path) -> None:
    """``300.000`` written ``30.0`` is refused rather than read as 300."""
    bytes_bad = PATH_DESTINATION.read_bytes().replace(b"\t300.000\t", b"\t30.0\t", 1)
    with pytest.raises(ValueError, match=r"column QUANTIDADE_[A-Z_]+ holds '30\.0', not a count"):
        _read_bytes("destination", bytes_export=bytes_bad, path_cache_dir=tmp_path, list_urls=[])
    assert not list(tmp_path.glob("*.txt"))


def test_destination_accepts_an_ungrouped_count(tmp_path: Path) -> None:
    """``300.000`` written ``300000`` still reads as 300000 (no separator, nothing to group)."""
    bytes_good = PATH_DESTINATION.read_bytes()
    bytes_ok = bytes_good.replace(b"\t300.000\t", b"\t300000\t", 1)
    assert bytes_ok != bytes_good
    df_read = _read_bytes(
        "destination", bytes_export=bytes_ok, path_cache_dir=tmp_path, list_urls=[]
    )
    assert df_read["QUANTIDADE_EMITIDA"].iloc[1] == 300000


def test_programs_refuse_data_under_an_unnamed_column(tmp_path: Path) -> None:
    """A trailing cell with data under a header-less column is not silently dropped."""
    bytes_bad = PATH_PROGRAMS.read_bytes().replace(b"Volume Total\r\n", b"Volume Total\t\r\n", 1)
    bytes_bad = bytes_bad.replace(b"1300000000\r\n", b"1300000000\tstray\r\n", 1)
    with pytest.raises(
        ValueError, match=r"unnamed column 'Unnamed: 4' \(column 5, data row 1\): 'stray'"
    ):
        _read_bytes("programs", bytes_export=bytes_bad, path_cache_dir=tmp_path, list_urls=[])
    assert not list(tmp_path.glob("*.txt"))


def test_programs_log_the_padding_rows_they_drop(
    *, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A row with only its first cell filled is dropped, and the count is logged."""
    bytes_padded = PATH_PROGRAMS.read_bytes() + b"PADDING\r\n"
    with caplog.at_level("WARNING"):
        df_read = _read_bytes(
            "programs", bytes_export=bytes_padded, path_cache_dir=tmp_path, list_urls=[]
        )
    assert (
        "export snd-distribution-programs: dropped 1 padding row(s)" in caplog.text,
        "PADDING" in set(df_read["PROGRAMA_DISTRIBUICAO"]),
    ) == (True, False)


def test_programs_header_only_export_logs_a_zero_row_warning(
    *, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A zero-row result is cached but flagged, so an emptied export is visible."""
    bytes_header = b"".join(PATH_PROGRAMS.read_bytes().splitlines(keepends=True)[:3])
    list_urls: list[str] = []
    fn_read = partial(
        _read_bytes,
        "programs",
        bytes_export=bytes_header,
        path_cache_dir=tmp_path,
        list_urls=list_urls,
    )
    with caplog.at_level("WARNING"):
        fn_read()
        fn_read()
    assert (
        "export snd-distribution-programs holds no rows" in caplog.text,
        len(list(tmp_path.glob("*.txt"))),
        len(list_urls),
    ) == (True, 1, 1)


class _Recorder(LogEmitter):
    """Collect every message instead of logging it."""

    def __init__(self) -> None:
        super().__init__()
        self.list_messages: list[tuple[str, str]] = []

    def log_message(self, *, str_message: str, str_level: str) -> None:
        """Record one message and its level."""
        self.list_messages.append((str_level, str_message))


def test_programs_write_their_warnings_to_the_injected_logger(tmp_path: Path) -> None:
    """The padding-row warning goes to the injected emitter, naming the export."""
    cls_recorder = _Recorder()
    read_distribution_programs(
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        cls_logger=cls_recorder,
        fn_download=partial(
            _write_export,
            bytes_export=PATH_PROGRAMS.read_bytes() + b"PADDING\r\n",
            list_urls=[],
        ),
    )
    assert [message for level, message in cls_recorder.list_messages if level == "warning"] == [
        "SND primary placement export snd-distribution-programs: dropped 1 padding row(s)"
    ]


@pytest.mark.parametrize("str_kind", _LIST_KINDS)
def test_empty_export_warning_reaches_a_plain_stdlib_logger(
    *, str_kind: str, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A header-only export warns through ``LogEmitter(logging.Logger)`` on every reader."""
    fn_reader, path_fixture, int_header_lines = _DICT_READERS[str_kind]
    bytes_header = b"".join(path_fixture.read_bytes().splitlines(keepends=True)[:int_header_lines])
    with caplog.at_level("WARNING", logger="consumer"):
        fn_reader(
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            cls_logger=LogEmitter(logging.getLogger("consumer")),
            fn_download=partial(_write_export, bytes_export=bytes_header, list_urls=[]),
        )
    assert caplog.record_tuples == [
        (
            "consumer",
            logging.WARNING,
            f"SND primary placement export {_DICT_EXPORT_NAMES[str_kind]} holds no rows",
        )
    ]


@pytest.mark.parametrize("str_kind", _LIST_KINDS)
def test_a_logger_adapter_is_refused_by_the_runtime_type_check(
    *, str_kind: str, tmp_path: Path
) -> None:
    """A ``LoggerAdapter`` is no ``LogEmitter``: every reader refuses it with a ``TypeError``."""
    fn_reader, path_fixture, _ = _DICT_READERS[str_kind]
    fn_download = partial(_write_export, bytes_export=path_fixture.read_bytes(), list_urls=[])
    with pytest.raises(TypeError, match="adapter-refused"):
        fn_reader(
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            cls_logger=logging.LoggerAdapter(logging.getLogger("adapter-refused"), {}),
            fn_download=fn_download,
        )


def test_an_emitter_over_a_logger_adapter_is_refused() -> None:
    """``LogEmitter`` takes a ``Logger``, so wrapping the adapter itself fails too."""
    with pytest.raises(TypeError, match="adapter-wrapped"):
        LogEmitter(logging.LoggerAdapter(logging.getLogger("adapter-wrapped"), {}))


@pytest.mark.parametrize("str_bad", ["abc", "-5", "0.123", "12.5", "1.23"])
def test_count_parser_names_the_column_and_the_first_bad_value(str_bad: str) -> None:
    """Text that is no grouped count is refused with its column and value, never read."""
    ser_text = pd.Series(["1.608", str_bad, "x"], dtype="string", name="QUANTIDADE_EMITIDA")
    with pytest.raises(ValueError, match=f"QUANTIDADE_EMITIDA holds {re.escape(repr(str_bad))}"):
        _to_integer(ser_text)


@pytest.mark.parametrize(
    ("str_good", "int_expected"), [("1608", 1608), ("1.608", 1608), ("253.118", 253118), ("0", 0)]
)
def test_count_parser_reads_ungrouped_and_grouped_counts(
    *, str_good: str, int_expected: int
) -> None:
    """Ungrouped digits and well-formed thousands groups both read to the same integer."""
    ser_read = _to_integer(pd.Series([str_good, None], dtype="string"))
    assert ser_read.tolist() == [int_expected, pd.NA]


def test_programs_refuse_a_data_cell_wider_than_the_header(tmp_path: Path) -> None:
    """An extra cell is refused, not read with the first field as the index."""
    bytes_bad = PATH_PROGRAMS.read_bytes().replace(b"1300000000\r\n", b"1300000000\textra\r\n", 1)
    with pytest.raises(ValueError, match="data row wider than its header"):
        _read_bytes("programs", bytes_export=bytes_bad, path_cache_dir=tmp_path, list_urls=[])
    assert not list(tmp_path.glob("*.txt"))


def test_programs_refuse_a_later_row_wider_than_the_header(tmp_path: Path) -> None:
    """A wide row after the first fails in the parser itself, and the export is evicted."""
    list_lines = PATH_PROGRAMS.read_bytes().splitlines(keepends=True)
    list_lines[-1] = list_lines[-1].rstrip(b"\r\n") + b"\textra\r\n"
    with pytest.raises(ValueError, match="Expected 4 fields"):
        _read_bytes(
            "programs", bytes_export=b"".join(list_lines), path_cache_dir=tmp_path, list_urls=[]
        )
    assert not list(tmp_path.glob("*.txt"))


def test_programs_drop_an_all_empty_unnamed_column(tmp_path: Path) -> None:
    """A trailing tab on every line adds an empty unnamed column, dropped without error."""
    bytes_plain = PATH_PROGRAMS.read_bytes()
    bytes_tabbed = b"".join(
        bytes_line.rstrip(b"\r\n") + b"\t\r\n" if bytes_line.count(b"\t") == 3 else bytes_line
        for bytes_line in bytes_plain.splitlines(keepends=True)
    )
    df_tabbed = _read_bytes(
        "programs", bytes_export=bytes_tabbed, path_cache_dir=tmp_path / "tabbed", list_urls=[]
    )
    df_plain = _read_bytes(
        "programs", bytes_export=bytes_plain, path_cache_dir=tmp_path / "plain", list_urls=[]
    )
    assert (
        bytes_tabbed != bytes_plain,
        df_tabbed.columns.tolist(),
        df_tabbed["EMISSOR"].tolist(),
    ) == (True, df_plain.columns.tolist(), df_plain["EMISSOR"].tolist())
