"""SND historical unit prices (PU histórico): one row per debenture and day.

The *Sistema Nacional de Debêntures* publishes the unit price of every debenture over a date
range (``puhistorico_e.asp``) as a tab-separated latin-1 export. A published day never changes,
so the reader caches one download per range and run day; a range that reaches today or a day
not yet published keeps its first answer for the run day (``bool_use_cache=False`` refreshes).

``PRECO_UNITARIO`` is nominal value plus interest as the source publishes it: ``PREMIO`` is
reported beside it and is not included in the unit price (measured 2026-12-22, CCLS11).

The source writes the closing legend after every non-empty export and nothing after a period
without prices, so data rows without the legend mean a cut-off download.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_HISTORICAL_PRICES,
    STR_FIRST_LABEL_HISTORICAL_PRICES,
)
from opendata_debenturescombr._internal.utils.daily_cache import (
    download_daily,
    resolve_cache_dir,
)
from opendata_debenturescombr._internal.utils.historical_prices_frame import (
    normalise_historical_prices,
)
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.provenance import (
    hash_artifact,
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.snd_export import (
    STR_SND_ENCODING,
    strip_footer,
    strip_preamble,
)
from opendata_debenturescombr._internal.utils.tabular_reader import ContractError, read_table
from opendata_debenturescombr._internal.utils.typing import type_checker


_STR_FOOTER_LABEL = "Valores expressos"

URL_HISTORICAL_PRICES = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
    "puhistorico_e.asp?op_exc=Nada&ativo=&dt_ini={dt_start:%d/%m/%Y}&dt_fim={dt_end:%d/%m/%Y}"
)


@type_checker
def _is_truncated(bytes_body: bytes, *, bytes_data: bytes) -> bool:
    """Return whether rows follow the header but the closing legend is missing."""
    return bytes_data == bytes_body and len(bytes_body.strip().splitlines()) > 1


@type_checker
def _parse_export(path_export: Path) -> pd.DataFrame:
    """Read the cached export into the typed frame, without provenance columns."""
    bytes_body = strip_preamble(
        path_export.read_bytes(), str_first_label=STR_FIRST_LABEL_HISTORICAL_PRICES
    )
    bytes_data = strip_footer(bytes_body, str_footer_label=_STR_FOOTER_LABEL)
    if _is_truncated(bytes_body, bytes_data=bytes_data):
        raise ValueError("SND historical prices export without its closing legend: cut off")
    path_body = path_export.with_suffix(".body.csv")
    path_body.write_bytes(bytes_data)
    df_raw = read_table(
        path_body,
        str_sheet="",
        dict_dtypes=dict.fromkeys(CONTRACT_HISTORICAL_PRICES.tuple_required, "str"),
        cls_contract=CONTRACT_HISTORICAL_PRICES,
        str_csv_sep="\t",
        str_encoding=STR_SND_ENCODING,
    )
    return normalise_historical_prices(df_raw)


@type_checker
def _parse_or_evict(path_export: Path) -> pd.DataFrame:
    """Parse the cached export, deleting it from the cache when the source refuses parsing."""
    try:
        return _parse_export(path_export)
    except (ValueError, ContractError):
        path_export.unlink(missing_ok=True)
        raise


@type_checker
def read_historical_prices(
    *,
    dt_start: date,
    dt_end: date,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND historical unit prices (PU histórico) between two dates.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/puhistorico_e.asp

    Parameters
    ----------
    dt_start : datetime.date
        First day of the range (inclusive).
    dt_end : datetime.date
        Last day of the range (inclusive); not before ``dt_start``.
    path_cache_dir : pathlib.Path, optional
        Directory for the cache; defaults to ``$XDG_CACHE_HOME/opendata-debenturescombr``.
    bool_use_cache : bool, optional
        ``False`` re-downloads even when this range was already fetched today, by default
        ``True``.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        One row per debenture and day, columns named after the source labels in UPPER_SNAKE
        (``DATA_DO_PU``, ``ATIVO``, ``VALOR_NOMINAL``, ``JUROS``, ``PREMIO``,
        ``PRECO_UNITARIO``, ``CRITERIO_DE_CALCULO``, ``SITUACAO``), the date as ``date``, the
        prices as ``Decimal``, then the provenance columns.

    Raises
    ------
    ValueError
        When ``dt_end`` precedes ``dt_start``, the export has no header row or lacks its closing
        legend after the data rows, or a typed column holds text of another shape. A refused
        export is deleted from the cache first, so a retry downloads it again. A period without
        prices (weekend, holiday, future) returns an empty typed frame.
    ContractError
        When the header does not match the pinned contract; the export is evicted the same way.
    """
    if dt_end < dt_start:
        raise ValueError(f"dt_end {dt_end} precedes dt_start {dt_start}")
    str_url = URL_HISTORICAL_PRICES.format(dt_start=dt_start, dt_end=dt_end)
    path_export = download_daily(
        str_url,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key=f"snd-historical-prices-{dt_start:%Y%m%d}-{dt_end:%Y%m%d}",
        dt_reference=date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    df_typed = _parse_or_evict(path_export)
    return stamp_provenance(
        df_typed,
        str_url=str_url,
        cls_contract=CONTRACT_HISTORICAL_PRICES,
        str_content_hash=hash_artifact(path_export),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
