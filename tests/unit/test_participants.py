"""Unit tests for the SND participant register readers (fixture-backed, no network)."""

from collections.abc import Callable
from datetime import date
from functools import partial
from pathlib import Path
import shutil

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


def test_bancos_block_has_one_participant(tmp_path: Path) -> None:
    """The fixture's single block names one participant."""
    df_bancos = _reader(
        read_bancos_mandatarios, str_name="bancosmandatarios_e.txt", tmp_path=tmp_path
    )
    assert df_bancos["INFERIDO_PARTICIPANTE"].is_unique is False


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
    list_rows = parse_participants("NOME\r\nContato:x\tTelefone:y\r\n")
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
        parse_participants("NOME\r\nEmail:x\tTelefone:y\r\n")
