"""SND stock to mature: per asset, the event, maturity and repricing dates and the stock.

The *Sistema Nacional de Debêntures* publishes the outstanding stock to mature
(``estoqueavencer_e.asp``) as one tab-separated latin-1 export, regenerated on every request;
the reader caches one download per reference day.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
import tempfile

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_STOCK_TO_MATURE,
    STR_FIRST_LABEL_STOCK_TO_MATURE,
)
from opendata_debenturescombr._internal.utils.daily_cache import (
    download_daily,
    resolve_cache_dir,
)
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.provenance import (
    hash_artifact,
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.stock_to_mature_frame import (
    drop_stock_date,
    normalise_stock_to_mature,
    require_total_line,
)
from opendata_debenturescombr._internal.utils.tabular_reader import ContractError, read_table
from opendata_debenturescombr._internal.utils.typing import type_checker


URL_STOCK_TO_MATURE = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/estoque/estoqueavencer_e.asp"
)


@type_checker
def _parse_export(path_export: Path) -> pd.DataFrame:
    """Read the cached export into the typed frame, without provenance columns."""
    bytes_body = strip_preamble(
        path_export.read_bytes(), str_first_label=STR_FIRST_LABEL_STOCK_TO_MATURE
    )
    require_total_line(bytes_body)
    with tempfile.TemporaryDirectory() as str_tmp:
        path_body = Path(str_tmp) / "body.csv"
        path_body.write_bytes(drop_stock_date(bytes_body))
        df_raw = read_table(
            path_body,
            str_sheet="",
            dict_dtypes=dict.fromkeys(CONTRACT_STOCK_TO_MATURE.tuple_required, "str"),
            cls_contract=CONTRACT_STOCK_TO_MATURE,
            str_csv_sep="\t",
            str_encoding=STR_SND_ENCODING,
        )
    return normalise_stock_to_mature(df_raw)


@type_checker
def _parse_or_evict(path_export: Path) -> pd.DataFrame:
    """Parse the cached export, deleting it from the cache when the source refuses parsing."""
    try:
        return _parse_export(path_export)
    except (ValueError, ContractError):
        path_export.unlink(missing_ok=True)
        raise


@type_checker
def read_stock_to_mature(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND outstanding stock to mature (estoque a vencer).

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/estoque/estoqueavencer_e.asp

    Parameters
    ----------
    dt_reference : datetime.date, optional
        The day keying the daily cache; defaults to today. It does not select data: the URL is
        constant and the export is always the current stock, so a past day still gets the
        current export, stored under that day's key.
    path_cache_dir : pathlib.Path, optional
        Directory for the daily cache; defaults to ``$XDG_CACHE_HOME/opendata-debenturescombr``.
    bool_use_cache : bool, optional
        ``False`` re-downloads even when the day's file is cached, by default ``True``.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        One row per outstanding asset (the whole stock, ``Período: Todos``), columns named
        after the source labels in UPPER_SNAKE (``DATA_DO_EVENTO``, ``ATIVO``, ``EMISSOR``,
        ``ESTOQUE_EM``, ...), dates as ``date``, ``VOLUME_EMITIDO`` and ``ESTOQUE_EM`` as
        ``Decimal``, then the provenance columns. The closing ``Total`` line of the export is
        dropped.

    Raises
    ------
    ValueError
        When the export has no header row, ends before its closing ``Total`` line (cut off),
        a row other than ``Total`` has no asset code, or a typed column holds text of another
        shape. A refused export is deleted from the cache first, so a retry downloads it again.
    ContractError
        When the header does not match the pinned contract; the export is evicted the same way.
    """
    path_export = download_daily(
        URL_STOCK_TO_MATURE,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key="snd-stock-to-mature",
        dt_reference=dt_reference or date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    df_typed = _parse_or_evict(path_export)
    return stamp_provenance(
        df_typed,
        str_url=URL_STOCK_TO_MATURE,
        cls_contract=CONTRACT_STOCK_TO_MATURE,
        str_content_hash=hash_artifact(path_export),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
