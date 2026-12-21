"""Unit tests for the shared SND export shape (preamble, column names)."""

import pytest

from opendata_debenturescombr._internal.utils.snd_export import (
    strip_footer,
    strip_preamble,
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
