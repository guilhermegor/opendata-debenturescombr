"""SND conversions and swaps: the conversion / swap windows of convertible debentures.

``conversoes-permutas_e.asp`` takes no parameter and serves a small tab-separated latin-1 export
(a title line, a blank line, the header, one row per asset, a ``NOTAS:`` legend). The reader
caches one download per reference day. A layout fault (a wider later row, a literal ``"`` in any
text column, a missing asset code) raises a ``ValueError`` naming the export and evicts the cache.
"""

from __future__ import annotations

import csv
from datetime import date
import hashlib
from pathlib import Path
import tempfile

import pandas as pd

from opendata_debenturescombr._internal.config.contracts.conversions_swaps import (
    CONTRACT_CONVERSIONS_SWAPS,
    STR_FIRST_LABEL_CONVERSIONS,
)
from opendata_debenturescombr._internal.utils.conversions_swaps_frame import (
    normalise_conversions_swaps,
    require_row_width,
    wrap_parser_error,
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
from opendata_debenturescombr._internal.utils.snd_export import (
    STR_SND_ENCODING,
    strip_footer,
    strip_preamble,
)
from opendata_debenturescombr._internal.utils.tabular_reader import ContractError, read_table
from opendata_debenturescombr._internal.utils.typing import type_checker


URL_CONVERSIONS_SWAPS = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
    "conversoes-permutas_e.asp"
)


@type_checker
def _parse_export(bytes_export: bytes) -> pd.DataFrame:
    """Read the export bytes into the typed frame, without provenance columns."""
    bytes_body = strip_footer(
        strip_preamble(bytes_export, str_first_label=STR_FIRST_LABEL_CONVERSIONS),
        str_footer_label="NOTAS:",
    )
    with tempfile.TemporaryDirectory() as str_tmp:
        path_body = Path(str_tmp) / "body.csv"
        path_body.write_bytes(bytes_body)
        with wrap_parser_error():
            df_raw = read_table(
                path_body,
                str_sheet="",
                dict_dtypes=dict.fromkeys(CONTRACT_CONVERSIONS_SWAPS.tuple_required, "str"),
                cls_contract=CONTRACT_CONVERSIONS_SWAPS,
                str_csv_sep="\t",
                str_encoding=STR_SND_ENCODING,
                int_csv_quoting=csv.QUOTE_NONE,
            )
    require_row_width(bytes_body, str_encoding=STR_SND_ENCODING)
    return normalise_conversions_swaps(df_raw)


@type_checker
def read_conversions_swaps(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND conversions and swaps export.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/conversoes-permutas_e.asp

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
        One row per source line (the export lists only convertible or swappable debentures;
        the live export held six lines, all of one issuer): ``CODIGO_DO_ATIVO``,
        ``NOME_DA_EMPRESA``, ``INICIO`` and ``FIM`` (``date``; ``FIM`` is missing when the source
        says ``Indeterminada``), ``CLASSE``
        (text; missing for ``-``), ``PARIDADE`` and ``SITUACAO`` (text), then the provenance
        columns.

    Raises
    ------
    ValueError
        When the export has no header row, the header has an extra column, a row has the wrong
        width (a trailing tab moved from the header into the rows included), or no asset code,
        or any text cell holds ``"``, or a date cell holds text of another shape (the cached
        export is then evicted). The width check runs after the parse on purpose: run first, it
        would turn a missing column into a width error instead of :class:`ContractError`. Pandas
        shifts a wider first row into an index (the width check then rejects it), while a wider
        later row makes pandas raise ``ParserError``, re-raised as a ``ValueError`` naming the
        export (the original is its ``__cause__``; its line numbers count from the header row).
        A quote error names the first column holding one. A line of spaces between the data and
        ``NOTAS:`` fails as a row of unexpected width, on purpose.
    ContractError
        When a required column is missing from the header (evicted too).
    OSError
        On a transport failure or a download cut short of its ``Content-Length``.
    """
    path_export = download_daily(
        URL_CONVERSIONS_SWAPS,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key="snd-conversions-swaps",
        dt_reference=dt_reference or date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    bytes_export = path_export.read_bytes()
    try:
        df_typed = _parse_export(bytes_export)
    except (ValueError, ContractError):
        path_export.unlink(missing_ok=True)
        raise
    return stamp_provenance(
        df_typed,
        str_url=URL_CONVERSIONS_SWAPS,
        cls_contract=CONTRACT_CONVERSIONS_SWAPS,
        str_content_hash=hashlib.sha256(bytes_export).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
