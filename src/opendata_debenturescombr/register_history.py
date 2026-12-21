"""SND per-asset history cuts: defaults, renegotiations and the daily journal.

``Inadimplências`` and ``Repactuações`` exist only as HTML result tables (their ``_e.asp``
export answers 404); ``Diário`` is a text export, one asset per call. The pages are served to a
plain GET with ``dd/mm/yyyy`` dates. A page that answers "Não existe resposta" is an empty
frame.

Known limit: the ``Repactuações`` page also takes an ``evento`` filter (``AGD``/``AGE``/``RCA``),
but no combination that works was found (an empty asset returns no rows and a missing date range
is refused), so it is not exposed; filter ``DELIBERACAO`` on the returned frame instead.
"""

from __future__ import annotations

from datetime import date
import hashlib
from pathlib import Path
import re
import tempfile
from urllib.parse import urlencode

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_DAILY_JOURNAL,
    CONTRACT_DEFAULTS,
    CONTRACT_RENEGOTIATIONS,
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
from opendata_debenturescombr._internal.utils.register_history_frame import (
    parse_daily_journal,
    parse_defaults,
    parse_renegotiations,
)
from opendata_debenturescombr._internal.utils.tabular_reader import FileContract  # noqa: TID251
from opendata_debenturescombr._internal.utils.typing import type_checker


URL_DEFAULTS = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
    "inadimplencias_r.asp"
)
URL_RENEGOTIATIONS = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
    "repactuacoes_r.asp"
)
URL_DAILY_JOURNAL = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/diario_e.asp"
)
_STR_DATE_FORMAT = "%d/%m/%Y"
_RE_ASSET_CODE: re.Pattern[str] = re.compile(r"[A-Za-z0-9]+")


@type_checker
def _check_asset_code(str_asset_code: str, *, bool_allow_empty: bool) -> None:
    """Raise unless the code is a plain SND code (or empty, where empty means all assets).

    The code reaches the URL query and the cache file name, so anything else (``../../x``)
    could write outside the cache directory.

    Raises
    ------
    ValueError
        When the value is not alphanumeric.
    """
    if not (_RE_ASSET_CODE.fullmatch(str_asset_code) or (bool_allow_empty and not str_asset_code)):
        raise ValueError(f"invalid asset code: {str_asset_code!r}")


@type_checker
def _stamp(
    df_frame: pd.DataFrame, *, str_url: str, cls_contract: FileContract, bytes_body: bytes
) -> pd.DataFrame:
    """Append the provenance columns for one response."""
    return stamp_provenance(
        df_frame,
        str_url=str_url,
        cls_contract=cls_contract,
        str_content_hash=hashlib.sha256(bytes_body).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )


@type_checker
def _read_page(
    str_url: str,
    *,
    str_key: str,
    dt_reference: date | None,
    path_cache_dir: Path | None,
    bool_use_cache: bool,
    fn_download: DownloadFn,
) -> bytes:
    """Fetch one result page through the daily cache and return its bytes."""
    return download_daily(
        str_url,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key=str_key,
        dt_reference=dt_reference or date.today(),
        str_suffix=".html",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    ).read_bytes()


@type_checker
def _history_url(
    str_base: str, *, dt_start: date, dt_end: date, str_asset_code: str, str_op_exc: str
) -> str:
    """Build the query URL of a history page (dates ``dd/mm/yyyy``, slashes kept)."""
    _check_asset_code(str_asset_code, bool_allow_empty=True)
    str_query = urlencode(
        {
            "op_exc": str_op_exc,
            "emissor": "",
            "ativo": str_asset_code,
            "dt_ini": dt_start.strftime(_STR_DATE_FORMAT),
            "dt_fim": dt_end.strftime(_STR_DATE_FORMAT),
        },
        safe="/",
    )
    return f"{str_base}?{str_query}"


@type_checker
def read_defaults(
    *,
    dt_start: date,
    dt_end: date,
    str_asset_code: str = "",
    bool_include_excluded: bool = True,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND defaults history (``Inadimplências``) for a date range.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/inadimplencias_r.asp

    The page lists a date, then every asset that defaulted on it; the date is carried to each
    asset row. Most of the history sits in assets no longer registered, so excluded assets are
    included by default.

    Parameters
    ----------
    dt_start : datetime.date
        First day of the range.
    dt_end : datetime.date
        Last day of the range.
    str_asset_code : str, optional
        Restrict to one asset code; empty for all, by default ``""``.
    bool_include_excluded : bool, optional
        Include assets already excluded from the register, by default ``True``.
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
        ``INFERIDO_DATA`` (``date``), ``ATIVO`` (``EMITTER - CODE``), ``MOTIVO`` and
        ``INFERIDO_CODIGO_DO_ATIVO``, then the provenance columns; empty when the source
        answers "Não existe resposta".

    Raises
    ------
    ValueError
        When ``str_asset_code`` is not alphanumeric or the page layout differs from the
        pinned contract.
    """
    str_url = _history_url(
        URL_DEFAULTS,
        dt_start=dt_start,
        dt_end=dt_end,
        str_asset_code=str_asset_code,
        str_op_exc=str(bool_include_excluded),
    )
    bytes_page = _read_page(
        str_url,
        str_key=f"snd-defaults-{dt_start:%Y%m%d}-{dt_end:%Y%m%d}-{str_asset_code}-{bool_include_excluded}",
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    return _stamp(
        parse_defaults(bytes_page, cls_contract=CONTRACT_DEFAULTS),
        str_url=str_url,
        cls_contract=CONTRACT_DEFAULTS,
        bytes_body=bytes_page,
    )


@type_checker
def read_renegotiations(
    *,
    dt_start: date,
    dt_end: date,
    str_asset_code: str = "",
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND renegotiations history (``Repactuações``) for a date range.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/repactuacoes_r.asp

    Registered and excluded assets are both read. The page's ``evento`` filter is not exposed
    (no working combination was found); filter ``DELIBERACAO`` on the result instead.

    Parameters
    ----------
    dt_start : datetime.date
        First day of the range.
    dt_end : datetime.date
        Last day of the range.
    str_asset_code : str, optional
        Restrict to one asset code; empty for all, by default ``""``.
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
        ``DATA_DE_REPACTUACAO`` (``date``), ``ATIVO`` (``EMITTER - CODE``), ``DELIBERACAO``
        (text such as ``RCA - 13/01/2000``) and ``INFERIDO_CODIGO_DO_ATIVO``, then the
        provenance columns; empty when the source answers "Não existe resposta".

    Raises
    ------
    ValueError
        When ``str_asset_code`` is not alphanumeric or the page layout differs from the
        pinned contract.
    """
    str_url = _history_url(
        URL_RENEGOTIATIONS,
        dt_start=dt_start,
        dt_end=dt_end,
        str_asset_code=str_asset_code,
        str_op_exc="Nada",
    )
    bytes_page = _read_page(
        str_url,
        str_key=f"snd-renegotiations-{dt_start:%Y%m%d}-{dt_end:%Y%m%d}-{str_asset_code}",
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    return _stamp(
        parse_renegotiations(bytes_page, cls_contract=CONTRACT_RENEGOTIATIONS),
        str_url=str_url,
        cls_contract=CONTRACT_RENEGOTIATIONS,
        bytes_body=bytes_page,
    )


@type_checker
def read_daily_journal(
    str_asset_code: str, *, fn_download: DownloadFn = download_file
) -> pd.DataFrame:
    """Read the SND daily journal (``Diário``) of one asset.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/diario_e.asp

    Most assets have no journal and the source answers with an empty body, which is an empty
    frame. That empty body is why this read bypasses the daily cache (it refuses empty files).

    Parameters
    ----------
    str_asset_code : str
        The asset code, e.g. ``"SBSP13"``.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        One row per journal entry: ``ATIVO``, ``SERIE``, ``SITUACAO``, ``CRITERIO_DE_CALCULO``,
        ``DATA`` (``date``) and ``TEXTO`` (free text), then the provenance columns; empty when
        the asset has no journal.

    Raises
    ------
    ValueError
        When ``str_asset_code`` is empty or not alphanumeric, or the export layout differs
        from the pinned contract.
    """
    _check_asset_code(str_asset_code, bool_allow_empty=False)
    str_query = urlencode({"op_exc": "", "emissor": "", "ativo": str_asset_code})
    str_url = f"{URL_DAILY_JOURNAL}?{str_query}"
    with tempfile.TemporaryDirectory() as str_tmp:
        path_export = fn_download(str_url=str_url, path_dest=Path(str_tmp) / "diario.txt")
        bytes_export = path_export.read_bytes()
    return _stamp(
        parse_daily_journal(bytes_export, cls_contract=CONTRACT_DAILY_JOURNAL),
        str_url=str_url,
        cls_contract=CONTRACT_DAILY_JOURNAL,
        bytes_body=bytes_export,
    )
