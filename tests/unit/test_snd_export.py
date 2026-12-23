"""Unit tests for the shared SND export shape (preamble, column names)."""

from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from opendata_debenturescombr._internal.utils.snd_export import (
    clean_text,
    identity,
    strip_footer,
    strip_preamble,
    to_date,
    to_decimal,
    upper_snake,
)


_BYTES_EXPORT = (
    b"AVISO\r\n\r\nTitulo - Gerado em 21/12/2026\r\n\r\nCodigo do Ativo\tEmpresa\r\nX11\tY\r\n"
)


def test_strip_preamble_starts_at_the_header_line() -> None:
    """Everything before the header row is dropped, the rest is kept byte for byte."""
    assert strip_preamble(_BYTES_EXPORT, str_first_label="Codigo do Ativo") == (
        b"Codigo do Ativo\tEmpresa\r\nX11\tY\r\n"
    )


def test_strip_preamble_without_header_raises() -> None:
    """A layout without the expected header row fails instead of guessing."""
    with pytest.raises(ValueError, match="Codigo do Ativo"):
        strip_preamble(b"AVISO\r\n", str_first_label="Codigo do Ativo")


@pytest.mark.parametrize(
    ("str_label", "str_expected"),
    [
        ("Codigo do Ativo", "CODIGO_DO_ATIVO"),
        ("Data Ult. VNA", "DATA_ULT_VNA"),
        ("Amortizacao - Taxa", "AMORTIZACAO_TAXA"),
        ("Data do Ato (1)", "DATA_DO_ATO_1"),
        ("Quantidade  Cancelada", "QUANTIDADE_CANCELADA"),
        ("Deb. Incent. (Lei 12.431)", "DEB_INCENT_LEI_12_431"),
        ("Situação ", "SITUACAO"),
    ],
)
def test_upper_snake(*, str_label: str, str_expected: str) -> None:
    """Source labels become UPPER_SNAKE without accents or punctuation."""
    assert upper_snake(str_label) == str_expected


def test_strip_footer_drops_the_legend_and_everything_after() -> None:
    """The legend line and what follows it are dropped, the data rows kept byte for byte."""
    assert strip_footer(
        b"A\tB\r\n1\t2\r\n\r\nNOTAS: x\r\nmore\r\n", str_footer_label="NOTAS:"
    ) == (b"A\tB\r\n1\t2\r\n\r\n")


def test_strip_footer_without_legend_keeps_the_export() -> None:
    """An export with no legend line comes back unchanged."""
    assert strip_footer(b"A\tB\r\n1\t2\r\n", str_footer_label="NOTAS:") == b"A\tB\r\n1\t2\r\n"


def _ser(*list_cells: object) -> pd.Series:
    """Build a nullable-string column from the given cells."""
    return pd.Series(list(list_cells), dtype="string")


def test_clean_text_strips_padding() -> None:
    """Padding around a cell is stripped."""
    assert clean_text(_ser(" a ")).tolist() == ["a"]


@pytest.mark.parametrize("str_cell", ["", "-", "  "])
def test_clean_text_blank_markers_become_missing(str_cell: str) -> None:
    """Blank cells and the ``-`` placeholder become missing."""
    assert clean_text(_ser(str_cell)).isna().all()


def test_identity_returns_the_column_unchanged() -> None:
    """The text fallback leaves the column as is."""
    ser = _ser("a", None)
    assert identity(ser) is ser


def test_to_date_parses_day_first() -> None:
    """``dd/mm/yyyy`` becomes ``date``."""
    assert to_date(_ser("05/01/2026")).tolist() == [date(2026, 1, 5)]


def test_to_date_keeps_missing() -> None:
    """A missing cell stays missing."""
    assert to_date(_ser(None)).isna().all()


def test_to_date_rejects_other_shapes() -> None:
    """A date in another shape raises instead of being guessed."""
    with pytest.raises(ValueError):  # noqa: PT011
        to_date(_ser("2026-01-05"))


@pytest.mark.parametrize(
    ("str_cell", "decimal_expected"),
    [("1.234,56", Decimal("1234.56")), ("-3,5", Decimal("-3.5")), ("7", Decimal("7"))],
)
def test_to_decimal_parses_decimal_comma(*, str_cell: str, decimal_expected: Decimal) -> None:
    """Grouping dots go and the comma is the decimal point."""
    assert to_decimal(_ser(str_cell)).tolist() == [decimal_expected]


def test_to_decimal_keeps_missing() -> None:
    """A missing cell stays missing."""
    assert to_decimal(_ser(None)).isna().all()


@pytest.mark.parametrize("str_cell", ["3.5", "0.035", "3,5%", "1.23,4"])
def test_to_decimal_rejects_malformed_cells(str_cell: str) -> None:
    """A cell that is not a decimal-comma number raises."""
    with pytest.raises(ValueError, match="malformed decimal-comma"):
        to_decimal(_ser(str_cell))
