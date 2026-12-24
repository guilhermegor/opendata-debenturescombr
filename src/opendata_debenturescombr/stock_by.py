"""SND daily stock by cut: the six ``Estoque por`` pages of debentures.com.br.

Each cut (``Classe``, ``Forma``, ``Garantia``, ``Indexadores``, ``InstrucaoNormativa``,
``Tipo``) is the same query on ``estoquepor_r.asp`` with no selection (``opcao=100``): the
stock in R$ per day and category, split into market and treasury. The reader parses the HTML
result; the tab export ``estoquepor_re.asp`` is not used (see the contract). The figures exist
nowhere else: neither the register nor the stock-to-mature export carries a daily stock by
category.
"""

from __future__ import annotations

from datetime import date
import hashlib
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_STOCK_BY,
    DICT_STOCK_BY_FIRST_LABELS,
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
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING
from opendata_debenturescombr._internal.utils.stock_by_frame import (
    check_stock_scope,
    parse_stock_by,
)
from opendata_debenturescombr._internal.utils.tabular_reader import ContractError
from opendata_debenturescombr._internal.utils.typing import type_checker


URL_STOCK_BY = "https://www.debentures.com.br/exploreosnd/consultaadados/estoque/estoquepor_r.asp"


@type_checker
def _build_url(str_kind: str, *, dt_start: date, dt_end: date) -> str:
    """Return the query URL of one cut (``moeda=1`` is R$, ``opcao=100`` is no selection)."""
    str_query = urlencode(
        {
            "op_Rel": str_kind,
            "op_exc": "False",
            "opcao": "100",
            "dt_ini": f"{dt_start:%d/%m/%Y}",
            "dt_fim": f"{dt_end:%d/%m/%Y}",
            "moeda": "1",
        },
        safe="/",
    )
    return f"{URL_STOCK_BY}?{str_query}"


@type_checker
def _require_kind(str_kind: str) -> None:
    """Refuse a cut the source does not have, before any download."""
    if str_kind not in DICT_STOCK_BY_FIRST_LABELS:
        raise ValueError(
            f"unknown stock-by cut {str_kind!r}; expected {list(DICT_STOCK_BY_FIRST_LABELS)}"
        )


@type_checker
def _require_range(*, dt_start: date, dt_end: date) -> None:
    """Refuse a reversed range, before any download."""
    if dt_end < dt_start:
        raise ValueError(f"dt_end {dt_end} precedes dt_start {dt_start}")


@type_checker
def _parse_or_evict(
    path_page: Path, *, str_first_label: str, dt_start: date, dt_end: date
) -> tuple[pd.DataFrame, bytes]:
    """Parse the cached page, deleting it from the cache when the source refuses parsing."""
    bytes_page = path_page.read_bytes()
    try:
        str_html = bytes_page.decode(STR_SND_ENCODING)
        df_stock = parse_stock_by(str_html, str_first_label=str_first_label)
        check_stock_scope(str_html, dt_start=dt_start, dt_end=dt_end)
    except (ValueError, ContractError):
        path_page.unlink(missing_ok=True)
        raise
    return df_stock, bytes_page


@type_checker
def _as_date(dt_value: date) -> date:
    """Return a plain ``date``, so a ``datetime`` or ``pd.Timestamp`` compares with parsed days."""
    return date(dt_value.year, dt_value.month, dt_value.day)


@type_checker
def _evict_unsettled(
    path_page: Path, *, df_stock: pd.DataFrame, dt_end: date, dt_day: date
) -> None:
    """Delete an answer without ``dt_end`` when the range reaches the reference day.

    A day not yet published answers ``Não existe resposta`` (or a range without that day) now
    and has stock later; caching that answer under the reference day would hide the stock for
    the rest of the day. A weekend ``dt_end`` is downloaded again each time, which is cheap.
    """
    if dt_end >= dt_day and dt_end not in set(df_stock["DATA_DO_ESTOQUE"]):
        path_page.unlink(missing_ok=True)


@type_checker
def read_stock_by(
    str_kind: str,
    *,
    dt_start: date,
    dt_end: date,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read one ``Estoque por`` cut of the SND: daily stock in R$ by category.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/estoque/estoquepor_f.asp

    Parameters
    ----------
    str_kind : str
        The cut, as the source names it: ``"Classe"``, ``"Forma"``, ``"Garantia"``,
        ``"Indexadores"``, ``"InstrucaoNormativa"`` or ``"Tipo"``.
    dt_start : datetime.date
        First stock day of the range.
    dt_end : datetime.date
        Last stock day of the range. No fixed range limit was observed: the source redirects (302)
        to ``msgerro=Arithmetic overflow error`` for some days, apparently when the figures it
        sums overflow, whatever the number of days (measured 24/12/2026 on ``Classe``: 06/10 to
        24/12 answers, 24/09 to 24/10 redirects, and so do the single days 01/10 and 05/10). The
        download refuses a redirect. Narrowing the range helps isolate the offending day, but a
        day that redirects alone cannot be read for that cut through this reader.
    dt_reference : datetime.date, optional
        The day keying the daily cache; defaults to today. An answer without ``dt_end``
        among its days is not kept in the cache while ``dt_end`` reaches this day, since the
        day may not be published yet.
    path_cache_dir : pathlib.Path, optional
        Directory for the daily cache; defaults to ``$XDG_CACHE_HOME/opendata-debenturescombr``.
    bool_use_cache : bool, optional
        ``False`` re-downloads even when the day's file is cached, by default ``True``.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        One row per stock day and category: ``DATA_DO_ESTOQUE`` as ``date``, ``MOEDA``, the
        cut's column named after the source label (``CLASSE``, ``FORMA``, ``GARANTIA_ESPECIE``,
        ``TIPO_DE_REMUNERACAO``, ``INSTRUCAO_NORMATIVA`` or ``TIPO_DE_CORRECAO``), ``MERCADO``,
        ``TESOURARIA`` and ``TOTAL`` as ``Decimal``, then the provenance columns. Days without
        stock are absent; an empty range returns an empty frame.

    Raises
    ------
    ValueError
        When ``str_kind`` is not one of the six cuts, ``dt_end`` precedes ``dt_start``, or the
        page does not parse: a changed header, a row that is not four cells wide, a day whose
        categories do not add up to its ``Total do dia``, or an unparsed ``Data do Estoque``
        block, no results footer after the last stock day (a cut-off page), a day printed twice,
        a day with categories but not exactly one ``Total do dia`` (or the reverse), a returned
        ``DATA_DO_ESTOQUE`` outside ``[dt_start, dt_end]`` or a currency other than R$ (header-only
        days included). A refused page is deleted from the
        cache first, so a retry downloads it again.
    """
    _require_kind(str_kind)
    dt_start, dt_end = _as_date(dt_start), _as_date(dt_end)
    _require_range(dt_start=dt_start, dt_end=dt_end)
    dt_day = dt_reference or date.today()
    str_url = _build_url(str_kind, dt_start=dt_start, dt_end=dt_end)
    path_page = download_daily(
        str_url,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key=f"snd-stock-by-{str_kind.lower()}-{dt_start:%Y%m%d}-{dt_end:%Y%m%d}",
        dt_reference=dt_day,
        str_suffix=".html",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    df_stock, bytes_page = _parse_or_evict(
        path_page,
        str_first_label=DICT_STOCK_BY_FIRST_LABELS[str_kind],
        dt_start=dt_start,
        dt_end=dt_end,
    )
    _evict_unsettled(path_page, df_stock=df_stock, dt_end=dt_end, dt_day=dt_day)
    return stamp_provenance(
        df_stock,
        str_url=str_url,
        cls_contract=CONTRACT_STOCK_BY,
        str_content_hash=hashlib.sha256(bytes_page).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
