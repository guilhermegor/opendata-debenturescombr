"""SND secondary-market trading prices: one row per traded debenture and day.

The *Sistema Nacional de Debêntures* serves the prices of a date range
(``precosdenegociacao_e.asp``) as one tab-separated latin-1 export. The two stpstone seeds
(exchange and OTC) read this very endpoint and differ only in the footer they skip, which the
live export no longer carries, so this is a single reader. The endpoint expects ``yyyymmdd``
dates; ``dd/mm/yyyy`` answers HTTP 500.
"""

from __future__ import annotations

from datetime import date
import hashlib
from pathlib import Path
import tempfile

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_SECONDARY_MARKET,
    STR_FIRST_LABEL_SECONDARY_MARKET,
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
from opendata_debenturescombr._internal.utils.secondary_market_frame import (
    normalise_secondary_market,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.tabular_reader import read_table
from opendata_debenturescombr._internal.utils.typing import type_checker


URL_SECONDARY_MARKET = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/mercadosecundario/"
    "precosdenegociacao_e.asp?op_exc=Nada&emissor=&isin=&ativo="
    "&dt_ini={dt_start}&dt_fim={dt_end}"
)


@type_checker
def read_secondary_market(
    *,
    dt_start: date,
    dt_end: date,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND secondary-market trading prices of a date range.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/mercadosecundario/precosdenegociacao_e.asp

    Parameters
    ----------
    dt_start : datetime.date
        First trading day of the range (inclusive).
    dt_end : datetime.date
        Last trading day of the range (inclusive).
    path_cache_dir : pathlib.Path, optional
        Directory for the daily cache; defaults to ``$XDG_CACHE_HOME/opendata-debenturescombr``.
    bool_use_cache : bool, optional
        ``False`` re-downloads even when today's file for the range is cached, by default
        ``True``.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        One row per traded debenture and day, columns named after the source labels in
        UPPER_SNAKE (``DATA``, ``EMISSOR``, ``CODIGO_DO_ATIVO``, ``ISIN``, ``QUANTIDADE``,
        ``NUMERO_DE_NEGOCIOS``, ``PU_MINIMO``, ``PU_MEDIO``, ``PU_MAXIMO``, ``PU_DA_CURVA``),
        dates as ``date``, counts as ``Int64``, prices as ``Decimal``, then the provenance
        columns.

    Raises
    ------
    ValueError
        When ``dt_start`` is after ``dt_end``, the export has no header row, or a typed
        column holds text of another shape.
    """
    if dt_start > dt_end:
        raise ValueError(f"dt_start {dt_start} is after dt_end {dt_end}")
    str_url = URL_SECONDARY_MARKET.format(
        dt_start=dt_start.strftime("%Y%m%d"), dt_end=dt_end.strftime("%Y%m%d")
    )
    path_export = download_daily(
        str_url,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key=f"snd-secondary-market-{dt_start:%Y%m%d}-{dt_end:%Y%m%d}",
        dt_reference=date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    bytes_export = path_export.read_bytes()
    bytes_body = strip_preamble(bytes_export, str_first_label=STR_FIRST_LABEL_SECONDARY_MARKET)
    with tempfile.TemporaryDirectory() as str_tmp:
        path_body = Path(str_tmp) / "body.csv"
        path_body.write_bytes(bytes_body)
        df_raw = read_table(
            path_body,
            str_sheet="",
            dict_dtypes=dict.fromkeys(CONTRACT_SECONDARY_MARKET.tuple_required, "str"),
            cls_contract=CONTRACT_SECONDARY_MARKET,
            str_csv_sep="\t",
            str_encoding=STR_SND_ENCODING,
        )
    return stamp_provenance(
        normalise_secondary_market(df_raw),
        str_url=str_url,
        cls_contract=CONTRACT_SECONDARY_MARKET,
        str_content_hash=hashlib.sha256(bytes_export).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
