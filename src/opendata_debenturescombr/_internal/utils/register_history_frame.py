"""Parsing of the SND per-asset history pages into typed frames (pure transforms, no I/O).

``inadimplencias_r.asp`` and ``repactuacoes_r.asp`` are HTML-only: the result is a table whose
header and body are two ``<table>`` elements, read here with the standard-library parser (one
helper for both). ``diario_e.asp`` is a latin-1 text export of ``Label :<TAB>value`` blocks
followed by ``Data`` / ``Texto`` pairs. A page answering "Não existe resposta" (or an empty
export) is an empty frame, never an error; any other page without rows means the layout changed
and raises.

Encoding: the pages declare ``iso-8859-1`` but also carry stray UTF-8 bytes in comments, which a
strict Windows-1252 decode refuses, so everything is decoded as latin-1; only ASCII whitespace
and the no-break space are collapsed, so a ``0x85`` byte in a cell survives as data.

Known limit of the journal: a free-text line that itself starts with ``Data`` or ``Ativo``
followed by a colon and a tab cannot be told from a header, so such an export raises
instead of parsing. A complete such pair inside a quoted text splits the entry and leaves
its first half with an odd quote that its second half closes, which raises; inside an
unquoted text, with an even quote count in a half, or across two or more embedded pairs, it
is not detected; two independent entries with stray quotes can also raise.
"""

from __future__ import annotations

from html.parser import HTMLParser
import re

import pandas as pd

from opendata_debenturescombr._internal.utils.tabular_reader import FileContract  # noqa: TID251
from opendata_debenturescombr._internal.utils.typing import type_checker


STR_ENCODING = "latin-1"
_STR_HEADER_CLASS = "Ver10666666_cab"
_STR_BODY_CLASS = "Tab10333333"
_INT_DEFAULT_DATE_WIDTH = 2
_INT_DEFAULT_ASSET_WIDTH = 5
_INT_RENEGOTIATION_WIDTH = 4
_RE_JOURNAL_ENTRY = re.compile(
    r"^Data[ ]*:\t(?P<date>[^\t\r\n ]+)[ ]*\r?\nTexto[ ]*:[ \t]*\r?\n(?P<text>.*?)"
    r"(?=^Data[ ]*:\t[^\t\r\n]*\r?\nTexto[ ]*:|\Z)",
    re.DOTALL | re.MULTILINE,
)
_RE_JOURNAL_FIELD = re.compile(r"([^\t:\r\n]+?)[ ]*:\t([^\t\r\n]*)")
_RE_FIRST_ENTRY = re.compile(r"^Data[ ]*:\t", re.MULTILINE)
_STR_NO_ANSWER = "Não existe resposta"
_STR_LINE_SPACE = " \t\r\n"
_STR_CODE_SEPARATOR = " - "
_INT_QUOTES_AROUND_TEXT = 2
_RE_SPACE = re.compile(r"[ \t\r\n\f\v\xa0]+")
_RE_ASSET_FIELD = re.compile(r"^Ativo[ ]*:\t", re.MULTILINE)
_RE_ASSET_CELL = re.compile(r".* - [A-Za-z0-9]+")


@type_checker
def _squeeze(str_text: str) -> str:
    """Collapse every run of ASCII whitespace or no-break spaces to one space and trim."""
    return _RE_SPACE.sub(" ", str_text).strip(" ")


class _TableCollector(HTMLParser):
    """Collect the header labels and the body rows of one SND result page."""

    def __init__(self) -> None:
        super().__init__()
        self.list_header: list[str] = []
        self.list_rows: list[list[str]] = []
        self.bool_notice = False
        self._int_skipped = 0
        self._list_classes: list[str] = []
        self._list_cells: list[str] | None = None
        self._dict_start = {
            "table": self._open_table,
            "tr": self._open_row,
            "td": self._open_cell,
            "script": self._skip_open,
            "style": self._skip_open,
            "title": self._skip_open,
            "noscript": self._skip_open,
        }
        self._dict_end = {
            "table": self._close_table,
            "tr": self._close_row,
            "script": self._skip_close,
            "style": self._skip_close,
            "title": self._skip_close,
            "noscript": self._skip_close,
        }
        self._dict_sink = {_STR_HEADER_CLASS: self._sink_header, _STR_BODY_CLASS: self._sink_row}

    def handle_starttag(  # noqa: PLR0917 -- overrides the HTMLParser signature
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        """Dispatch an opening tag."""
        self._dict_start.get(tag, self._ignore)(dict(attrs))

    def handle_endtag(self, tag: str) -> None:
        """Dispatch a closing tag."""
        self._dict_end.get(tag, self._ignore)({})

    def handle_data(self, data: str) -> None:
        """Append text to the current cell, and note the no-result notice in visible text."""
        if self._list_cells:
            self._list_cells[-1] += data
        self.bool_notice |= not self._int_skipped and _STR_NO_ANSWER in _squeeze(data)

    def _skip_open(self, dict_attrs: dict[str, str | None]) -> None:
        self._int_skipped += 1

    def _skip_close(self, dict_attrs: dict[str, str | None]) -> None:
        self._int_skipped = max(self._int_skipped - 1, 0)

    def _ignore(self, dict_attrs: dict[str, str | None]) -> None:
        """Ignore a tag the page layout does not use for data."""

    def _open_table(self, dict_attrs: dict[str, str | None]) -> None:
        self._list_classes.append(dict_attrs.get("class") or "")

    def _close_table(self, dict_attrs: dict[str, str | None]) -> None:
        self._list_classes.pop()

    def _in_sink_table(self) -> bool:
        return bool(self._list_classes) and self._list_classes[-1] in self._dict_sink

    def _open_row(self, dict_attrs: dict[str, str | None]) -> None:
        self._require_row_closed()
        if self._in_sink_table():
            self._list_cells = []

    def _require_row_closed(self) -> None:
        if self._list_cells is not None:
            raise ValueError("a row opened before the previous one closed")

    def _open_cell(self, dict_attrs: dict[str, str | None]) -> None:
        self._require_row_open()
        if self._list_cells is not None:
            self._list_cells.append("")

    def _require_row_open(self) -> None:
        if self._list_cells is None and self._in_sink_table():
            raise ValueError("a cell sits outside any row of the result table")

    def _close_row(self, dict_attrs: dict[str, str | None]) -> None:
        if self._list_cells is not None:
            self._dict_sink[self._list_classes[-1]]([_squeeze(s) for s in self._list_cells])
            self._list_cells = None

    def _sink_header(self, list_cells: list[str]) -> None:
        self.list_header.extend(str_cell for str_cell in list_cells if str_cell)

    def is_open(self) -> bool:
        """Tell whether a table or row was left open."""
        return bool(self._list_classes) or self._list_cells is not None

    def _sink_row(self, list_cells: list[str]) -> None:
        self.list_rows.append(list_cells)


@type_checker
def _check_labels(tuple_found: tuple[str, ...], *, cls_contract: FileContract) -> None:
    """Raise when the labels read differ from the pinned contract."""
    if tuple_found != cls_contract.tuple_required:
        raise ValueError(f"{cls_contract.str_name} labels changed: {tuple_found}")


@type_checker
def _feed(cls_parser: _TableCollector, *, str_html: str) -> None:
    """Feed a page to the collector, turning its structural failures into ``ValueError``."""
    try:
        cls_parser.feed(str_html)
    except (IndexError, KeyError, AssertionError) as err:
        raise ValueError(f"result page markup is not the pinned layout: {err!r}") from err


@type_checker
def _check_closed(cls_parser: _TableCollector) -> None:
    """Raise when a table or row is still open at the end of the page (a cut-off page)."""
    if cls_parser.is_open():
        raise ValueError("result page ended inside a table or row")


@type_checker
def _check_rows_or_notice(cls_parser: _TableCollector, *, cls_contract: FileContract) -> None:
    """Raise when a page with the pinned header has no body rows and no visible notice."""
    if not cls_parser.list_rows and not cls_parser.bool_notice:
        raise ValueError(f"{cls_contract.str_name} page has no body rows and no notice")


@type_checker
def _parse_markup(bytes_page: bytes, *, cls_contract: FileContract) -> list[list[str]]:
    """Parse a result page, check its header, and accept "no rows" only with the notice."""
    cls_parser = _TableCollector()
    _feed(cls_parser, str_html=bytes_page.decode(STR_ENCODING))
    _check_closed(cls_parser)
    _check_labels(tuple(cls_parser.list_header), cls_contract=cls_contract)
    _check_rows_or_notice(cls_parser, cls_contract=cls_contract)
    return cls_parser.list_rows


@type_checker
def _parse_table(bytes_page: bytes, *, cls_contract: FileContract) -> list[list[str]]:
    """Return the body rows of a result page; none only for the no-result notice.

    A blank body is not an answer the source gives (a truncated response looks the same), so it
    raises a ``ValueError`` of its own.
    """
    if not bytes_page.strip():
        raise ValueError(f"{cls_contract.str_name} page body is blank")
    return _parse_markup(bytes_page, cls_contract=cls_contract)


@type_checker
def _check_widths(list_rows: list[list[str]], *, set_widths: frozenset[int]) -> None:
    """Raise when a body row has a cell count the layout does not use."""
    if not {len(list_cells) for list_cells in list_rows} <= set_widths:
        raise ValueError(f"unexpected row widths: {sorted({len(r) for r in list_rows})}")


@type_checker
def _pad(list_rows: list[list[str]], *, int_width: int) -> list[list[str | None]]:
    """Pad every row with ``None`` to ``int_width`` cells (pandas refuses ragged rows)."""
    return [[*list_cells, *[None] * (int_width - len(list_cells))] for list_cells in list_rows]


@type_checker
def _to_date(ser_text: pd.Series) -> pd.Series:
    """Parse ``dd/mm/yyyy`` text to ``date`` (any other text, blank included, raises)."""
    ser_date = pd.to_datetime(ser_text, format="%d/%m/%Y", errors="raise")
    if ser_date.isna().any():
        raise ValueError("blank date in a history page")
    return ser_date.dt.date


@type_checker
def _asset_code(ser_asset: pd.Series) -> pd.Series:
    """Return the code after the last ``" - "`` of ``EMITTER - CODE`` (emitters hold dashes).

    Raises
    ------
    ValueError
        When a cell is not ``EMITTER - CODE`` with an alphanumeric code.
    """
    if not ser_asset.str.fullmatch(_RE_ASSET_CELL).all():
        raise ValueError("an ATIVO cell is not EMITTER - CODE")
    return ser_asset.str.rsplit(_STR_CODE_SEPARATOR, n=1).str[-1]


@type_checker
def _empty_frame(tuple_columns: tuple[str, ...]) -> pd.DataFrame:
    """Return the frame of a no-result answer: the columns, zero rows."""
    return pd.DataFrame(columns=list(tuple_columns))


@type_checker
def _dated_assets(df_rows: pd.DataFrame) -> pd.DataFrame:
    """Return the asset rows with the date row above each one carried into column 0.

    Raises
    ------
    ValueError
        When no asset row exists or one has no date row above it.
    """
    df_asset = df_rows[df_rows[3].notna()].assign(
        **{"0": df_rows[1].where(df_rows[3].isna()).ffill()}
    )
    if df_asset.empty or df_asset["0"].isna().any():
        raise ValueError("defaults page without a date above its first asset")
    return df_asset.drop(columns=[0]).rename(columns={"0": 0})


@type_checker
def parse_defaults(bytes_page: bytes, *, cls_contract: FileContract) -> pd.DataFrame:
    """Parse the defaults page: a date row, then one row per asset under that date.

    Parameters
    ----------
    bytes_page : bytes
        The ``inadimplencias_r.asp`` response body.
    cls_contract : FileContract
        The pinned header labels.

    Returns
    -------
    pd.DataFrame
        ``INFERIDO_DATA`` (``date``; the source leaves the column unlabelled), ``ATIVO``,
        ``MOTIVO`` and ``INFERIDO_CODIGO_DO_ATIVO``; empty for a no-result answer.

    Raises
    ------
    ValueError
        When the body is blank, the header changed, a row has an unknown width or an asset
        has no date above it.
    """
    tuple_columns = ("INFERIDO_DATA", "ATIVO", "MOTIVO", "INFERIDO_CODIGO_DO_ATIVO")
    list_rows = _parse_table(bytes_page, cls_contract=cls_contract)
    if not list_rows:
        return _empty_frame(tuple_columns)
    _check_widths(
        list_rows, set_widths=frozenset({_INT_DEFAULT_DATE_WIDTH, _INT_DEFAULT_ASSET_WIDTH})
    )
    df_asset = _dated_assets(pd.DataFrame(_pad(list_rows, int_width=_INT_DEFAULT_ASSET_WIDTH)))
    return pd.DataFrame(
        {
            tuple_columns[0]: _to_date(df_asset[0]),
            tuple_columns[1]: df_asset[1],
            tuple_columns[2]: df_asset[3],
            tuple_columns[3]: _asset_code(df_asset[1]),
        }
    ).reset_index(drop=True)


@type_checker
def parse_renegotiations(bytes_page: bytes, *, cls_contract: FileContract) -> pd.DataFrame:
    """Parse the renegotiations page: date, asset, resolution per row.

    Parameters
    ----------
    bytes_page : bytes
        The ``repactuacoes_r.asp`` response body.
    cls_contract : FileContract
        The pinned header labels.

    Returns
    -------
    pd.DataFrame
        ``DATA_DE_REPACTUACAO`` (``date``), ``ATIVO``, ``DELIBERACAO`` (``RCA - dd/mm/yyyy``
        or ``Aviso aos Debenturistas - dd/mm/yyyy``, as text) and
        ``INFERIDO_CODIGO_DO_ATIVO``; empty for a no-result answer.

    Raises
    ------
    ValueError
        When the body is blank, the header changed or a row has an unknown width.
    """
    tuple_columns = ("DATA_DE_REPACTUACAO", "ATIVO", "DELIBERACAO", "INFERIDO_CODIGO_DO_ATIVO")
    list_rows = _parse_table(bytes_page, cls_contract=cls_contract)
    if not list_rows:
        return _empty_frame(tuple_columns)
    _check_widths(list_rows, set_widths=frozenset({_INT_RENEGOTIATION_WIDTH}))
    df_rows = pd.DataFrame(list_rows, columns=range(_INT_RENEGOTIATION_WIDTH))
    return pd.DataFrame(
        {
            tuple_columns[0]: _to_date(df_rows[0]),
            tuple_columns[1]: df_rows[1],
            tuple_columns[2]: df_rows[3],
            tuple_columns[3]: _asset_code(df_rows[1]),
        }
    )


@type_checker
def _unquote(str_text: str) -> str:
    """Trim a journal text and drop the pair of quotes the source wraps it in.

    A text with a quote inside keeps its wrapping quotes: ``"A" e "B"`` gives no way to tell
    the wrapper from the content, and dropping them would corrupt it into ``A" e "B``.
    """
    str_trimmed = str_text.strip(_STR_LINE_SPACE)
    bool_quoted = str_trimmed[:1] == str_trimmed[-1:] == '"' and (
        str_trimmed.count('"') == _INT_QUOTES_AROUND_TEXT
    )
    return str_trimmed[1:-1].strip(_STR_LINE_SPACE) if bool_quoted else str_trimmed


@type_checker
def _check_single_asset(str_text: str) -> None:
    """Raise when the export holds more than one ``Ativo`` header (it would be mislabelled)."""
    if len(_RE_ASSET_FIELD.findall(str_text)) > 1:
        raise ValueError("daily journal holds more than one asset block")


@type_checker
def _has_odd_quotes_at(str_body: str, *, bool_start: bool) -> bool:
    """Tell whether a text has an odd number of quotes and one sits at the chosen end."""
    str_trimmed = str_body.strip(_STR_LINE_SPACE)
    str_edge = str_trimmed[:1] if bool_start else str_trimmed[-1:]
    return str_edge == '"' and str_trimmed.count('"') % 2 == 1


@type_checker
def _is_split_quote(tuple_pair: tuple[tuple[str, str], tuple[str, str]]) -> bool:
    """Tell whether two adjacent entries look like one quoted text cut in two."""
    (_, str_first), (_, str_second) = tuple_pair
    return _has_odd_quotes_at(str_first, bool_start=True) and _has_odd_quotes_at(
        str_second, bool_start=False
    )


@type_checker
def _check_quotes_closed(list_entries: list[tuple[str, str]]) -> None:
    """Raise when two adjacent entries look like one quoted text split by a ``Data`` pair.

    A complete ``Data`` / ``Texto`` pair inside a quoted free text splits that entry in two. The
    first half starts with the wrapping quote and holds an odd number of quotes; the second
    half ends with the closing quote and holds an odd number too. Asking for both halves, not
    just the unclosed first one, leaves a text such as ``"AGD" realizada em 10/05`` alone.
    Of 869 entries read live from 116 assets (2026-12-24) none matches, so there is no known
    false positive. Not detected: a split inside an unquoted text, one whose halves hold an
    even number of quotes (the inner text of a half has an odd number), and one cut by two or
    more embedded pairs, whose halves are not adjacent. Two independent entries with stray
    quotes that happen to match raise too: the source's own malformed quotes are indistinguishable.

    Raises
    ------
    ValueError
        When an entry opens with a quote, holds an odd number of them, and the next entry
        closes with a quote and holds an odd number of them.
    """
    list_split = [
        tuple_pair[0][0] for tuple_pair in _adjacent(list_entries) if _is_split_quote(tuple_pair)
    ]
    if list_split:
        raise ValueError(
            f"journal entry dated {list_split[0]} and the next one look like one quoted text "
            "split by a Data / Texto pair"
        )


@type_checker
def _adjacent(
    list_entries: list[tuple[str, str]],
) -> list[tuple[tuple[str, str], tuple[str, str]]]:
    """Return every entry paired with the one after it."""
    return list(zip(list_entries, list_entries[1:], strict=False))


@type_checker
def _split_journal(str_text: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Split a journal into its header ``Label :<TAB>value`` fields and its entries.

    Raises
    ------
    ValueError
        When the export has no ``Data`` / ``Texto`` entry, or two entries look like
        one split quote.
    """
    _check_single_asset(str_text)
    cls_first = _RE_FIRST_ENTRY.search(str_text)
    list_entries = _RE_JOURNAL_ENTRY.findall(str_text)
    if cls_first is None or len(list_entries) != len(_RE_FIRST_ENTRY.findall(str_text)):
        raise ValueError("daily journal entries do not match its Data / Texto headers")
    _check_quotes_closed(list_entries)
    return _RE_JOURNAL_FIELD.findall(str_text[: cls_first.start()]), list_entries


@type_checker
def _is_empty_journal(str_text: str) -> bool:
    """Tell a blank export, or the no-result notice standing alone, from one with entries."""
    return not str_text.strip() or (
        _STR_NO_ANSWER in str_text and _RE_FIRST_ENTRY.search(str_text) is None
    )


@type_checker
def parse_daily_journal(bytes_export: bytes, *, cls_contract: FileContract) -> pd.DataFrame:
    """Parse the daily-journal export: the asset's header fields and one row per entry.

    Parameters
    ----------
    bytes_export : bytes
        The ``diario_e.asp`` response body.
    cls_contract : FileContract
        The pinned labels (the four header fields, then ``Data`` and ``Texto``).

    Returns
    -------
    pd.DataFrame
        ``ATIVO``, ``SERIE``, ``SITUACAO``, ``CRITERIO_DE_CALCULO`` (repeated on each row),
        ``DATA`` (``date``) and ``TEXTO`` (free text); empty for a no-result answer.

    Raises
    ------
    ValueError
        When the header fields changed, the export has no ``Data`` / ``Texto`` entry or
        two entries look like one split quote.
    """
    tuple_columns = ("ATIVO", "SERIE", "SITUACAO", "CRITERIO_DE_CALCULO", "DATA", "TEXTO")
    str_text = bytes_export.decode(STR_ENCODING)
    if _is_empty_journal(str_text):
        return _empty_frame(tuple_columns)
    list_fields, list_entries = _split_journal(str_text)
    _check_labels(
        tuple(str_label for str_label, _ in list_fields) + cls_contract.tuple_required[-2:],
        cls_contract=cls_contract,
    )
    list_values = [_squeeze(str_value) for _, str_value in list_fields]
    return pd.DataFrame(
        [[*list_values, str_date, _unquote(str_body)] for str_date, str_body in list_entries],
        columns=list(tuple_columns),
    ).assign(DATA=lambda df_out: _to_date(df_out["DATA"]))
