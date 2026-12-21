"""SND event unit prices: one row per event and asset (``pudeeventos_e.asp``).

The *Sistema Nacional de Debêntures* publishes the unit price (PU) of every financial event
as one tab-separated latin-1 export, regenerated on every request; the reader caches one
download per reference day.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
import tempfile

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_EVENT_UNIT_PRICES,
    STR_FIRST_LABEL_EVENT_UNIT_PRICES,
)
from opendata_debenturescombr._internal.utils.daily_cache import (
    download_daily,
    resolve_cache_dir,
)
from opendata_debenturescombr._internal.utils.event_unit_prices_frame import (
    drop_trailing_tab,
    normalise_event_unit_prices,
)
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.provenance import (
    hash_artifact,
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.tabular_reader import read_table
from opendata_debenturescombr._internal.utils.typing import type_checker


URL_EVENT_UNIT_PRICES = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/eventosfinanceiros/pudeeventos_e.asp"
)


@type_checker
def read_event_unit_prices(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND event unit prices (PU de Eventos).

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/eventosfinanceiros/pudeeventos_e.asp

    Parameters
    ----------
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
        One row per event and asset, columns named after the source labels in UPPER_SNAKE
        (``DATA``, ``ATIVO``, ``TIPO_DE_EVENTO``, ``PU_DE_EVENTO``, ``SITUACAO``,
        ``LIQUIDACAO``), ``DATA`` as ``date``, ``PU_DE_EVENTO`` as ``Decimal``, then the
        provenance columns.

    Raises
    ------
    ValueError
        When the export has no header row or the date or PU holds text of another shape.
    """
    path_export = download_daily(
        URL_EVENT_UNIT_PRICES,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key="snd-event-unit-prices",
        dt_reference=dt_reference or date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    bytes_body = drop_trailing_tab(
        strip_preamble(path_export.read_bytes(), str_first_label=STR_FIRST_LABEL_EVENT_UNIT_PRICES)
    )
    with tempfile.TemporaryDirectory() as str_tmp:
        path_body = Path(str_tmp) / "body.csv"
        path_body.write_bytes(bytes_body)
        df_raw = read_table(
            path_body,
            str_sheet="",
            dict_dtypes=dict.fromkeys(CONTRACT_EVENT_UNIT_PRICES.tuple_required, "str"),
            cls_contract=CONTRACT_EVENT_UNIT_PRICES,
            str_csv_sep="\t",
            str_encoding=STR_SND_ENCODING,
        )
    return stamp_provenance(
        normalise_event_unit_prices(df_raw),
        str_url=URL_EVENT_UNIT_PRICES,
        cls_contract=CONTRACT_EVENT_UNIT_PRICES,
        str_content_hash=hash_artifact(path_export),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
