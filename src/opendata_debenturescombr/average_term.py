"""SND average term: per-asset term to maturity and to renegotiation, in years.

The *Sistema Nacional de Debêntures* serves the *Prazo Médio* report (``prazo-medio_e.asp``)
as one tab-separated latin-1 export, regenerated on every request, so the reader caches one
download per reference day and filter set. The two headline averages in the export's preamble
are derivable from the rows and are dropped with it.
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
    resolve_cache_dir,
)
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.provenance import (
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.tabular_reader import read_table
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
    dt_registration_start: date | None,
    dt_registration_end: date | None,
) -> str:
    """Build the export URL with the same empty parameter set the report's own link carries."""
    str_query = urlencode(
        {
            "Ativo": "",
            "Emissor": "",
            "dataCVM": "e",
            "dt_ini": _format_day(dt_registration_start),
            "dt_fim": _format_day(dt_registration_end),
            "anoini": "",
            "anofim": "",
            "ComRepactuacao": "",
            "Op_exc": _DICT_EXCLUDED[bool_excluded],
        }
    )
    return f"{URL_AVERAGE_TERM}?{str_query}"


@type_checker
def read_average_term(
    *,
    bool_excluded: bool | None = None,
    dt_registration_start: date | None = None,
    dt_registration_end: date | None = None,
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
    dt_registration_start : datetime.date, optional
        First CVM registration day to include.
    dt_registration_end : datetime.date, optional
        Last CVM registration day to include.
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
        ``date`` (``Indeterminada``, a perpetual debenture's maturity, is missing), terms in years
        as ``Decimal``, then the provenance columns.

    Raises
    ------
    ValueError
        When the export has no header row or a typed column holds text of another shape.
    """
    str_url = _build_url(
        bool_excluded=bool_excluded,
        dt_registration_start=dt_registration_start,
        dt_registration_end=dt_registration_end,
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
    bytes_export = path_export.read_bytes()
    bytes_body = strip_preamble(bytes_export, str_first_label=STR_FIRST_LABEL_AVERAGE_TERM)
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
    return stamp_provenance(
        normalise_average_term(df_raw),
        str_url=str_url,
        cls_contract=CONTRACT_AVERAGE_TERM,
        str_content_hash=hashlib.sha256(bytes_export).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
