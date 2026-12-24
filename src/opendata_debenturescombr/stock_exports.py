"""SND daily stock (market and treasury) exports, per period and per asset.

``estoqueporperiodo_e.asp`` gives the total stock per day; ``estoqueporativo_e.asp`` the daily
stock of one asset. Both are regenerated on every request and a past day never changes, so each
read caches one download per range (and asset) per reference day. ``dt_ini`` and ``dt_fim`` filter
the stock day (measured 2026-12-22), and every volume is in R$ mil.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from functools import partial
from pathlib import Path
import re
from urllib.parse import quote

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
    hash_artifact,
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.snd_export import strip_preamble
from opendata_debenturescombr._internal.utils.stock_exports_frame import (
    as_day,
    normalise_stock_by_asset,
    normalise_stock_by_period,
    require_days_within,
)
from opendata_debenturescombr._internal.utils.typing import type_checker


_URL_BASE = "https://www.debentures.com.br/exploreosnd/consultaadados/estoque/"
_FMT_DATE = "%d/%m/%Y"
_RE_ASSET_CODE: re.Pattern[str] = re.compile(r"[A-Za-z0-9]+(?: [A-Za-z0-9]+)*")


@type_checker
def _fetch(
    str_url: str,
    *,
    str_key: str,
    dt_reference: date | None,
    path_cache_dir: Path | None,
    bool_use_cache: bool,
    fn_download: DownloadFn,
) -> Path:
    """Download (or read from the daily cache) one export and return its cache path."""
    return download_daily(
        str_url,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key=str_key,
        dt_reference=dt_reference or date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )


@type_checker
def _complete_body(bytes_export: bytes) -> bytes:
    """Return the export from its header row on, refusing one cut off mid-line.

    The exports write no closing line, so a cut is detectable only as an unterminated last line.
    """
    bytes_body = strip_preamble(bytes_export, str_first_label=STR_FIRST_LABEL_STOCK)
    if not bytes_body.endswith(b"\n"):
        raise ValueError("SND stock export ends mid-line: cut off")
    return bytes_body


@type_checker
def _parse_period(bytes_export: bytes, *, dt_start: date, dt_end: date) -> pd.DataFrame:
    """Type a per-period export, without provenance columns, checking its days are in range."""
    df_period = normalise_stock_by_period(
        _complete_body(bytes_export), tuple_names=CONTRACT_STOCK_BY_PERIOD.tuple_required
    )
    return require_days_within(df_period, dt_start=dt_start, dt_end=dt_end)


@type_checker
def _parse_asset(
    bytes_export: bytes, *, str_asset: str, dt_start: date, dt_end: date
) -> pd.DataFrame:
    """Type a per-asset export of ``str_asset``, without provenance columns, checking its range."""
    df_asset = normalise_stock_by_asset(
        bytes_export,
        bytes_body=_complete_body(bytes_export),
        str_asset=str_asset,
        tuple_names=CONTRACT_STOCK_BY_ASSET.tuple_required,
    )
    return require_days_within(df_asset, dt_start=dt_start, dt_end=dt_end)


@type_checker
def _parse_or_evict(
    *, path_export: Path, fn_parse: Callable[[bytes], pd.DataFrame]
) -> pd.DataFrame:
    """Parse the cached export, deleting it from the cache when the source refuses parsing."""
    try:
        return fn_parse(path_export.read_bytes())
    except ValueError:
        path_export.unlink(missing_ok=True)
        raise


@type_checker
def _require_range(*, dt_start: date, dt_end: date) -> None:
    """Refuse a reversed range, which the source answers with a redirect, not an export.

    Both bounds are compared as calendar days, so a ``date`` and a ``datetime`` can be mixed
    and a same-day ``datetime`` pair is never reversed.
    """
    if as_day(dt_end) < as_day(dt_start):
        raise ValueError(f"dt_end {dt_end} precedes dt_start {dt_start}")


@type_checker
def _require_asset_code(str_asset: str) -> None:
    """Refuse a code that could escape the cache directory through the cache key.

    A code is alphanumeric words joined by single spaces: the register holds one such code
    (``SNB 11``, measured 2026-12-23 over the public and private registers), and the source
    serves it when the space is URL-encoded.
    """
    if not _RE_ASSET_CODE.fullmatch(str_asset):
        raise ValueError(f"not a plain SND asset code: {str_asset!r}")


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
        First stock day of the range.
    dt_end : datetime.date
        Last stock day of the range.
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
        One row per business day with ``DATA`` (``date``), ``MOEDA`` (text), ``MERCADO``,
        ``TESOURARIA`` and ``TOTAL`` (``Decimal``, in R$ mil: the total stock of 2026-12-21 is
        1.550.236.595,00, about R$ 1,55 trillion), then the provenance columns.

    Raises
    ------
    ValueError
        When ``dt_end`` precedes ``dt_start``, the export has no header row, ends mid-line, the
        header changed, a row has the wrong width, a cell is malformed or a day falls outside
        the range. A refused export is deleted from the cache first, so a retry downloads it
        again. An export cut exactly at a line boundary is not caught here; the default
        download's Content-Length check refuses it as ``OSError`` before it is cached, and an
        injected ``fn_download`` that skips that check has no such guarantee.
    RuntimeError
        When the range holds no stock day (a weekend, a future date): the source redirects to
        an error page instead of answering an empty export.
    """
    _require_range(dt_start=dt_start, dt_end=dt_end)
    str_url = (
        f"{_URL_BASE}estoqueporperiodo_e.asp?moeda=1"
        f"&dt_ini={dt_start:{_FMT_DATE}}&dt_fim={dt_end:{_FMT_DATE}}"
    )
    path_export = _fetch(
        str_url,
        str_key=f"snd-stock-period-{dt_start:%Y%m%d}-{dt_end:%Y%m%d}",
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    return stamp_provenance(
        _parse_or_evict(
            path_export=path_export,
            fn_parse=partial(_parse_period, dt_start=dt_start, dt_end=dt_end),
        ),
        str_url=str_url,
        cls_contract=CONTRACT_STOCK_BY_PERIOD,
        str_content_hash=hash_artifact(path_export),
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
        asset per call and an empty code returns nothing. The source reads it case-insensitively
        and answers with the upper-case code, so the cache key upper-cases it too.
    dt_start : datetime.date
        First stock day of the range.
    dt_end : datetime.date
        Last stock day of the range.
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
        (``Decimal``, volumes in R$ mil) columns, then the provenance columns.

    Raises
    ------
    ValueError
        When ``str_asset`` is not a plain SND code (alphanumeric words joined by single spaces),
        ``dt_end`` precedes ``dt_start``, the export has no header row, ends mid-line, the
        preamble names another asset or has a blank ``Situação:``, the header changed, a row
        has the wrong width, a cell is malformed or a day falls outside the range. A refused
        export is deleted from the cache first, so a retry downloads it again. An export cut
        exactly at a line boundary is not caught here; the default download's Content-Length
        check refuses it as ``OSError``, and an injected ``fn_download`` that skips
        that check has no such guarantee.
    OSError
        When the source answers an empty body, which it does for an unknown asset and for a
        range without a stock day of the asset.
    """
    _require_asset_code(str_asset)
    str_asset = str_asset.upper()
    _require_range(dt_start=dt_start, dt_end=dt_end)
    str_url = (
        f"{_URL_BASE}estoqueporativo_e.asp?dt_ini={dt_start:{_FMT_DATE}}"
        f"&dt_fim={dt_end:{_FMT_DATE}}&ativo={quote(str_asset)}&moeda=1&Op_exc=False&cab="
    )
    path_export = _fetch(
        str_url,
        str_key=f"snd-stock-asset-{str_asset.replace(' ', '_')}-{dt_start:%Y%m%d}-{dt_end:%Y%m%d}",
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    return stamp_provenance(
        _parse_or_evict(
            path_export=path_export,
            fn_parse=partial(_parse_asset, str_asset=str_asset, dt_start=dt_start, dt_end=dt_end),
        ),
        str_url=str_url,
        cls_contract=CONTRACT_STOCK_BY_ASSET,
        str_content_hash=hash_artifact(path_export),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
