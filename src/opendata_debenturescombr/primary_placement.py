"""SND primary market: placement and commission, destination of placement, programs.

Three exports of ``consultaadados/mercadoprimario`` at debentures.com.br, each a tab-separated
latin-1 file with a title preamble, served whole (no parameters) and regenerated on every
request. The data changes at most daily, so each reader caches one download per reference day.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
import hashlib
from pathlib import Path
import tempfile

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
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251
    read_table,
)
from opendata_debenturescombr._internal.utils.typing import type_checker


_URL_BASE = "https://www.debentures.com.br/exploreosnd/consultaadados/mercadoprimario/"
URL_PLACEMENT_COMMISSION = _URL_BASE + "Colocacao-comissao_e.asp"
URL_PLACEMENT_DESTINATION = _URL_BASE + "destinodecolocacao_e.asp"
URL_DISTRIBUTION_PROGRAMS = _URL_BASE + "programa_distribuicao_e.asp"


@type_checker
def _keep_body(bytes_body: bytes) -> bytes:
    """Return the body unchanged (the export has a one-row header)."""
    return bytes_body


@type_checker
def _read_export(  # noqa: PLR0913 -- the shared read path; each argument is one real difference
    *,
    str_url: str,
    str_key: str,
    cls_contract: FileContract,
    str_first_label: str,
    fn_body: Callable[[bytes], bytes],
    fn_normalise: Callable[[pd.DataFrame], pd.DataFrame],
    dt_reference: date | None,
    path_cache_dir: Path | None,
    bool_use_cache: bool,
    fn_download: DownloadFn,
) -> pd.DataFrame:
    """Download (daily cache), strip the preamble, read against the contract and stamp."""
    path_export = download_daily(
        str_url,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key=str_key,
        dt_reference=dt_reference or date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    bytes_export = path_export.read_bytes()
    bytes_body = fn_body(strip_preamble(bytes_export, str_first_label=str_first_label))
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
    return stamp_provenance(
        fn_normalise(df_raw),
        str_url=str_url,
        cls_contract=cls_contract,
        str_content_hash=hashlib.sha256(bytes_export).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )


@type_checker
def read_placement_commission(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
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
        When the export has no header row or a typed column holds text of another shape.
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
        fn_download=fn_download,
    )


@type_checker
def read_placement_destination(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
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
        When the export has no header row or a typed column holds text of another shape.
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
        fn_download=fn_download,
    )


@type_checker
def read_distribution_programs(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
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
        When the export has no header row or the volume holds text of another shape.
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
        fn_download=fn_download,
    )
