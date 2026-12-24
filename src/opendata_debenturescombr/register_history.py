"""SND per-asset history cuts: defaults, renegotiations and the daily journal.

``Inadimplências`` and ``Repactuações`` exist only as HTML result tables (their ``_e.asp``
export answers 404); ``Diário`` is a text export, one asset per call. The pages are served to a
plain GET with ``dd/mm/yyyy`` dates. A page that answers "Não existe resposta" is an empty
frame.

Known limit: the ``Repactuações`` page also takes an ``evento`` filter (``AGD``/``AGE``/``RCA``),
but no combination that works was found (an empty asset returns no rows and a missing date range
is refused), so it is not exposed; filter ``DELIBERACAO`` on the returned frame instead.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from functools import partial
import hashlib
from pathlib import Path
import re
import tempfile
from urllib.parse import urlencode

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_DAILY_JOURNAL,
    CONTRACT_DEFAULTS,
    CONTRACT_RENEGOTIATIONS,
)
from opendata_debenturescombr._internal.utils.daily_cache import (
    download_daily,
    resolve_cache_dir,
)
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.provenance import (
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.register_history_frame import (
    parse_daily_journal,
    parse_defaults,
    parse_renegotiations,
)
from opendata_debenturescombr._internal.utils.tabular_reader import (
    ContractError,
    FileContract,  # noqa: TID251 -- type annotation only
)
from opendata_debenturescombr._internal.utils.typing import type_checker


URL_DEFAULTS = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
    "inadimplencias_r.asp"
)
URL_RENEGOTIATIONS = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
    "repactuacoes_r.asp"
)
URL_DAILY_JOURNAL = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/diario_e.asp"
)
_STR_DATE_FORMAT = "%d/%m/%Y"
_RE_ASSET_CODE: re.Pattern[str] = re.compile(r"[A-Za-z0-9]+")


@type_checker
def _check_asset_code(str_asset_code: str, *, bool_allow_empty: bool) -> None:
    """Raise unless the code is a plain SND code (or empty, where empty means all assets).

    The code reaches the URL query and the cache file name, so anything else (``../../x``)
    could write outside the cache directory.

    Raises
    ------
    ValueError
        When the value is not alphanumeric.
    """
    if not (_RE_ASSET_CODE.fullmatch(str_asset_code) or (bool_allow_empty and not str_asset_code)):
        raise ValueError(f"invalid asset code: {str_asset_code!r}")


@type_checker
def _stamp(
    df_frame: pd.DataFrame, *, str_url: str, cls_contract: FileContract, bytes_body: bytes
) -> pd.DataFrame:
    """Append the provenance columns for one response."""
    return stamp_provenance(
        df_frame,
        str_url=str_url,
        cls_contract=cls_contract,
        str_content_hash=hashlib.sha256(bytes_body).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )


@type_checker
def _require_range(*, dt_start: date, dt_end: date) -> None:
    """Refuse a reversed range before any download (the source answers it as "no result").

    Both bounds are compared as calendar days, so a ``date`` and a ``datetime`` can be mixed.
    """
    if _as_date(dt_end) < _as_date(dt_start):
        raise ValueError(f"dt_end {dt_end} precedes dt_start {dt_start}")


@type_checker
def _require_asset(df_frame: pd.DataFrame, *, str_column: str, str_asset_code: str) -> None:
    """Raise when a filtered read returns a different asset than the one requested.

    The source matches the code case-insensitively, so the comparison is too. An empty code
    means every asset and is not checked.
    """
    set_found = set(df_frame[str_column].str.casefold())
    if str_asset_code and not set_found <= {str_asset_code.casefold()}:
        raise ValueError(f"asked for {str_asset_code!r}, the source returned {sorted(set_found)}")


@type_checker
def _as_date(dt_value: date) -> date:
    """Return the calendar day of a ``date`` or ``datetime`` (the frames hold plain dates)."""
    return dt_value.date() if isinstance(dt_value, datetime) else dt_value


@type_checker
def _require_dates_in_range(
    df_frame: pd.DataFrame, *, str_column: str, dt_start: date, dt_end: date
) -> None:
    """Raise when the source returns a date outside the range that was asked for."""
    if not df_frame[str_column].between(_as_date(dt_start), _as_date(dt_end)).all():
        raise ValueError(f"{str_column} holds dates outside {dt_start} to {dt_end}")


@type_checker
def _read_page(
    str_url: str,
    *,
    str_key: str,
    dt_reference: date | None,
    path_cache_dir: Path | None,
    bool_use_cache: bool,
    fn_download: DownloadFn,
) -> Path:
    """Fetch one result page through the daily cache and return its path."""
    return download_daily(
        str_url,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key=str_key,
        dt_reference=dt_reference or date.today(),
        str_suffix=".html",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )


@type_checker
def _parse_page(
    path_page: Path,
    *,
    str_url: str,
    str_asset_code: str,
    str_date_column: str,
    dt_start: date,
    dt_end: date,
    fn_parse: Callable[[bytes], pd.DataFrame],
    cls_contract: FileContract,
) -> pd.DataFrame:
    """Parse a cached page, check its asset and dates, and stamp provenance.

    A parse or contract failure evicts the cached file, so a bad page is not served again.
    """
    bytes_page = path_page.read_bytes()
    try:
        df_frame = fn_parse(bytes_page)
        _require_asset(
            df_frame, str_column="INFERIDO_CODIGO_DO_ATIVO", str_asset_code=str_asset_code
        )
        _require_dates_in_range(
            df_frame, str_column=str_date_column, dt_start=dt_start, dt_end=dt_end
        )
    except (ValueError, ContractError):
        path_page.unlink(missing_ok=True)
        raise
    return _stamp(df_frame, str_url=str_url, cls_contract=cls_contract, bytes_body=bytes_page)


@type_checker
def _history_url(
    str_base: str, *, dt_start: date, dt_end: date, str_asset_code: str, str_op_exc: str
) -> str:
    """Build the query URL of a history page (dates ``dd/mm/yyyy``, slashes kept)."""
    _check_asset_code(str_asset_code, bool_allow_empty=True)
    str_query = urlencode(
        {
            "op_exc": str_op_exc,
            "emissor": "",
            "ativo": str_asset_code,
            "dt_ini": dt_start.strftime(_STR_DATE_FORMAT),
            "dt_fim": dt_end.strftime(_STR_DATE_FORMAT),
        },
        safe="/",
    )
    return f"{str_base}?{str_query}"


@type_checker
def read_defaults(
    *,
    dt_start: date,
    dt_end: date,
    str_asset_code: str = "",
    bool_include_excluded: bool = True,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND defaults history (``Inadimplências``) for a date range.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/inadimplencias_r.asp

    The page lists a date, then every asset that defaulted on it; the date is carried to each
    asset row. Most of the history sits in assets no longer registered, so excluded assets are
    included by default.

    Parameters
    ----------
    dt_start : datetime.date
        First day of the range.
    dt_end : datetime.date
        Last day of the range.
    str_asset_code : str, optional
        Restrict to one asset code; empty for all, by default ``""``.
    bool_include_excluded : bool, optional
        Include assets already excluded from the register, by default ``True``.
    dt_reference : datetime.date, optional
        The day keying the daily cache; defaults to today.
    path_cache_dir : pathlib.Path, optional
        Directory for the daily cache; defaults to ``$XDG_CACHE_HOME/opendata-debenturescombr``.
    bool_use_cache : bool, optional
        ``False`` re-downloads even when the day's file is cached, by default ``True``.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        ``INFERIDO_DATA`` (``date``), ``ATIVO`` (``EMITTER - CODE``), ``MOTIVO`` and
        ``INFERIDO_CODIGO_DO_ATIVO``, then the provenance columns; empty when the source
        answers "Não existe resposta".

    Raises
    ------
    ValueError
        When ``str_asset_code`` is not alphanumeric, ``dt_end`` precedes ``dt_start``, the
        source returns another asset or a date outside the range, the page body is blank (a
        truncated response is not the "Não existe resposta" notice), or the page layout differs
        from the pinned contract (the cached page is then evicted).
    """
    _require_range(dt_start=dt_start, dt_end=dt_end)
    str_url = _history_url(
        URL_DEFAULTS,
        dt_start=dt_start,
        dt_end=dt_end,
        str_asset_code=str_asset_code,
        str_op_exc=str(bool_include_excluded),
    )
    str_span = f"{dt_start:%Y%m%d}-{dt_end:%Y%m%d}"
    path_page = _read_page(
        str_url,
        str_key=f"snd-defaults-{str_span}-{str_asset_code.casefold()}-{bool_include_excluded}",
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    return _parse_page(
        path_page,
        str_url=str_url,
        str_asset_code=str_asset_code,
        str_date_column="INFERIDO_DATA",
        dt_start=dt_start,
        dt_end=dt_end,
        fn_parse=partial(parse_defaults, cls_contract=CONTRACT_DEFAULTS),
        cls_contract=CONTRACT_DEFAULTS,
    )


@type_checker
def read_renegotiations(
    *,
    dt_start: date,
    dt_end: date,
    str_asset_code: str = "",
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND renegotiations history (``Repactuações``) for a date range.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/repactuacoes_r.asp

    Registered and excluded assets are both read. The page's ``evento`` filter is not exposed
    (no working combination was found); filter ``DELIBERACAO`` on the result instead.

    Parameters
    ----------
    dt_start : datetime.date
        First day of the range.
    dt_end : datetime.date
        Last day of the range.
    str_asset_code : str, optional
        Restrict to one asset code; empty for all, by default ``""``.
    dt_reference : datetime.date, optional
        The day keying the daily cache; defaults to today.
    path_cache_dir : pathlib.Path, optional
        Directory for the daily cache; defaults to ``$XDG_CACHE_HOME/opendata-debenturescombr``.
    bool_use_cache : bool, optional
        ``False`` re-downloads even when the day's file is cached, by default ``True``.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        ``DATA_DE_REPACTUACAO`` (``date``), ``ATIVO`` (``EMITTER - CODE``), ``DELIBERACAO``
        (text such as ``RCA - 13/01/2000``) and ``INFERIDO_CODIGO_DO_ATIVO``, then the
        provenance columns; empty when the source answers "Não existe resposta".

    Raises
    ------
    ValueError
        When ``str_asset_code`` is not alphanumeric, ``dt_end`` precedes ``dt_start``, the
        source returns another asset or a date outside the range, the page body is blank (a
        truncated response is not the "Não existe resposta" notice), or the page layout differs
        from the pinned contract (the cached page is then evicted).
    """
    _require_range(dt_start=dt_start, dt_end=dt_end)
    str_url = _history_url(
        URL_RENEGOTIATIONS,
        dt_start=dt_start,
        dt_end=dt_end,
        str_asset_code=str_asset_code,
        str_op_exc="Nada",
    )
    str_span = f"{dt_start:%Y%m%d}-{dt_end:%Y%m%d}"
    path_page = _read_page(
        str_url,
        str_key=f"snd-renegotiations-{str_span}-{str_asset_code.casefold()}",
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    return _parse_page(
        path_page,
        str_url=str_url,
        str_asset_code=str_asset_code,
        str_date_column="DATA_DE_REPACTUACAO",
        dt_start=dt_start,
        dt_end=dt_end,
        fn_parse=partial(parse_renegotiations, cls_contract=CONTRACT_RENEGOTIATIONS),
        cls_contract=CONTRACT_RENEGOTIATIONS,
    )


@type_checker
def read_daily_journal(
    str_asset_code: str, *, fn_download: DownloadFn = download_file
) -> pd.DataFrame:
    """Read the SND daily journal (``Diário``) of one asset.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/diario_e.asp

    Most assets have no journal and the source answers with an empty body, which is an empty
    frame. That empty body is why this read bypasses the daily cache (it refuses empty files).

    Parameters
    ----------
    str_asset_code : str
        The asset code, e.g. ``"SBSP13"``.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        One row per journal entry: ``ATIVO``, ``SERIE``, ``SITUACAO``, ``CRITERIO_DE_CALCULO``,
        ``DATA`` (``date``) and ``TEXTO`` (free text), then the provenance columns; empty when
        the asset has no journal.

    Raises
    ------
    ValueError
        When ``str_asset_code`` is empty or not alphanumeric, the export layout differs from
        the pinned contract, the export holds a second asset block, or two adjacent entries look
        like one quoted text cut in two. A free-text line that starts with ``Data`` or ``Ativo``
        followed by a colon and a tab is indistinguishable from a header, so such an export may
        raise.

    Notes
    -----
    A complete ``Data``/``Texto`` pair inside a quoted free text splits that entry in two. When
    the first half starts with a quote and holds an odd number of quotes, and the second half
    ends with a quote and holds an odd number, the read raises. The pair inside an unquoted
    text, a quoted text whose halves hold an even number of quotes, or one cut by two or more
    embedded pairs (its halves are not adjacent), leaves no mark: no
    error is raised and the extra row is returned as if it were real. No real export with such
    a pair was found (869 entries of 116 assets read on 2026-12-24), so the behaviour is
    pinned with synthetic exports only. Two independent entries with stray quotes can match
    the same pattern and raise.
    """
    _check_asset_code(str_asset_code, bool_allow_empty=False)
    str_query = urlencode({"op_exc": "", "emissor": "", "ativo": str_asset_code})
    str_url = f"{URL_DAILY_JOURNAL}?{str_query}"
    with tempfile.TemporaryDirectory() as str_tmp:
        path_export = fn_download(str_url=str_url, path_dest=Path(str_tmp) / "diario.txt")
        bytes_export = path_export.read_bytes()
    df_journal = parse_daily_journal(bytes_export, cls_contract=CONTRACT_DAILY_JOURNAL)
    _require_asset(df_journal, str_column="ATIVO", str_asset_code=str_asset_code)
    return _stamp(
        df_journal,
        str_url=str_url,
        cls_contract=CONTRACT_DAILY_JOURNAL,
        bytes_body=bytes_export,
    )
