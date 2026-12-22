"""SND financial-events agenda: one row per scheduled event of a debenture.

The *Sistema Nacional de Debêntures* publishes the agenda (``agenda_e.asp``) as one
tab-separated latin-1 export, regenerated on every request; the reader caches one download per
reference day. The URL takes no parameters and always answers with every event scheduled from
the day after generation on (measured 2026-12-22: about 94 500 rows, 2026-12-23 to 2099-12-31,
9.2 MB). The export has no closing legend, so a cut-off is detected only when its last line is
unterminated.
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path
import tempfile

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_EVENTS_AGENDA,
    STR_FIRST_LABEL_EVENTS_AGENDA,
)
from opendata_debenturescombr._internal.utils.daily_cache import (
    download_daily,
    resolve_cache_dir,
)
from opendata_debenturescombr._internal.utils.event_unit_prices_frame import drop_trailing_tab
from opendata_debenturescombr._internal.utils.events_agenda_frame import (
    normalise_events_agenda,
)
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.provenance import (
    hash_artifact,
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.tabular_reader import ContractError, read_table
from opendata_debenturescombr._internal.utils.typing import type_checker


URL_EVENTS_AGENDA = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/eventosfinanceiros/agenda_e.asp"
)


@type_checker
def _parse_export(path_export: Path) -> pd.DataFrame:
    """Read the cached export into the typed frame, without provenance columns."""
    bytes_body = strip_preamble(
        path_export.read_bytes(), str_first_label=STR_FIRST_LABEL_EVENTS_AGENDA
    )
    if not bytes_body.endswith(b"\n"):
        raise ValueError("SND events agenda export ends mid-line: cut off")
    with tempfile.TemporaryDirectory() as str_tmp:
        path_body = Path(str_tmp) / "body.csv"
        path_body.write_bytes(drop_trailing_tab(bytes_body))
        df_raw = read_table(
            path_body,
            str_sheet="",
            dict_dtypes=dict.fromkeys(CONTRACT_EVENTS_AGENDA.tuple_required, "str"),
            cls_contract=CONTRACT_EVENTS_AGENDA,
            str_csv_sep="\t",
            str_encoding=STR_SND_ENCODING,
            int_csv_quoting=csv.QUOTE_NONE,
        )
    return normalise_events_agenda(df_raw)


@type_checker
def _parse_or_evict(path_export: Path) -> pd.DataFrame:
    """Parse the cached export, deleting it from the cache when the source refuses parsing."""
    try:
        return _parse_export(path_export)
    except (ValueError, ContractError):
        path_export.unlink(missing_ok=True)
        raise


@type_checker
def read_events_agenda(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND financial-events agenda (Agenda de Eventos Financeiros).

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/eventosfinanceiros/agenda_e.asp

    Parameters
    ----------
    dt_reference : datetime.date, optional
        The day keying the daily cache; defaults to today. It does not select data: the URL is
        constant, so a past day still gets the current agenda, stored under that day's key.
    path_cache_dir : pathlib.Path, optional
        Directory for the daily cache; defaults to ``$XDG_CACHE_HOME/opendata-debenturescombr``.
    bool_use_cache : bool, optional
        ``False`` re-downloads even when the day's file is cached, by default ``True``.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        One row per scheduled event, columns named after the source labels in
        UPPER_SNAKE (``DATA_DO_EVENTO``, ``DATA_DO_PAGAMENTO``, ``EMISSOR``, ``ATIVO``,
        ``EVENTO``, ``TIPO``, ``TAXA_PERCENTUAL``, ``LIQUIDACAO``), dates as ``date``, the rate
        as ``Decimal``, then the provenance columns.

    Raises
    ------
    ValueError
        When the export has no header row, ends mid-line, or a date or rate column holds text
        of another shape. A refused export is deleted from the cache first, so a retry downloads
        it again. A header-only export returns an empty typed frame.
    ContractError
        When the header does not match the pinned contract; the export is evicted the same way.

    Notes
    -----
    Every data line ends with one tab more than the header has columns, which would make pandas
    take the first column as the index; the trailing tab is dropped before the read. Cells are
    read without CSV quoting, so a stray ``"`` is literal text.
    """
    path_export = download_daily(
        URL_EVENTS_AGENDA,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key="snd-events-agenda",
        dt_reference=dt_reference or date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    df_typed = _parse_or_evict(path_export)
    return stamp_provenance(
        df_typed,
        str_url=URL_EVENTS_AGENDA,
        cls_contract=CONTRACT_EVENTS_AGENDA,
        str_content_hash=hash_artifact(path_export),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
