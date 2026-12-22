"""SND primary offers: volume of debentures issued per period at debentures.com.br.

The *Sistema Nacional de Debêntures* publishes the debentures registered and issued between
two dates (``volumeporperiodo_e.asp``) as a tab-separated latin-1 export that opens with a
title and generation time and closes with a ``Volume Total:`` line. The export is regenerated
on every request, so the reader caches one download per date range per day.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_PRIMARY_OFFERS,
    STR_FIRST_LABEL_PRIMARY_OFFERS,
)
from opendata_debenturescombr._internal.utils.daily_cache import (
    download_daily,
    resolve_cache_dir,
)
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.primary_offers_frame import (
    normalise_primary_offers,
)
from opendata_debenturescombr._internal.utils.provenance import (
    hash_artifact,
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.tabular_reader import ContractError, read_table
from opendata_debenturescombr._internal.utils.typing import type_checker


URL_PRIMARY_OFFERS = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/volume/volumeporperiodo_e.asp"
    "?op_exc=False&emissao=0&dt_ini={dt_start}&dt_fim={dt_end}&ICVM=&moeda=1"
)
_STR_URL_DATE_FORMAT = "%d%%2F%m%%2F%Y"


@type_checker
def _parse_export(path_export: Path) -> pd.DataFrame:
    """Read the cached SND export into the typed frame, without provenance columns."""
    path_body = path_export.with_suffix(".body.csv")
    path_body.write_bytes(
        strip_preamble(path_export.read_bytes(), str_first_label=STR_FIRST_LABEL_PRIMARY_OFFERS)
    )
    df_raw = read_table(
        path_body,
        str_sheet="",
        dict_dtypes=dict.fromkeys(CONTRACT_PRIMARY_OFFERS.tuple_required, "str"),
        cls_contract=CONTRACT_PRIMARY_OFFERS,
        str_csv_sep="\t",
        str_encoding=STR_SND_ENCODING,
    )
    return normalise_primary_offers(df_raw)


@type_checker
def _parse_or_evict(path_export: Path) -> pd.DataFrame:
    """Parse the cached export, deleting it from the cache when the source refuses parsing."""
    try:
        return _parse_export(path_export)
    except (ValueError, ContractError):
        path_export.unlink(missing_ok=True)
        raise


@type_checker
def read_primary_offers(
    *,
    dt_start: date,
    dt_end: date,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND primary-offer volume issued between two dates.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/volume/volumeporperiodo_e.asp

    Parameters
    ----------
    dt_start : datetime.date
        First issue date of the period.
    dt_end : datetime.date
        Last issue date of the period.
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
        One row per debenture, columns named after the source labels in UPPER_SNAKE
        (``CODIGO_DO_ATIVO``, ``EMISSOR``, ``SITUACAO``, ``VOLUME_EM_MOEDA_DA_EPOCA``, ...),
        dates as ``date``, the volume as ``Decimal``, then the provenance columns.

    Raises
    ------
    ValueError
        When ``dt_start`` is after ``dt_end``, the export has no header row, or a typed column
        holds text of another shape. A refused export is deleted from the daily cache first,
        so a retry that day downloads it again instead of re-reading the bad file.
    """
    if dt_start > dt_end:
        raise ValueError(f"dt_start {dt_start} is after dt_end {dt_end}")
    str_url = URL_PRIMARY_OFFERS.format(
        dt_start=dt_start.strftime(_STR_URL_DATE_FORMAT),
        dt_end=dt_end.strftime(_STR_URL_DATE_FORMAT),
    )
    path_export = download_daily(
        str_url,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key=f"snd-primary-offers-{dt_start:%Y%m%d}-{dt_end:%Y%m%d}",
        dt_reference=dt_reference or date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    df_typed = _parse_or_evict(path_export)
    return stamp_provenance(
        df_typed,
        str_url=str_url,
        cls_contract=CONTRACT_PRIMARY_OFFERS,
        str_content_hash=hash_artifact(path_export),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
