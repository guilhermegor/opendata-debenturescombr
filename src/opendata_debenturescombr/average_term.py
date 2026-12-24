"""SND average term: per-asset term to maturity and to renegotiation, in years.

The *Sistema Nacional de Debêntures* serves the *Prazo Médio* report (``prazo-medio_e.asp``)
as one tab-separated latin-1 export, regenerated on every request, so the reader caches one
download per reference day and filter set. Unfiltered, the export is the whole registry (about
10,000 assets, registered and excluded). The date range filters the **issue date**
(``dataCVM=e``; the report's other option, ``r``, is the CVM registration date). The two
headline averages in the export's preamble are dropped: the simple mean of the rows' maturity
terms (29.5 years on 2026-12-22) does not reproduce the 6,8 the export states, so they cannot
be derived from the rows.
"""

from __future__ import annotations

from datetime import date
import hashlib
from pathlib import Path
import tempfile
from urllib.parse import urlencode

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_AVERAGE_TERM,
    STR_FIRST_LABEL_AVERAGE_TERM,
)
from opendata_debenturescombr._internal.utils.average_term_frame import normalise_average_term
from opendata_debenturescombr._internal.utils.daily_cache import (
    download_daily,
    evict_daily_entry,
    resolve_cache_dir,
)
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.provenance import (
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.retry import LogEmitter
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.tabular_reader import ContractError, read_table
from opendata_debenturescombr._internal.utils.typing import type_checker


URL_AVERAGE_TERM = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
    "prazo-medio_e.asp"
)
_DICT_EXCLUDED = {None: "Nada", True: "True", False: "False"}


@type_checker
def _format_day(dt_day: date | None) -> str:
    """Return a day as the ``dd/mm/yyyy`` the report asks for (empty when unset)."""
    return dt_day.strftime("%d/%m/%Y") if dt_day else ""


@type_checker
def _build_url(
    *,
    bool_excluded: bool | None,
    dt_issue_start: date | None,
    dt_issue_end: date | None,
) -> str:
    """Build the export URL with the same empty parameter set the report's own link carries."""
    str_query = urlencode(
        {
            "Ativo": "",
            "Emissor": "",
            "dataCVM": "e",
            "dt_ini": _format_day(dt_issue_start),
            "dt_fim": _format_day(dt_issue_end),
            "anoini": "",
            "anofim": "",
            "ComRepactuacao": "",
            "Op_exc": _DICT_EXCLUDED[bool_excluded],
        }
    )
    return f"{URL_AVERAGE_TERM}?{str_query}"


@type_checker
def _parse_export(bytes_export: bytes) -> pd.DataFrame:
    """Parse the export bytes into the typed frame, refusing one cut off mid-line.

    The export writes no closing line, so a cut is detectable only as an unterminated last line.
    """
    bytes_body = strip_preamble(bytes_export, str_first_label=STR_FIRST_LABEL_AVERAGE_TERM)
    if not bytes_body.endswith(b"\n"):
        raise ValueError("SND average term export ends mid-line: cut off")
    with tempfile.TemporaryDirectory() as str_tmp:
        path_body = Path(str_tmp) / "body.csv"
        path_body.write_bytes(bytes_body)
        df_raw = read_table(
            path_body,
            str_sheet="",
            dict_dtypes=dict.fromkeys(CONTRACT_AVERAGE_TERM.tuple_required, "str"),
            cls_contract=CONTRACT_AVERAGE_TERM,
            str_csv_sep="\t",
            str_encoding=STR_SND_ENCODING,
        )
    return normalise_average_term(df_raw)


@type_checker
def _require_rows(df_typed: pd.DataFrame, *, bool_undated: bool) -> pd.DataFrame:
    """Refuse a zero-row frame from an undated export, which covers thousands of assets."""
    if bool_undated and df_typed.empty:
        raise ValueError("SND average term export has no rows without a date range: source broken")
    return df_typed


@type_checker
def _check_range(*, dt_issue_start: date | None, dt_issue_end: date | None) -> None:
    """Refuse a range whose start falls after its end, before any download."""
    if (
        dt_issue_start
        and dt_issue_end
        and dt_issue_start.timetuple()[:3] > dt_issue_end.timetuple()[:3]
    ):
        raise ValueError(f"dt_issue_start {dt_issue_start} is after dt_issue_end {dt_issue_end}")


@type_checker
def _parse_or_evict(bytes_export: bytes, *, path_export: Path, bool_undated: bool) -> pd.DataFrame:
    """Parse the export, deleting it from the cache when the source refuses parsing."""
    try:
        df_typed = _require_rows(_parse_export(bytes_export), bool_undated=bool_undated)
    except (ValueError, ContractError):
        evict_daily_entry(path_export, bytes_seen=bytes_export)
        raise
    return _drop_empty_cache(df_typed, bytes_export=bytes_export, path_export=path_export)


@type_checker
def _drop_empty_cache(
    df_typed: pd.DataFrame, *, bytes_export: bytes, path_export: Path
) -> pd.DataFrame:
    """Keep an empty dated result out of the cache, log it, and return the frame unchanged.

    A range matching nothing is legitimate, but a briefly broken header-only reply would
    otherwise stay cached for the whole day; the cost is one download on every repeated call
    of that range. The log line marks every such result, so a run of them for one range is the
    sign of a broken source rather than of a range with no matches.
    """
    if df_typed.empty:
        LogEmitter().log_message(
            str_message=f"SND average term returned no rows for a dated range: {path_export.name}",
            str_level="warning",
        )
        evict_daily_entry(path_export, bytes_seen=bytes_export)
    return df_typed


@type_checker
def read_average_term(
    *,
    bool_excluded: bool | None = None,
    dt_issue_start: date | None = None,
    dt_issue_end: date | None = None,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND average term (*Prazo Médio*) of the debentures.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/prazo-medio_e.asp

    Parameters
    ----------
    bool_excluded : bool, optional
        ``True`` for the excluded assets only, ``False`` for the registered ones only; the
        default ``None`` leaves the filter off, as the report's own link does.
    dt_issue_start : datetime.date, optional
        First issue day to include. Given alone, it keeps every asset issued on or after it
        (measured live 2026-12-23: 677 rows from 2026-01-01, none earlier).
    dt_issue_end : datetime.date, optional
        Last issue day to include. Given alone, it keeps every asset issued on or before it
        (measured live 2026-12-23: 1,086 rows up to 1999-12-31, none later).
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
        One row per asset, columns named after the source labels in UPPER_SNAKE (``EMISSOR``,
        ``ATIVO``, ``DATA_DE_VENCIMENTO``, ``PRAZO_EM_ANOS_DE_VENCIMENTO``, ...), dates as
        ``date`` (``Indeterminada``, a perpetual debenture's maturity, is missing, and so is a
        maturity the source leaves blank or ``-``: the two are deliberately conflated), terms in
        years as ``Decimal``, then the provenance columns.
        A dated range that matches nothing returns an
        empty frame (same dtypes), not cached: every repeated call downloads again.

    Raises
    ------
    ValueError
        When ``dt_issue_start`` is after ``dt_issue_end`` (raised before any download), when the
        export has no rows although no date range was given (the source is broken), has no header
        row, ends mid-line (cut off) or a typed column holds text of another shape. A refused
        export is deleted from the cache first (best-effort, and only while the file still holds
        the refused bytes), so a retry downloads it again.
    ContractError
        When the header does not match the pinned contract; the export is evicted the same way.
    """
    _check_range(dt_issue_start=dt_issue_start, dt_issue_end=dt_issue_end)
    str_url = _build_url(
        bool_excluded=bool_excluded,
        dt_issue_start=dt_issue_start,
        dt_issue_end=dt_issue_end,
    )
    str_url_hash = hashlib.sha256(str_url.encode()).hexdigest()[:12]
    path_export = download_daily(
        str_url,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key=f"snd-average-term-{str_url_hash}",
        dt_reference=dt_reference or date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    bool_undated = not any([dt_issue_start, dt_issue_end])
    bytes_export = path_export.read_bytes()
    str_content_hash = hashlib.sha256(bytes_export).hexdigest()
    df_typed = _parse_or_evict(bytes_export, path_export=path_export, bool_undated=bool_undated)
    return stamp_provenance(
        df_typed,
        str_url=str_url,
        cls_contract=CONTRACT_AVERAGE_TERM,
        str_content_hash=str_content_hash,
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
