"""SND register exits: debentures that left the register early or were struck off it.

Two exports of debentures.com.br, each regenerated on every request and cached per reference
day: ``vencimentosantecipados_e.asp`` (early maturities, which only answers after a session
primed by a POST of its ``_r.asp`` page) and ``registrosexcluidos_e.asp`` (excluded
registrations). An empty range is an empty frame, not an error.
"""

from __future__ import annotations

from collections.abc import Callable
import csv
from datetime import date, datetime
from functools import partial
import hashlib
from pathlib import Path
import tempfile
from urllib import parse

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_EARLY_MATURITIES,
    CONTRACT_EXCLUDED_REGISTRATIONS,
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
    require_closing_line,
    require_full_rows,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.snd_session import download_primed
from opendata_debenturescombr._internal.utils.tabular_reader import ContractError, read_table
from opendata_debenturescombr._internal.utils.typing import type_checker


_STR_BASE = "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
_URL_EARLY_MATURITIES_PRIME = f"{_STR_BASE}vencimentosantecipados_r.asp"
URL_EARLY_MATURITIES = f"{_STR_BASE}vencimentosantecipados_e.asp"
URL_EXCLUDED_REGISTRATIONS = f"{_STR_BASE}registrosexcluidos_e.asp"


@type_checker
def _read_export(  # noqa: PLR0913 -- one keyword per seam the two readers inject
    *,
    str_url: str,
    str_key: str,
    cls_contract: FileContract,
    dt_reference: date | None,
    path_cache_dir: Path | None,
    bool_use_cache: bool,
    fn_download: DownloadFn,
    fn_normalise: Callable[[pd.DataFrame], pd.DataFrame],
    fn_check_body: Callable[[bytes], None],
) -> tuple[pd.DataFrame, bytes]:
    """Download one export through the daily cache and read it as a typed frame.

    A parse or contract failure evicts the cached file, so a bad export is not served again.

    Parameters
    ----------
    str_url : str
        The export URL, parameters included.
    str_key : str
        Cache key, unique per query.
    cls_contract : FileContract
        The pinned header; its first column is where the preamble ends.
    dt_reference : datetime.date or None
        The day keying the cache; defaults to today.
    path_cache_dir : pathlib.Path or None
        Cache directory; defaults to the per-user one.
    bool_use_cache : bool
        ``False`` re-downloads.
    fn_download : DownloadFn
        The download seam.
    fn_normalise : Callable
        Renames and types the contract-validated text frame.
    fn_check_body : Callable
        Raises ``ValueError`` on an export body that is not whole (e.g. no closing line).

    Returns
    -------
    tuple of (pd.DataFrame, bytes)
        The typed frame and the raw export bytes (for the content hash).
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
    try:
        df_typed = fn_normalise(
            _read_text_frame(
                bytes_export=bytes_export, cls_contract=cls_contract, fn_check_body=fn_check_body
            )
        )
    except (ValueError, ContractError):
        path_export.unlink(missing_ok=True)
        raise
    return df_typed, bytes_export


@type_checker
def _read_text_frame(
    *, bytes_export: bytes, cls_contract: FileContract, fn_check_body: Callable[[bytes], None]
) -> pd.DataFrame:
    """Read an export's body as a contract-validated text frame.

    The source has no quoting, so ``QUOTE_NONE`` keeps a stray ``"`` in an issuer name from
    swallowing the rows after it; a row narrower than the header is refused, not padded.
    """
    bytes_whole = strip_preamble(bytes_export, str_first_label=cls_contract.tuple_required[0])
    fn_check_body(bytes_whole)
    bytes_body = drop_noise_lines(bytes_whole)
    require_full_rows(bytes_body)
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
            int_csv_quoting=csv.QUOTE_NONE,
        )
    if tuple(df_raw.columns) != cls_contract.tuple_required:
        raise ValueError(f"{cls_contract.str_name} header differs: {list(df_raw.columns)}")
    return df_raw


@type_checker
def _accept_body(bytes_body: bytes) -> None:
    """Accept any body: the excluded-registrations export has no closing line to require."""


@type_checker
def _as_dates(*, dt_start: date, dt_end: date) -> tuple[date, date]:
    """Refuse a ``datetime`` paired with a plain ``date``, then drop any time of day and zone.

    The source filters on days, so ``datetime(2020, 1, 10, 15)`` to ``datetime(2020, 1, 20, 9)``
    is a valid range, and a timezone-aware value never reaches a comparison with a naive one.
    """
    if isinstance(dt_start, datetime) != isinstance(dt_end, datetime):
        raise ValueError("dt_start and dt_end must both be date or both be datetime, not a mix")
    return (
        date(dt_start.year, dt_start.month, dt_start.day),
        date(dt_end.year, dt_end.month, dt_end.day),
    )


@type_checker
def _require_range(*, dt_start: date, dt_end: date) -> None:
    """Refuse a reversed range before any download."""
    if dt_end < dt_start:
        raise ValueError(f"dt_end {dt_end} precedes dt_start {dt_start}")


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
        First declaration day (the source filters on ``Data da Declarações``, not on issue date).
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
        When ``dt_end`` precedes ``dt_start``, one is a ``datetime`` and the other a plain
        ``date``, the export lacks its closing ``Total`` line (cut short), a row is narrower or
        wider than the header, the header has an extra column or a typed cell has another shape
        (the cached export is then evicted).
    ContractError
        When a required column is missing from the header (evicted too).
    OSError
        On a transport failure or a download cut short of its ``Content-Length``.
    """
    dt_start, dt_end = _as_dates(dt_start=dt_start, dt_end=dt_end)
    _require_range(dt_start=dt_start, dt_end=dt_end)
    str_op_exc = str(bool_include_excluded)
    str_start, str_end = f"{dt_start:%d/%m/%Y}", f"{dt_end:%d/%m/%Y}"
    dict_form = {
        "op_exc": str_op_exc,
        "emissor": "",
        "ativo": "",
        "dt_ini": str_start,
        "dt_fim": str_end,
    }
    str_url = f"{URL_EARLY_MATURITIES}?{parse.urlencode(dict_form, safe='/')}"
    df_typed, bytes_export = _read_export(
        str_url=str_url,
        str_key=f"snd-early-maturities-v2-{dt_start:%Y%m%d}-{dt_end:%Y%m%d}-{str_op_exc}",
        fn_normalise=partial(
            normalise_typed,
            tuple_date_cols=TUPLE_EARLY_DATE_COLS,
            tuple_decimal_cols=TUPLE_EARLY_DECIMAL_COLS,
        ),
        fn_check_body=require_closing_line,
        cls_contract=CONTRACT_EARLY_MATURITIES,
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download
        or partial(
            download_primed,
            str_prime_url=_URL_EARLY_MATURITIES_PRIME,
            dict_prime_form=dict_form,
            bytes_if_empty=(
                "\t".join(CONTRACT_EARLY_MATURITIES.tuple_required) + "\r\nTotal\t0,00"
            ).encode(STR_SND_ENCODING),
        ),
    )
    return stamp_provenance(
        df_typed,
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

    Unlike the early-maturities export, this one has no closing line, so a cut at a row boundary
    is caught only by the ``Content-Length`` check (or by ``http.client`` on chunked framing), and
    not at all when the source sends neither. A cut inside the last ``MOTIVO`` cell keeps the
    tab count of the row, so the width check cannot see it either.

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
        When the month of ``dt_end`` precedes that of ``dt_start``, one is a ``datetime`` and
        the other a plain ``date``, a row is narrower or wider than the header, the header has an
        extra column or a date cell has another shape (the cached export is then evicted).
    ContractError
        When a required column is missing from the header (evicted too).
    OSError
        On a transport failure, a 5xx status or a download cut short of its ``Content-Length``.
    RuntimeError
        On an HTTP status below 500 (4xx, or a blocked redirect), which a retry cannot fix.
    """
    dt_start, dt_end = _as_dates(dt_start=dt_start, dt_end=dt_end)
    _require_range(dt_start=dt_start.replace(day=1), dt_end=dt_end.replace(day=1))
    str_url = f"{URL_EXCLUDED_REGISTRATIONS}?mes_ini={dt_start:%m/%Y}&mes_fim={dt_end:%m/%Y}"
    df_typed, bytes_export = _read_export(
        fn_normalise=partial(normalise_typed, tuple_date_cols=TUPLE_EXCLUDED_DATE_COLS),
        fn_check_body=_accept_body,
        str_url=str_url,
        str_key=f"snd-excluded-registrations-{dt_start:%Y%m}-{dt_end:%Y%m}",
        cls_contract=CONTRACT_EXCLUDED_REGISTRATIONS,
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    return stamp_provenance(
        df_typed,
        str_url=URL_EXCLUDED_REGISTRATIONS,
        cls_contract=CONTRACT_EXCLUDED_REGISTRATIONS,
        str_content_hash=hashlib.sha256(bytes_export).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
