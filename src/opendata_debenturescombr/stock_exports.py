"""SND daily stock (market and treasury) exports, per period and per asset.

``estoqueporperiodo_e.asp`` gives the total stock per day; ``estoqueporativo_e.asp`` the daily
stock of one asset. Both are regenerated on every request and a past day never changes, so each
read caches one download per range (and asset) per reference day.
"""

from __future__ import annotations

from datetime import date
import hashlib
from pathlib import Path
import re

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_STOCK_BY_ASSET,
    CONTRACT_STOCK_BY_PERIOD,
    STR_FIRST_LABEL_STOCK,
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
from opendata_debenturescombr._internal.utils.snd_export import strip_preamble
from opendata_debenturescombr._internal.utils.stock_exports_frame import (
    normalise_stock_by_asset,
    normalise_stock_by_period,
)
from opendata_debenturescombr._internal.utils.typing import type_checker


_URL_BASE = "https://www.debentures.com.br/exploreosnd/consultaadados/estoque/"
_FMT_DATE = "%d/%m/%Y"
_RE_ASSET_CODE: re.Pattern[str] = re.compile(r"[A-Za-z0-9]+")


@type_checker
def _fetch(
    str_url: str,
    *,
    str_key: str,
    dt_reference: date | None,
    path_cache_dir: Path | None,
    bool_use_cache: bool,
    fn_download: DownloadFn,
) -> bytes:
    """Download (or read from the daily cache) one export and return its bytes."""
    path_export = download_daily(
        str_url,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key=str_key,
        dt_reference=dt_reference or date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    return path_export.read_bytes()


@type_checker
def read_stock_by_period(
    *,
    dt_start: date,
    dt_end: date,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND total market stock per day, in the currency of the day.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/estoque/estoqueporperiodo_e.asp

    Parameters
    ----------
    dt_start : datetime.date
        First day of the range.
    dt_end : datetime.date
        Last day of the range.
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
        One row per day with ``DATA`` (``date``), ``MOEDA`` (text), ``MERCADO``,
        ``TESOURARIA`` and ``TOTAL`` (``Decimal``), then the provenance columns.

    Raises
    ------
    ValueError
        When the export has no header row, the header changed or a cell is malformed.
    """
    str_url = (
        f"{_URL_BASE}estoqueporperiodo_e.asp?moeda=1"
        f"&dt_ini={dt_start:{_FMT_DATE}}&dt_fim={dt_end:{_FMT_DATE}}"
    )
    bytes_export = _fetch(
        str_url,
        str_key=f"snd-stock-period-{dt_start:%Y%m%d}-{dt_end:%Y%m%d}",
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    bytes_body = strip_preamble(bytes_export, str_first_label=STR_FIRST_LABEL_STOCK)
    return stamp_provenance(
        normalise_stock_by_period(bytes_body, tuple_names=CONTRACT_STOCK_BY_PERIOD.tuple_required),
        str_url=str_url,
        cls_contract=CONTRACT_STOCK_BY_PERIOD,
        str_content_hash=hashlib.sha256(bytes_export).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )


@type_checker
def read_stock_by_asset(
    str_asset: str,
    *,
    dt_start: date,
    dt_end: date,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND daily stock (quantity and volume) of one asset.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/estoque/estoqueporativo_e.asp

    Parameters
    ----------
    str_asset : str
        The asset code (``CODIGO_DO_ATIVO`` of ``read_characteristics``); the source serves one
        asset per call and an empty code returns nothing.
    dt_start : datetime.date
        First day of the range.
    dt_end : datetime.date
        Last day of the range.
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
        One row per day with ``ATIVO`` and ``SITUACAO`` (text), ``DATA`` (``date``), then the
        ``MERCADO_``, ``TESOURARIA_`` and ``TOTAL_`` ``QUANTIDADE`` and ``VOLUME_R_MIL``
        (``Decimal``) columns, then the provenance columns.

    Raises
    ------
    ValueError
        When ``str_asset`` is not a plain alphanumeric SND code, the export is empty (unknown
        asset), the header changed or a cell is malformed.
    """
    if not _RE_ASSET_CODE.fullmatch(str_asset):
        raise ValueError(f"not a plain SND asset code: {str_asset!r}")
    str_url = (
        f"{_URL_BASE}estoqueporativo_e.asp?dt_ini={dt_start:{_FMT_DATE}}"
        f"&dt_fim={dt_end:{_FMT_DATE}}&ativo={str_asset}&moeda=1&Op_exc=False&cab="
    )
    bytes_export = _fetch(
        str_url,
        str_key=f"snd-stock-asset-{str_asset}-{dt_start:%Y%m%d}-{dt_end:%Y%m%d}",
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    bytes_body = strip_preamble(bytes_export, str_first_label=STR_FIRST_LABEL_STOCK)
    return stamp_provenance(
        normalise_stock_by_asset(
            bytes_export, bytes_body=bytes_body, tuple_names=CONTRACT_STOCK_BY_ASSET.tuple_required
        ),
        str_url=str_url,
        cls_contract=CONTRACT_STOCK_BY_ASSET,
        str_content_hash=hashlib.sha256(bytes_export).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
