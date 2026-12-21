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
"""

from __future__ import annotations

from opendata_debenturescombr._internal.utils.snd_export import upper_snake
from opendata_debenturescombr._internal.utils.typing import type_checker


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
    """
    return (
        _DICT_KIND_BY_TABS.get(str_line.count("\t"))
        or _DICT_KIND_BY_TEXT[bool(str_line.strip(" ;"))]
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
        When the line carries a label other than the known ones: the layout changed and the
        read must not guess.
    """
    dict_fields = {
        upper_snake(str_label): _clean(str_value)
        for str_label, _, str_value in (_clean(c).partition(":") for c in str_line.split("\t"))
    }
    set_unknown = set(dict_fields) - set(TUPLE_CONTACT_COLUMNS)
    if set_unknown:
        raise ValueError(f"unknown contact label(s) in the participant export: {set_unknown}")
    return dict_fields


@type_checker
def _row(dict_state: dict, *, tuple_assets: tuple[str | None, ...]) -> dict[str, str | None]:
    """Build one output row from the current participant and one asset (or none).

    Parameters
    ----------
    dict_state : dict
        The parser state (current participant and contact).
    tuple_assets : tuple
        Issuer, asset code and status; ``None`` cells for a participant with no assets.

    Returns
    -------
    dict
        One value per column of ``TUPLE_PARTICIPANT_COLUMNS``.
    """
    dict_row = dict.fromkeys(TUPLE_PARTICIPANT_COLUMNS)
    dict_row[STR_PARTICIPANT] = dict_state["participant"]
    dict_row.update(dict_state["contact"])
    dict_row.update(zip(TUPLE_ASSET_COLUMNS, tuple_assets, strict=True))
    return dict_row


@type_checker
def _flush(dict_state: dict) -> None:
    """Emit a row for the closing participant when it served no asset.

    Parameters
    ----------
    dict_state : dict
        The parser state, updated in place.
    """
    if dict_state["participant"] is not None and not dict_state["has_assets"]:
        dict_state["rows"].append(_row(dict_state, tuple_assets=(None, None, None)))


@type_checker
def _on_name(dict_state: dict, *, str_line: str) -> None:
    """Remember the latest name line: the contact line right below it claims it."""
    dict_state["name"] = _clean(str_line)


@type_checker
def _on_blank(dict_state: dict, *, str_line: str) -> None:
    """Ignore a blank line."""


@type_checker
def _on_contact(dict_state: dict, *, str_line: str) -> None:
    """Close the previous participant and open the one the contact line belongs to."""
    _flush(dict_state)
    dict_state["participant"] = dict_state["name"]
    dict_state["contact"] = _parse_contact(str_line)
    dict_state["has_assets"] = False


@type_checker
def _add_asset(dict_state: dict, *, list_cells: list[str]) -> None:
    """Append the row of one asset served by the current participant."""
    dict_state["has_assets"] = True
    dict_state["rows"].append(_row(dict_state, tuple_assets=tuple(list_cells)))


@type_checker
def _skip_header(dict_state: dict, *, list_cells: list[str]) -> None:
    """Skip the ``Emissores / Ativos / Situação`` header row repeated in every block."""


@type_checker
def _on_asset(dict_state: dict, *, str_line: str) -> None:
    """Route an asset line to the header skipper or to the row builder."""
    list_cells = [_clean(str_cell) for str_cell in str_line.split("\t")]
    dict_route = {True: _skip_header, False: _add_asset}
    dict_route[upper_snake(list_cells[0]) == TUPLE_ASSET_COLUMNS[0]](
        dict_state, list_cells=list_cells
    )


_DICT_HANDLERS = {
    "name": _on_name,
    "blank": _on_blank,
    "contact": _on_contact,
    "asset": _on_asset,
}


@type_checker
def parse_participants(str_text: str) -> list[dict[str, str | None]]:
    """Turn a participant export into one row per participant-asset pair.

    Single pass over the lines, O(n) time and O(1) state beyond the output; a participant
    with no listed asset yields one row with empty asset columns, asset rows that precede
    every name line yield rows with an empty participant.

    Parameters
    ----------
    str_text : str
        The decoded export.

    Returns
    -------
    list of dict
        Rows keyed by ``TUPLE_PARTICIPANT_COLUMNS``.
    """
    dict_state: dict = {
        "name": None,
        "participant": None,
        "contact": {},
        "has_assets": False,
        "rows": [],
    }
    for str_line in str_text.splitlines():
        _DICT_HANDLERS[_kind(str_line)](dict_state, str_line=str_line)
    _flush(dict_state)
    return dict_state["rows"]
