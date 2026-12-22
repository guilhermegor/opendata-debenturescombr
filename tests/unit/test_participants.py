"""Unit tests for the SND participant register readers (fixture-backed, no network)."""

from collections.abc import Callable
from datetime import date
from functools import partial
from pathlib import Path
import shutil
from unittest.mock import MagicMock

import pandas as pd
import pytest

from opendata_debenturescombr._internal.utils.participants_frame import (
    TUPLE_PARTICIPANT_COLUMNS,
    parse_participants,
)
from opendata_debenturescombr.participants import (
    URL_AGENTES_FIDUCIARIOS,
    read_agentes_fiduciarios,
    read_bancos_mandatarios,
    read_coordenadores,
    read_instituicoes_depositarias,
)


PATH_FIXTURES = Path(__file__).parent.parent / "fixtures" / "participants"
DT_DAY = date(2026, 12, 21)


def _text(str_name: str) -> str:
    """Decode a fixture the way the reader does.

    Parameters
    ----------
    str_name : str
        Fixture file name.

    Returns
    -------
    str
        The decoded export.
    """
    return (PATH_FIXTURES / str_name).read_bytes().decode("latin-1")


def _serve_fixture(
    str_url: str, *, path_dest: Path, int_timeout_s: int = 0, str_name: str
) -> Path:
    """Stand in for the download seam by copying a trimmed real export.

    Parameters
    ----------
    str_url : str
        Ignored; the seam's URL argument.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    int_timeout_s : int
        Ignored; the seam's timeout argument.
    str_name : str
        Fixture file name.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the fixture.
    """
    shutil.copy(PATH_FIXTURES / str_name, path_dest)
    return path_dest


def _reader(
    fn_read: Callable[..., pd.DataFrame], *, str_name: str, tmp_path: Path
) -> pd.DataFrame:
    """Run a public reader against a fixture served by a fake download seam.

    Parameters
    ----------
    fn_read : Callable
        The public reader.
    str_name : str
        Fixture file name.
    tmp_path : pathlib.Path
        Per-test cache directory.

    Returns
    -------
    pd.DataFrame
        The parsed register.
    """
    return fn_read(
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_serve_fixture, str_name=str_name),
    )


@pytest.fixture
def df_agentes(tmp_path: Path) -> pd.DataFrame:
    """Read the agentes fiduciários fixture through the public function.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Per-test cache directory.

    Returns
    -------
    pd.DataFrame
        The parsed register.
    """
    return _reader(
        read_agentes_fiduciarios, str_name="agentesfiduciarios_e.txt", tmp_path=tmp_path
    )


def test_agentes_one_row_per_asset_line(df_agentes: pd.DataFrame) -> None:
    """Rows equal the two-tab lines that are not header rows."""
    list_lines = _text("agentesfiduciarios_e.txt").splitlines()
    assert len(df_agentes) == sum(
        1 for s in list_lines if s.count("\t") == 2 and not s.startswith("Emissores")
    )


def test_agentes_participant_is_the_line_above_the_contact(df_agentes: pd.DataFrame) -> None:
    """The first row carries the first name line of the file."""
    str_first = _text("agentesfiduciarios_e.txt").splitlines()[2].strip()
    assert df_agentes["INFERIDO_PARTICIPANTE"].iloc[0] == str_first


def test_agentes_contact_holds_the_text_after_the_label(df_agentes: pd.DataFrame) -> None:
    """``CONTATO`` is what follows ``Contato:`` on the first contact line."""
    str_line = _text("agentesfiduciarios_e.txt").splitlines()[3]
    assert df_agentes["CONTATO"].iloc[0] == str_line.split("\t")[0].split(":", 1)[1]


def test_agentes_asset_code_is_unpadded(df_agentes: pd.DataFrame) -> None:
    """The source pads asset codes with blanks."""
    assert df_agentes["ATIVOS"].iloc[0] == "CEES11"


def test_agentes_stamps_the_source_url(df_agentes: pd.DataFrame) -> None:
    """Every row carries the URL it came from."""
    assert set(df_agentes["url"]) == {URL_AGENTES_FIDUCIARIOS}


def test_bancos_second_block_has_its_own_participant_and_contact(tmp_path: Path) -> None:
    """The second block's first asset carries the second name and contact, not the first's."""
    df_bancos = _reader(
        read_bancos_mandatarios, str_name="bancosmandatarios_e.txt", tmp_path=tmp_path
    )
    ser_row = df_bancos.loc[df_bancos["ATIVOS"] == "BLOC11"].iloc[0]
    assert (ser_row["INFERIDO_PARTICIPANTE"], ser_row["CONTATO"], ser_row["TELEFONE"]) == (
        "BANCO ARBI S/A",
        "Marlene",
        "(0021) .-.",
    )


def test_bancos_first_block_keeps_three_assets(tmp_path: Path) -> None:
    """Exactly the three assets listed under the first name belong to it."""
    df_bancos = _reader(
        read_bancos_mandatarios, str_name="bancosmandatarios_e.txt", tmp_path=tmp_path
    )
    assert (df_bancos["INFERIDO_PARTICIPANTE"] == "BANCO AMERICA DO SUL S/A").sum() == 3


def test_coordenadores_strip_the_semicolon_wrapper(tmp_path: Path) -> None:
    """``;TELEFONE:N/D;`` becomes ``N/D``."""
    df_coord = _reader(read_coordenadores, str_name="coordenadores_e.txt", tmp_path=tmp_path)
    assert df_coord["TELEFONE"].iloc[0] == "N/D"


def test_instituicoes_leading_assets_have_no_participant(tmp_path: Path) -> None:
    """Asset rows before any name line keep an empty participant."""
    df_inst = _reader(
        read_instituicoes_depositarias,
        str_name="instituicoesdepositarias_e.txt",
        tmp_path=tmp_path,
    )
    assert df_inst["INFERIDO_PARTICIPANTE"].isna().all()


def test_parse_participant_without_assets_yields_one_row() -> None:
    """A block with no asset rows still yields its participant."""
    list_rows = parse_participants("T\r\nNOME\r\nContato:x\tTelefone:y\r\n")
    assert list_rows == [
        {
            **dict.fromkeys(TUPLE_PARTICIPANT_COLUMNS),
            "INFERIDO_PARTICIPANTE": "NOME",
            "CONTATO": "x",
            "TELEFONE": "y",
        }
    ]


def test_parse_unknown_contact_label_raises() -> None:
    """A new label means the layout changed: the parser must not guess."""
    with pytest.raises(ValueError, match="unknown contact label"):
        parse_participants("T\r\nNOME\r\nEmail:x\tTelefone:y\r\n")


def test_parse_depositarias_orphan_assets_then_a_block() -> None:
    """Assets before any block stay unowned; the first named block owns only what follows."""
    str_text = (
        "Relação\r\nAAA\tAAA11\tX\r\nNOME\r\nContato:c\tTelefone:t\r\n\r\n"
        "Emissores\tAtivos\tSituação\r\nBBB\tBBB11\tY\r\n"
    )
    assert [
        (d["INFERIDO_PARTICIPANTE"], d["ATIVOS"])
        for d in parse_participants(str_text, bool_orphans=True)
    ] == [
        (None, "AAA11"),
        ("NOME", "BBB11"),
    ]


def test_parse_strips_the_wrapper_from_every_coordenadores_cell() -> None:
    """``;`` leaves EMISSORES, ATIVOS and SITUACAO, and the wrapped header is skipped."""
    str_text = (
        "T\r\nNOME\r\n;CONTATO:c\t;TELEFONE:t;\r\n\r\n;EMISSORES\t;ATIVOS\t;SITUAÇÃO\r\n"
        ";EMP\t;EMP11\t;Registrado\r\n"
    )
    list_rows = parse_participants(str_text)
    assert [d["EMISSORES"] + d["ATIVOS"] + d["SITUACAO"] for d in list_rows] == [
        "EMPEMP11Registrado"
    ]


def test_parse_name_without_contact_line_raises() -> None:
    """Assets under a name with no contact line must not go to the previous participant."""
    str_text = (
        "T\r\nA\r\nContato:c\tTelefone:t\r\nEmissores\tAtivos\tSituação\r\nB\r\nEMP\tEMP11\tX\r\n"
    )
    with pytest.raises(ValueError, match="without a contact line"):
        parse_participants(str_text)


def test_parse_contact_without_name_raises() -> None:
    """A second contact line must not reuse the previous name."""
    str_text = "T\r\nA\r\nContato:c\tTelefone:t\r\nContato:c\tTelefone:t\r\n"
    with pytest.raises(ValueError, match="without a name"):
        parse_participants(str_text)


def test_parse_extra_tab_raises() -> None:
    """A line with three tabs is not a known shape."""
    with pytest.raises(ValueError, match="tab count"):
        parse_participants("T\r\nA\r\nContato:c\tTelefone:t\r\nEMP\tEMP11\tX\t\r\n")


def test_parse_renamed_asset_header_raises() -> None:
    """A swapped header must fail instead of shifting the columns."""
    str_text = "T\r\nA\r\nContato:c\tTelefone:t\r\nEmissores\tSituação\tAtivos\r\n"
    with pytest.raises(ValueError, match="asset header"):
        parse_participants(str_text)


@pytest.mark.parametrize(
    "str_header", ["Ativos\tEmissores\tSituação", "Emissor\tAtivos\tSituação"]
)
def test_parse_header_with_a_moved_or_renamed_first_label_raises(*, str_header: str) -> None:
    """The first row after a contact line is the header whatever its first cell says."""
    str_text = f"T\r\nA\r\nContato:c\tTelefone:t\r\n\r\n{str_header}\r\nEMP\tEMP11\tX\r\n"
    with pytest.raises(ValueError, match="asset header"):
        parse_participants(str_text)


def test_parse_first_block_without_contact_line_raises() -> None:
    """Without the orphan opt-in, assets under a contact-less first name are not dropped."""
    str_text = "Título\r\nNOME\r\nEmissores\tAtivos\tSituação\r\nEMP\tEMP11\tX\r\n"
    with pytest.raises(ValueError, match="outside any participant block"):
        parse_participants(str_text)


def test_parse_first_block_without_name_line_raises() -> None:
    """The title must not become the participant of a block that lost its name line."""
    with pytest.raises(ValueError, match="without a name"):
        parse_participants("Título\r\n\r\nContato:c\tTelefone:t\r\n")


def test_parse_name_before_the_first_block_overwritten_raises() -> None:
    """Two name lines after the title would drop the first one."""
    with pytest.raises(ValueError, match="without a contact line"):
        parse_participants("Título\r\nA\r\nB\r\nContato:c\tTelefone:t\r\n")


def test_parse_orphans_then_name_without_contact_line_raises() -> None:
    """With orphans allowed, a contact-less name must still not be dropped."""
    str_text = "Título\r\nAAA\tAAA11\tX\r\nNOME\r\nEmissores\tAtivos\tSituação\r\n"
    with pytest.raises(ValueError, match="without a contact line"):
        parse_participants(str_text, bool_orphans=True)


def test_parse_name_overwritten_by_another_name_raises() -> None:
    """Two name lines in a row after a block opened would silently drop the first."""
    str_text = "T\r\nA\r\nContato:c\tTelefone:t\r\nB\r\nC\r\nContato:c\tTelefone:t\r\n"
    with pytest.raises(ValueError, match="without a contact line"):
        parse_participants(str_text)


def test_parse_trailing_name_without_contact_line_raises() -> None:
    """A download cut right after a name line must not lose that participant silently."""
    with pytest.raises(ValueError, match="without a contact line"):
        parse_participants("T\r\nA\r\nContato:c\tTelefone:t\r\nB\r\n")


def test_parse_non_breaking_space_line_is_blank() -> None:
    """A line holding only U+00A0 between a name and its contact is not a name."""
    str_text = "T\r\nA\r\n\xa0\r\nContato:c\tTelefone:t\r\n"
    assert parse_participants(str_text)[0]["INFERIDO_PARTICIPANTE"] == "A"


def test_parse_keeps_a_next_line_character_inside_a_cell() -> None:
    """The latin-1 ellipsis (U+0085) is not a line break."""
    str_text = (
        "T\r\nA\r\nContato:c\tTelefone:t\r\nEmissores\tAtivos\tSituação\r\nE\x85P\tX11\tS\r\n"
    )
    assert parse_participants(str_text)[0]["EMISSORES"] == "E\x85P"


def _write_bytes(
    str_url: str, *, path_dest: Path, int_timeout_s: int = 0, bytes_body: bytes
) -> Path:
    """Stand in for the download seam by writing fixed bytes.

    Parameters
    ----------
    str_url : str
        Ignored; the seam's URL argument.
    path_dest : pathlib.Path
        Where the cache layer wants the bytes.
    int_timeout_s : int
        Ignored; the seam's timeout argument.
    bytes_body : bytes
        What the "server" returns.

    Returns
    -------
    pathlib.Path
        ``path_dest``, now holding the bytes.
    """
    path_dest.write_bytes(bytes_body)
    return path_dest


def _cached(tmp_path: Path) -> list[Path]:
    """List the cache entries left under ``tmp_path``."""
    return [p for p in tmp_path.rglob("*") if p.is_file()]


@pytest.mark.parametrize(
    "bytes_body",
    [
        b"T\r\nNOME\r\nContato:c\tTele",
        b"<html>erro</html>\r\n",
        b"T\r\nA\r\nContato:c\tTelefone:t\r\nX\tY\tZ\tW\r\n",
    ],
    ids=["cut_off", "html_page", "bad_layout"],
)
def test_refused_export_raises_and_is_evicted(*, tmp_path: Path, bytes_body: bytes) -> None:
    """A cut-off, row-less or malformed export raises and leaves nothing in the cache."""
    with pytest.raises(ValueError, match="participant"):
        read_agentes_fiduciarios(
            dt_reference=DT_DAY,
            path_cache_dir=tmp_path,
            fn_download=partial(_write_bytes, bytes_body=bytes_body),
        )
    assert _cached(tmp_path) == []


def test_reader_requests_the_literal_url(tmp_path: Path) -> None:
    """The download seam receives the exact export URL."""
    bytes_body = (PATH_FIXTURES / "agentesfiduciarios_e.txt").read_bytes()
    mock_download = MagicMock(wraps=partial(_write_bytes, bytes_body=bytes_body))
    read_agentes_fiduciarios(
        dt_reference=DT_DAY, path_cache_dir=tmp_path, fn_download=mock_download
    )
    assert mock_download.call_args.kwargs["str_url"] == (
        "https://www.debentures.com.br/exploreosnd/consultaadados/participantes/"
        "agentesfiduciarios_e.asp"
    )


def test_coordenadores_trailing_lone_wrapper_is_not_a_cut(tmp_path: Path) -> None:
    """The real export ends with a lone ``;`` after the last line break and must still read."""
    bytes_body = (PATH_FIXTURES / "coordenadores_e.txt").read_bytes() + b";"
    df_coord = read_coordenadores(
        dt_reference=DT_DAY,
        path_cache_dir=tmp_path,
        fn_download=partial(_write_bytes, bytes_body=bytes_body),
    )
    assert len(df_coord) > 0
