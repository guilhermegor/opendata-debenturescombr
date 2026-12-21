"""SND register exits: debentures that left the register early or were struck off it.

Two exports of debentures.com.br, each regenerated on every request and cached per reference
day: ``vencimentosantecipados_e.asp`` (early maturities, which only answers after a session
primed by a POST of its ``_r.asp`` page) and ``registrosexcluidos_e.asp`` (excluded
registrations). An empty range is an empty frame, not an error.
"""

from __future__ import annotations

from datetime import date
from functools import partial
import hashlib
from pathlib import Path
import tempfile

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_EARLY_MATURITIES,
    CONTRACT_EXCLUDED_REGISTRATIONS,
    STR_FIRST_LABEL_EARLY_MATURITIES,
    STR_FIRST_LABEL_EXCLUDED,
    FileContract,  # noqa: TID251 -- type annotation only, the instances come from the contracts
)
from opendata_debenturescombr._internal.utils.characteristics_frame import normalise_typed
from opendata_debenturescombr._internal.utils.daily_cache import (
    download_daily,
    resolve_cache_dir,
)
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.provenance import (
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.register_exits_frame import (
    TUPLE_EARLY_DATE_COLS,
    TUPLE_EARLY_DECIMAL_COLS,
    TUPLE_EXCLUDED_DATE_COLS,
    drop_noise_lines,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.snd_session import download_primed
from opendata_debenturescombr._internal.utils.tabular_reader import read_table
from opendata_debenturescombr._internal.utils.typing import type_checker


_STR_BASE = "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
_URL_EARLY_MATURITIES_PRIME = f"{_STR_BASE}vencimentosantecipados_r.asp"
URL_EARLY_MATURITIES = f"{_STR_BASE}vencimentosantecipados_e.asp"
URL_EXCLUDED_REGISTRATIONS = f"{_STR_BASE}registrosexcluidos_e.asp"


@type_checker
def _read_export(
    *,
    str_url: str,
    str_key: str,
    cls_contract: FileContract,
    str_first_label: str,
    dt_reference: date | None,
    path_cache_dir: Path | None,
    bool_use_cache: bool,
    fn_download: DownloadFn,
) -> tuple[pd.DataFrame, bytes]:
    """Download one export through the daily cache and read it as a text frame.

    Parameters
    ----------
    str_url : str
        The export URL, parameters included.
    str_key : str
        Cache key, unique per query.
    cls_contract : FileContract
        The pinned header.
    str_first_label : str
        Label of the first column, where the preamble ends.
    dt_reference : datetime.date or None
        The day keying the cache; defaults to today.
    path_cache_dir : pathlib.Path or None
        Cache directory; defaults to the per-user one.
    bool_use_cache : bool
        ``False`` re-downloads.
    fn_download : DownloadFn
        The download seam.

    Returns
    -------
    tuple of (pd.DataFrame, bytes)
        The contract-validated text frame and the raw export bytes (for the content hash).
    """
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
    bytes_body = drop_noise_lines(strip_preamble(bytes_export, str_first_label=str_first_label))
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
    return df_raw, bytes_export


@type_checker
def read_early_maturities(
    *,
    dt_start: date,
    dt_end: date,
    bool_include_excluded: bool = True,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn | None = None,
) -> pd.DataFrame:
    """Read the SND early-maturity declarations (Vencimentos Antecipados).

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/vencimentosantecipados_e.asp

    The export answers only inside a session primed by a POST of ``vencimentosantecipados_r.asp``
    with the same dates (dd/mm/aaaa), so the default seam does both with one cookie jar.

    Parameters
    ----------
    dt_start : datetime.date
        First declaration day.
    dt_end : datetime.date
        Last declaration day.
    bool_include_excluded : bool, optional
        Include assets already struck off the register (``op_exc=True``), by default ``True``;
        ``False`` keeps only registered assets, which the source rarely has any of.
    dt_reference : datetime.date, optional
        The day keying the daily cache; defaults to today.
    path_cache_dir : pathlib.Path, optional
        Directory for the daily cache; defaults to ``$XDG_CACHE_HOME/opendata-debenturescombr``.
    bool_use_cache : bool, optional
        ``False`` re-downloads even when the day's file is cached, by default ``True``.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network; defaults to the primed
        session download.

    Returns
    -------
    pd.DataFrame
        One row per declaration: ``DATA_DA_DECLARACOES`` and ``DATA_EMISSAO`` as ``date``,
        ``VOLUME_EMITIDO`` and ``ESTOQUE_EM_R`` as ``Decimal``, ``ATIVO``, ``EMISSOR`` and
        ``UNIDADE_MONETARIA`` as text, then the provenance columns. Empty when there are none.

    Raises
    ------
    ValueError
        When the header differs from the contract or a typed cell has another shape.
    """
    str_op_exc = str(bool_include_excluded)
    str_start, str_end = f"{dt_start:%d/%m/%Y}", f"{dt_end:%d/%m/%Y}"
    dict_form = {
        "op_exc": str_op_exc,
        "emissor": "",
        "ativo": "",
        "dt_ini": str_start,
        "dt_fim": str_end,
    }
    str_url = (
        f"{URL_EARLY_MATURITIES}?op_exc={str_op_exc}&emissor=&ativo="
        f"&dt_ini={str_start}&dt_fim={str_end}"
    )
    df_raw, bytes_export = _read_export(
        str_url=str_url,
        str_key=f"snd-early-maturities-{dt_start:%Y%m%d}-{dt_end:%Y%m%d}-{str_op_exc}",
        cls_contract=CONTRACT_EARLY_MATURITIES,
        str_first_label=STR_FIRST_LABEL_EARLY_MATURITIES,
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download
        or partial(
            download_primed,
            str_prime_url=_URL_EARLY_MATURITIES_PRIME,
            dict_prime_form=dict_form,
            bytes_if_empty="\t".join(CONTRACT_EARLY_MATURITIES.tuple_required).encode(
                STR_SND_ENCODING
            ),
        ),
    )
    return stamp_provenance(
        normalise_typed(
            df_raw,
            tuple_date_cols=TUPLE_EARLY_DATE_COLS,
            tuple_decimal_cols=TUPLE_EARLY_DECIMAL_COLS,
        ),
        str_url=URL_EARLY_MATURITIES,
        cls_contract=CONTRACT_EARLY_MATURITIES,
        str_content_hash=hashlib.sha256(bytes_export).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )


@type_checker
def read_excluded_registrations(
    *,
    dt_start: date,
    dt_end: date,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND excluded registrations (Registros Excluídos), by month.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/registrosexcluidos_e.asp

    Parameters
    ----------
    dt_start : datetime.date
        Any day of the first month (the source takes ``MM/AAAA``).
    dt_end : datetime.date
        Any day of the last month.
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
        One row per struck-off asset: ``DATA_DE_SAIDA`` as ``date``, ``ATIVO``, ``EMISSOR`` and
        ``MOTIVO`` as text (``MOTIVO`` is often blank), then the provenance columns. Empty when
        the range has none.

    Raises
    ------
    ValueError
        When the header differs from the contract or a date cell has another shape.
    """
    str_url = f"{URL_EXCLUDED_REGISTRATIONS}?mes_ini={dt_start:%m/%Y}&mes_fim={dt_end:%m/%Y}"
    df_raw, bytes_export = _read_export(
        str_url=str_url,
        str_key=f"snd-excluded-registrations-{dt_start:%Y%m}-{dt_end:%Y%m}",
        cls_contract=CONTRACT_EXCLUDED_REGISTRATIONS,
        str_first_label=STR_FIRST_LABEL_EXCLUDED,
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    return stamp_provenance(
        normalise_typed(df_raw, tuple_date_cols=TUPLE_EXCLUDED_DATE_COLS),
        str_url=URL_EXCLUDED_REGISTRATIONS,
        cls_contract=CONTRACT_EXCLUDED_REGISTRATIONS,
        str_content_hash=hashlib.sha256(bytes_export).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
