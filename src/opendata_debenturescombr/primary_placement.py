"""SND primary market: placement and commission, destination of placement, programs.

Three exports of ``consultaadados/mercadoprimario`` at debentures.com.br, each a tab-separated
latin-1 file with a title preamble, served whole (no parameters) and regenerated on every
request. The data changes at most daily, so each reader caches one download per reference day.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from functools import partial
import logging
from pathlib import Path
import tempfile
from typing import Protocol, runtime_checkable

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_DISTRIBUTION_PROGRAMS,
    CONTRACT_PLACEMENT_COMMISSION,
    CONTRACT_PLACEMENT_DESTINATION,
    STR_FIRST_LABEL_COMMISSION,
    STR_FIRST_LABEL_DESTINATION,
    STR_FIRST_LABEL_PROGRAMS,
)
from opendata_debenturescombr._internal.utils.daily_cache import (
    download_daily,
    resolve_cache_dir,
)
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.primary_placement_frame import (
    merge_destination_header,
    normalise_commission,
    normalise_destination,
    normalise_programs,
)
from opendata_debenturescombr._internal.utils.provenance import (
    hash_artifact,
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.retry import LogEmitter
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.tabular_reader import (
    ContractError,
    FileContract,  # noqa: TID251
    read_table,
)
from opendata_debenturescombr._internal.utils.typing import type_checker


_URL_BASE = "https://www.debentures.com.br/exploreosnd/consultaadados/mercadoprimario/"
URL_PLACEMENT_COMMISSION = _URL_BASE + "Colocacao-comissao_e.asp"
URL_PLACEMENT_DESTINATION = _URL_BASE + "destinodecolocacao_e.asp"
URL_DISTRIBUTION_PROGRAMS = _URL_BASE + "programa_distribuicao_e.asp"


@runtime_checkable
class _Normaliser(Protocol):
    """The typing step of one export, writing its padding-row warning to ``cls_logger``."""

    def __call__(
        self, df_raw: pd.DataFrame, *, cls_logger: LogEmitter, str_export: str
    ) -> pd.DataFrame:
        """Return the typed frame."""


@type_checker
def _as_emitter(cls_logger: LogEmitter | logging.Logger | None) -> LogEmitter:
    """Return ``cls_logger`` as an emitter, wrapping a stdlib logger (``None`` -> the default)."""
    if isinstance(cls_logger, LogEmitter):
        return cls_logger
    return LogEmitter(cls_logger)


@type_checker
def _keep_body(bytes_body: bytes) -> bytes:
    """Return the body unchanged (the export has a one-row header)."""
    return bytes_body


@type_checker
def _parse_export(
    *,
    path_export: Path,
    cls_contract: FileContract,
    str_first_label: str,
    fn_body: Callable[[bytes], bytes],
    fn_normalise: Callable[[pd.DataFrame], pd.DataFrame],
) -> pd.DataFrame:
    """Read the cached export into the typed frame, refusing one cut off mid-line.

    The exports write no closing line, so a cut is detectable only as an unterminated last
    line.
    """
    bytes_stripped = strip_preamble(path_export.read_bytes(), str_first_label=str_first_label)
    if not bytes_stripped.endswith(b"\n"):
        raise ValueError("SND primary placement export ends mid-line: cut off")
    bytes_body = fn_body(bytes_stripped)
    with tempfile.TemporaryDirectory() as str_tmp:
        path_body = Path(str_tmp) / "body.csv"
        path_body.write_bytes(bytes_body)
        df_raw = read_table(
            path_body,
            str_sheet="",
            dict_dtypes=dict.fromkeys(cls_contract.tuple_required, "str"),
            cls_contract=cls_contract,
            str_csv_sep="\t",
            str_encoding=STR_SND_ENCODING,
        )
    return fn_normalise(df_raw)


@type_checker
def _parse_or_evict(*, path_export: Path, fn_parse: Callable[[], pd.DataFrame]) -> pd.DataFrame:
    """Parse the cached export, deleting it from the cache when the source refuses parsing."""
    try:
        return fn_parse()
    except (ValueError, ContractError):
        path_export.unlink(missing_ok=True)
        raise


@type_checker
def _warn_if_empty(*, df_typed: pd.DataFrame, cls_logger: LogEmitter, str_key: str) -> None:
    """Warn that a header-only export holds no rows."""
    if df_typed.empty:
        cls_logger.log_message(
            str_message=f"SND primary placement export {str_key} holds no rows",
            str_level="warning",
        )


@type_checker
def _read_export(  # noqa: PLR0913 -- the shared read path; each argument is one real difference
    *,
    str_url: str,
    str_key: str,
    cls_contract: FileContract,
    str_first_label: str,
    fn_body: Callable[[bytes], bytes],
    fn_normalise: _Normaliser,
    dt_reference: date | None,
    path_cache_dir: Path | None,
    bool_use_cache: bool,
    cls_logger: LogEmitter | logging.Logger | None,
    fn_download: DownloadFn,
) -> pd.DataFrame:
    """Download (daily cache), read against the contract, evict a refused export, stamp."""
    cls_emitter = _as_emitter(cls_logger)
    path_export = download_daily(
        str_url,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key=str_key,
        dt_reference=dt_reference or date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        cls_logger=cls_emitter,
        fn_download=fn_download,
    )
    df_typed = _parse_or_evict(
        path_export=path_export,
        fn_parse=partial(
            _parse_export,
            path_export=path_export,
            cls_contract=cls_contract,
            str_first_label=str_first_label,
            fn_body=fn_body,
            fn_normalise=partial(fn_normalise, cls_logger=cls_emitter, str_export=str_key),
        ),
    )
    _warn_if_empty(df_typed=df_typed, cls_logger=cls_emitter, str_key=str_key)
    return stamp_provenance(
        df_typed,
        str_url=str_url,
        cls_contract=cls_contract,
        str_content_hash=hash_artifact(path_export),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )


@type_checker
def read_placement_commission(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    cls_logger: LogEmitter | logging.Logger | None = None,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND placement and commission follow-up (Colocação / Comissão).

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/mercadoprimario/Colocacao-comissao_e.asp

    Parameters
    ----------
    dt_reference : datetime.date, optional
        The day keying the daily cache; defaults to today.
    path_cache_dir : pathlib.Path, optional
        Directory for the daily cache; defaults to ``$XDG_CACHE_HOME/opendata-debenturescombr``.
    bool_use_cache : bool, optional
        ``False`` re-downloads even when the day's file is cached, by default ``True``.
    cls_logger : logging.Logger or LogEmitter, optional
        Sink for every message the read writes (the cache hit/miss line, the empty-export and
        padding-row warnings). A standard-library ``logging.Logger`` is wrapped internally;
        ``LogEmitter`` is an internal type, accepted for compatibility but not public API.
        Defaults to the library's own logger.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        One row per asset, columns named after the source labels in UPPER_SNAKE
        (``EMISSOR``, ``CODIGO_DO_ATIVO``, ``PERCENT_TOTAL_DE_COMISSAO``, ...; ``%`` is
        spelt ``PERCENT`` and ``US$`` ``US``), the registration date as ``date``, percentages
        and volumes as ``Decimal``, then the provenance columns.

    Raises
    ------
    ValueError
        When the export has no header row, ends mid-line (cut off) or a typed column holds text
        of another shape or the file holds data under an unnamed column; a refused export is
        deleted from the daily cache so a retry downloads it again. A header-only export returns
        an empty typed frame and logs a warning; it is cached like any other, so pass
        ``bool_use_cache=False`` to download again.
    """
    return _read_export(
        str_url=URL_PLACEMENT_COMMISSION,
        str_key="snd-placement-commission",
        cls_contract=CONTRACT_PLACEMENT_COMMISSION,
        str_first_label=STR_FIRST_LABEL_COMMISSION,
        fn_body=_keep_body,
        fn_normalise=normalise_commission,
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        cls_logger=cls_logger,
        fn_download=fn_download,
    )


@type_checker
def read_placement_destination(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    cls_logger: LogEmitter | logging.Logger | None = None,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND destination of placement (Destino de Colocação) by investor class.

    The export's two-row header (investor class above column label) is merged: each
    subscriber column is named ``<CLASS>_QUANTIDADE_DE_SUBSCRITORES`` or
    ``<CLASS>_QUANTIDADE_SUBSCRITA`` after both labels.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/mercadoprimario/destinodecolocacao_e.asp

    Parameters
    ----------
    dt_reference : datetime.date, optional
        The day keying the daily cache; defaults to today.
    path_cache_dir : pathlib.Path, optional
        Directory for the daily cache; defaults to ``$XDG_CACHE_HOME/opendata-debenturescombr``.
    bool_use_cache : bool, optional
        ``False`` re-downloads even when the day's file is cached, by default ``True``.
    cls_logger : logging.Logger or LogEmitter, optional
        Sink for every message the read writes (the cache hit/miss line, the empty-export and
        padding-row warnings). A standard-library ``logging.Logger`` is wrapped internally;
        ``LogEmitter`` is an internal type, accepted for compatibility but not public API.
        Defaults to the library's own logger.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        One row per asset, columns named after the source labels in UPPER_SNAKE, dates as
        ``date``, the nominal value and subscription price as ``Decimal``, every
        ``QUANTIDADE`` column as ``Int64``, then the provenance columns.

    Raises
    ------
    ValueError
        When the export has no header row, ends mid-line (cut off) or a typed column holds text
        of another shape or the file holds data under an unnamed column; a refused export is
        deleted from the daily cache so a retry downloads it again. A header-only export returns
        an empty typed frame and logs a warning; it is cached like any other, so pass
        ``bool_use_cache=False`` to download again.
    """
    return _read_export(
        str_url=URL_PLACEMENT_DESTINATION,
        str_key="snd-placement-destination",
        cls_contract=CONTRACT_PLACEMENT_DESTINATION,
        str_first_label=STR_FIRST_LABEL_DESTINATION,
        fn_body=merge_destination_header,
        fn_normalise=normalise_destination,
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        cls_logger=cls_logger,
        fn_download=fn_download,
    )


@type_checker
def read_distribution_programs(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    cls_logger: LogEmitter | logging.Logger | None = None,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND distribution programs (Programas de Distribuição).

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/mercadoprimario/programa_distribuicao_e.asp

    Parameters
    ----------
    dt_reference : datetime.date, optional
        The day keying the daily cache; defaults to today.
    path_cache_dir : pathlib.Path, optional
        Directory for the daily cache; defaults to ``$XDG_CACHE_HOME/opendata-debenturescombr``.
    bool_use_cache : bool, optional
        ``False`` re-downloads even when the day's file is cached, by default ``True``.
    cls_logger : logging.Logger or LogEmitter, optional
        Sink for every message the read writes (the cache hit/miss line, the empty-export and
        padding-row warnings). A standard-library ``logging.Logger`` is wrapped internally;
        ``LogEmitter`` is an internal type, accepted for compatibility but not public API.
        Defaults to the library's own logger.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        One row per program (``PROGRAMA_DISTRIBUICAO``, ``EMISSOR``, ``COORDENADOR``,
        ``VOLUME_TOTAL`` as ``Decimal``), then the provenance columns.

    Raises
    ------
    ValueError
        When the export has no header row, ends mid-line (cut off) or the volume holds text of
        another shape, or the file holds data under an unnamed column; a refused export is deleted
        from the daily cache. A header-only export returns an empty typed frame and logs a
        warning; it is cached like any other, so pass ``bool_use_cache=False`` to download
        again.
    """
    return _read_export(
        str_url=URL_DISTRIBUTION_PROGRAMS,
        str_key="snd-distribution-programs",
        cls_contract=CONTRACT_DISTRIBUTION_PROGRAMS,
        str_first_label=STR_FIRST_LABEL_PROGRAMS,
        fn_body=_keep_body,
        fn_normalise=normalise_programs,
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        cls_logger=cls_logger,
        fn_download=fn_download,
    )
