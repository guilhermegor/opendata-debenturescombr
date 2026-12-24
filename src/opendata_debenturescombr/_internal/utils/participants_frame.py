r"""Block parser of the SND participant registers (pure functions, no I/O).

The four ``participantes/*_e.asp`` exports (agentes fiduciários, bancos mandatários,
coordenadores, instituições depositárias) are not flat tables. Each participant is a block:

1. a name line with no tab;
2. a contact line with one tab, ``Contato:<x>\\tTelefone:<y>`` (the coordenadores export wraps
   every cell in ``;``: ``;CONTATO:<x>\\t;TELEFONE:<y>;``);
3. a column-header row (``Emissores\\tAtivos\\tSituação``);
4. one row per asset the participant serves (issuer, asset code, status).

Evidence for the columns, from the files measured on 2026-12-21:

- ``CONTATO`` and ``TELEFONE`` are the labels the contact line carries.
- ``EMISSORES``, ``ATIVOS`` and ``SITUACAO`` are the labels of the header row.
- The name line carries no label, so its column is ``INFERIDO_PARTICIPANTE``: it sits right
  above the contact line of every block (all four exports, zero exceptions) and, in the asset
  rows below, the issuer is a different column, so it names the participant that serves them.
- The instituições depositárias export opens with a run of asset rows before any name line;
  those rows have no participant and keep ``INFERIDO_PARTICIPANTE`` empty rather than guess.
  Even then the export must hold at least one participant block, or it is refused.
- Known limit: a header row renamed *after* a lost name and contact block is a two-tab line like
  any asset row, so it is read as an asset of the previous participant. Telling it apart would
  mean guessing which cell text is a label and which an issuer, so the parser does not try.
  A cut download is caught earlier, by the ``Content-Length`` check of the downloader.

The first non-blank line is the report title and must be a name line that opens with the title
the reader expects (:func:`parse_participants`); a page that is not an export fails there.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import TypeChecker, type_checker


@dataclass
class _State(metaclass=TypeChecker):
    """Parser state: the latest name line, the open participant and the rows so far."""

    str_name: str | None = None
    str_participant: str | None = None
    dict_contact: dict[str, str | None] = field(default_factory=dict)
    bool_has_assets: bool = False
    bool_expect_header: bool = False
    bool_orphans: bool = False
    bool_need_block: bool = False
    bool_title_seen: bool = False
    list_rows: list[dict[str, str | None]] = field(default_factory=list)


STR_PARTICIPANT = "INFERIDO_PARTICIPANTE"
TUPLE_CONTACT_COLUMNS = ("CONTATO", "TELEFONE")
TUPLE_ASSET_COLUMNS = ("EMISSORES", "ATIVOS", "SITUACAO")
TUPLE_PARTICIPANT_COLUMNS = (STR_PARTICIPANT, *TUPLE_CONTACT_COLUMNS, *TUPLE_ASSET_COLUMNS)

_DICT_KIND_BY_TABS = {1: "contact", 2: "asset"}
_DICT_KIND_BY_TEXT = {True: "name", False: "blank"}


@type_checker
def _clean(str_cell: str) -> str:
    """Strip the padding blanks and the ``;`` wrapper of a cell.

    Parameters
    ----------
    str_cell : str
        One cell as the export writes it.

    Returns
    -------
    str
        The cell text.
    """
    return str_cell.strip().strip(";").strip()


@type_checker
def _kind(str_line: str) -> str:
    """Classify one line of the export by its tab count, then by whether it has text.

    Parameters
    ----------
    str_line : str
        One line, without its line terminator.

    Returns
    -------
    str
        ``"contact"``, ``"asset"``, ``"name"`` or ``"blank"``.

    Raises
    ------
    ValueError
        When the line has more than two tabs: no known line shape has them, so the layout
        changed and the read must not guess.
    """
    if str_line.count("\t") > max(_DICT_KIND_BY_TABS):
        raise ValueError(f"unexpected tab count in the participant export: {str_line!r}")
    return (
        _DICT_KIND_BY_TABS.get(str_line.count("\t")) or _DICT_KIND_BY_TEXT[bool(_clean(str_line))]
    )


@type_checker
def _check_contact_labels(list_parts: list[tuple[str, str, str]]) -> None:
    """Refuse a contact line whose labels are not ``Contato:`` then ``Telefone:``.

    Parameters
    ----------
    list_parts : list of tuple
        Each cell of the contact line split at its first colon (label, separator, value).

    Raises
    ------
    ValueError
        On an unknown or duplicated label, or on a cell with no colon.
    """
    tuple_found = tuple((upper_snake(str_label), str_sep) for str_label, str_sep, _ in list_parts)
    if tuple_found != tuple((str_col, ":") for str_col in TUPLE_CONTACT_COLUMNS):
        raise ValueError(
            f"unknown contact label(s), duplicate or unlabelled contact line in the participant "
            f"export (expected Contato then Telefone, each with a colon; "
            f"got {len(list_parts)} cell(s))"
        )


@type_checker
def _parse_contact(str_line: str) -> dict[str, str | None]:
    r"""Read a contact line into ``{LABEL: value}`` with the labels the file carries.

    Parameters
    ----------
    str_line : str
        A contact line (``Contato:<x>\\tTelefone:<y>``).

    Returns
    -------
    dict
        Label in UPPER_SNAKE to value.

    Raises
    ------
    ValueError
        When the labels are not exactly the known ones, once each and in order, each followed
        by a colon: the layout changed and the read must not guess.
    """
    list_parts = [_clean(str_cell).partition(":") for str_cell in str_line.split("\t")]
    _check_contact_labels(list_parts)
    return {upper_snake(str_label): _clean(str_value) for str_label, _, str_value in list_parts}


@type_checker
def _row(cls_state: _State, *, tuple_assets: tuple[str | None, ...]) -> dict[str, str | None]:
    """Build one output row from the current participant and one asset (or none).

    Parameters
    ----------
    cls_state : _State
        The parser state (current participant and contact).
    tuple_assets : tuple
        Issuer, asset code and status; ``None`` cells for a participant with no assets.

    Returns
    -------
    dict
        One value per column of ``TUPLE_PARTICIPANT_COLUMNS``.
    """
    dict_row: dict[str, str | None] = dict.fromkeys(TUPLE_PARTICIPANT_COLUMNS)
    dict_row[STR_PARTICIPANT] = cls_state.str_participant
    dict_row.update(cls_state.dict_contact)
    dict_row.update(zip(TUPLE_ASSET_COLUMNS, tuple_assets, strict=True))
    return dict_row


@type_checker
def _flush(cls_state: _State) -> None:
    """Emit a row for the closing participant when it served no asset.

    Parameters
    ----------
    cls_state : _State
        The parser state, updated in place.
    """
    if cls_state.str_participant is not None and not cls_state.bool_has_assets:
        cls_state.list_rows.append(_row(cls_state, tuple_assets=(None, None, None)))


@type_checker
def _check_pending_name(cls_state: _State) -> None:
    """Refuse a name line left without a contact line.

    The report title is consumed by ``_on_name`` and never pending, so any pending name here
    is a participant that lost its contact line.

    Parameters
    ----------
    cls_state : _State
        The parser state.

    Raises
    ------
    ValueError
        When a name line is still unclaimed.
    """
    if cls_state.str_name is not None:
        raise ValueError("participant export: name line without a contact line")


@type_checker
def _check_header_done(cls_state: _State) -> None:
    """Refuse to leave a block whose asset header never came.

    Parameters
    ----------
    cls_state : _State
        The parser state.

    Raises
    ------
    ValueError
        When the last contact line is still waiting for its ``Emissores / Ativos / Situação``
        row: a new name line came first, or the download was cut.
    """
    if cls_state.bool_expect_header:
        raise ValueError("participant export: block without its asset header")


@type_checker
def _check_title(str_text: str, *, str_title: str) -> None:
    """Refuse an export whose first non-blank line is not the expected report title.

    Parameters
    ----------
    str_text : str
        The decoded export.
    str_title : str
        The title the register opens with (accents, case and trailing text such as the
        coordenadores timestamp are ignored); the match ends at a word boundary, so
        ``RELACAO_DE_X`` does not accept ``RELACAO_DE_XYZ``.

    Raises
    ------
    ValueError
        When the first non-blank line is not a name line that starts with the title; the
        message quotes that line (cut at 80 characters) and the expected title.
    """
    str_first = next((str_line for str_line in str_text.split("\n") if _clean(str_line)), "")
    str_want = upper_snake(str_title)
    is_title = f"{upper_snake(str_first)}_".startswith(f"{str_want}_")
    if (_kind(str_first), is_title) != ("name", True):
        raise ValueError(
            f"participant export: unexpected title line {_clean(str_first)[:80]!r}"
            f" (expected a name line starting with {str_title!r})"
        )


@type_checker
def _check_assets_not_header(list_cells: list[str]) -> None:
    """Refuse a header row where an asset row belongs.

    Parameters
    ----------
    list_cells : list of str
        The cleaned cells of the row.

    Raises
    ------
    ValueError
        When the row is the asset header: its block lost the name and contact lines, and the
        assets below would go to the previous participant.
    """
    if tuple(map(upper_snake, list_cells)) == TUPLE_ASSET_COLUMNS:
        raise ValueError("participant export: asset header outside a freshly opened block")


@type_checker
def _check_owner(cls_state: _State) -> None:
    """Refuse an asset row that no participant owns, unless the export allows leading ones.

    Parameters
    ----------
    cls_state : _State
        The parser state.

    Raises
    ------
    ValueError
        When no participant is open and the export does not allow leading unowned assets.
    """
    if cls_state.str_participant is None and not cls_state.bool_orphans:
        raise ValueError("participant export: asset row outside any participant block")


@type_checker
def _on_name(cls_state: _State, *, str_line: str) -> None:
    """Remember the latest name line: the contact line right below it claims it.

    The first name line of the export is the report title and is dropped.

    Raises
    ------
    ValueError
        When an earlier name line is still unclaimed, or the open block has no asset header yet.
    """
    if not cls_state.bool_title_seen:
        cls_state.bool_title_seen = True
        return
    _check_pending_name(cls_state)
    _check_header_done(cls_state)
    cls_state.str_name = _clean(str_line)


@type_checker
def _on_blank(cls_state: _State, *, str_line: str) -> None:
    """Ignore a blank line."""


@type_checker
def _on_contact(cls_state: _State, *, str_line: str) -> None:
    """Close the previous participant and open the one the contact line belongs to.

    Raises
    ------
    ValueError
        When no name line is waiting above the contact line.
    """
    if cls_state.str_name is None:
        raise ValueError("participant export: contact line without a name line above it")
    _flush(cls_state)
    cls_state.str_participant = cls_state.str_name
    cls_state.str_name = None
    cls_state.dict_contact = _parse_contact(str_line)
    cls_state.bool_has_assets = False
    cls_state.bool_expect_header = True
    cls_state.bool_need_block = False


@type_checker
def _add_asset(cls_state: _State, *, list_cells: list[str]) -> None:
    """Append the row of one asset served by the current participant.

    Raises
    ------
    ValueError
        When the row has no owner, follows a name line with no contact line, or is a header.
    """
    _check_owner(cls_state)
    _check_pending_name(cls_state)
    _check_assets_not_header(list_cells)
    cls_state.bool_has_assets = True
    cls_state.list_rows.append(_row(cls_state, tuple_assets=tuple(list_cells)))


@type_checker
def _skip_header(cls_state: _State, *, list_cells: list[str]) -> None:
    """Check and skip the ``Emissores / Ativos / Situação`` row that opens every block.

    Raises
    ------
    ValueError
        When the row is not the three known labels, in order.
    """
    if tuple(map(upper_snake, list_cells)) != TUPLE_ASSET_COLUMNS:
        raise ValueError(f"unexpected asset header in the participant export: {list_cells}")
    cls_state.bool_expect_header = False


_DICT_ASSET_ROUTE = {True: _skip_header, False: _add_asset}


@type_checker
def _on_asset(cls_state: _State, *, str_line: str) -> None:
    """Route an asset line: the first one after a contact line is the header, the rest are rows."""
    list_cells = [_clean(str_cell) for str_cell in str_line.split("\t")]
    _DICT_ASSET_ROUTE[cls_state.bool_expect_header](cls_state, list_cells=list_cells)


_DICT_HANDLERS = {
    "name": _on_name,
    "blank": _on_blank,
    "contact": _on_contact,
    "asset": _on_asset,
}


@type_checker
def _check_end(cls_state: _State) -> None:
    """Refuse an export that ends inside a block, or that holds no block at all in orphan mode.

    Parameters
    ----------
    cls_state : _State
        The parser state.

    Raises
    ------
    ValueError
        When a name line is unclaimed, a header is awaited, or no participant block was found
        though the export was allowed leading orphan rows.
    """
    _check_pending_name(cls_state)
    _check_header_done(cls_state)
    if cls_state.bool_need_block:
        raise ValueError("participant export: no participant block")


@type_checker
def parse_participants(
    str_text: str, *, str_title: str, bool_orphans: bool = False
) -> list[dict[str, str | None]]:
    """Turn a participant export into one row per participant-asset pair.

    Single pass over the lines, O(n) time and O(1) state beyond the output; a participant
    with no listed asset yields one row with empty asset columns.

    Parameters
    ----------
    str_text : str
        The decoded export.
    str_title : str
        The report title the export must open with; the title line itself is dropped.
    bool_orphans : bool, optional
        ``True`` lets asset rows that precede every contact line through, with an empty
        participant (the instituições depositárias export), provided a block follows;
        otherwise they raise.

    Returns
    -------
    list of dict
        Rows keyed by ``TUPLE_PARTICIPANT_COLUMNS``.

    Raises
    ------
    ValueError
        When the title is not the expected one or the block layout is broken, including a name
        line left unclaimed or a header never reached at the end.
    """
    _check_title(str_text, str_title=str_title)
    cls_state = _State(bool_orphans=bool_orphans, bool_need_block=bool_orphans)
    for str_line in str_text.split("\n"):
        _DICT_HANDLERS[_kind(str_line)](cls_state, str_line=str_line)
    _check_end(cls_state)
    _flush(cls_state)
    return cls_state.list_rows


@type_checker
def build_participants_frame(
    str_text: str, *, str_title: str, bool_orphans: bool = False
) -> pd.DataFrame:
    """Parse a participant export into a text-typed frame, one row per participant-asset pair.

    Parameters
    ----------
    str_text : str
        The decoded export.
    str_title : str
        The report title the export must open with; see :func:`parse_participants`.
    bool_orphans : bool, optional
        Allow leading asset rows with no participant; see :func:`parse_participants`.

    Returns
    -------
    pd.DataFrame
        Columns ``TUPLE_PARTICIPANT_COLUMNS``, all nullable ``string``.
    """
    return pd.DataFrame(
        parse_participants(str_text, str_title=str_title, bool_orphans=bool_orphans),
        columns=list(TUPLE_PARTICIPANT_COLUMNS),
        dtype="string",
    )
