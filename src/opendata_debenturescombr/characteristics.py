"""SND debenture register: one row per debenture registered at debentures.com.br.

The *Sistema Nacional de Debêntures* publishes its whole register (``caracteristicas_e.asp``)
as one tab-separated latin-1 export, regenerated on every request; the data changes at most
daily, so the reader caches one download per reference day.

The export serves the public debentures with no parameter and the private ones with
``tip_deb=privadas``; both share one header, hence one contract.

Since late 2026 the export opens with a notice pointing characteristics queries to
data.anbima.com.br; the register itself is still served in full.
"""

from __future__ import annotations

import csv
from datetime import date
import hashlib
from pathlib import Path
import tempfile

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_CHARACTERISTICS,
    STR_FIRST_LABEL,
)
from opendata_debenturescombr._internal.utils.characteristics_frame import (
    normalise_characteristics,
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
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING, strip_preamble
from opendata_debenturescombr._internal.utils.tabular_reader import read_table
from opendata_debenturescombr._internal.utils.typing import type_checker


URL_CHARACTERISTICS = (
    "https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/"
    "caracteristicas_e.asp"
)
URL_CHARACTERISTICS_PRIVATE = f"{URL_CHARACTERISTICS}?tip_deb=privadas"

_DICT_SOURCES = {
    False: (URL_CHARACTERISTICS, "snd-characteristics"),
    True: (URL_CHARACTERISTICS_PRIVATE, "snd-characteristics-private"),
}


_STR_CURRENCY_LABEL = "Unidade Monetaria"


@type_checker
def _currency_pairs(tuple_labels: tuple[str, ...]) -> tuple[str, ...]:
    """Return the label right after each ``Unidade Monetaria`` (``""`` when it ends the header)."""
    return tuple(
        str_next
        for str_label, str_next in zip(tuple_labels, (*tuple_labels[1:], ""), strict=True)
        if str_label == _STR_CURRENCY_LABEL
    )


@type_checker
def _check_repeated_header(bytes_body: bytes) -> None:
    """Raise when the repeated ``Unidade Monetaria`` columns lost count or pairing.

    pandas renames the repeats before the contract sees them, so a dropped currency column
    would otherwise leave the survivor named after the wrong nominal value. The header is split
    with the same quoting rules pandas reads it with, so a quoted label cannot hide from it.

    Parameters
    ----------
    bytes_body : bytes
        The export from its header row on.

    Raises
    ------
    ValueError
        When a currency column no longer sits right before the nominal value it
        qualifies in the pinned contract (dropped, moved or swapped).
    """
    str_header = bytes_body.decode(STR_SND_ENCODING).splitlines()[0]
    list_labels = [
        str_label.strip() for str_label in next(csv.reader([str_header], delimiter="\t"))
    ]
    tuple_found = _currency_pairs(tuple(list_labels))
    if tuple_found != _currency_pairs(CONTRACT_CHARACTERISTICS.tuple_required):
        raise ValueError(f"SND header currency columns changed: {tuple_found}")


@type_checker
def read_characteristics(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    bool_private: bool = False,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND debenture register (the per-issue characteristics export).

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/caracteristicas_e.asp

    Parameters
    ----------
    dt_reference : datetime.date, optional
        The day keying the daily cache; defaults to today.
    path_cache_dir : pathlib.Path, optional
        Directory for the daily cache; defaults to ``$XDG_CACHE_HOME/opendata-debenturescombr``.
    bool_use_cache : bool, optional
        ``False`` re-downloads even when the day's file is cached, by default ``True``.
    bool_private : bool, optional
        ``False`` reads the public register (the export with no parameter), ``True`` the
        private one (``tip_deb=privadas``); the two never share a ticker, so a consumer
        wanting every debenture concatenates both calls. By default ``False``.
    fn_download : DownloadFn, optional
        The download seam, injected so tests never touch the network.

    Returns
    -------
    pd.DataFrame
        One row per debenture, columns named after the source labels in UPPER_SNAKE
        (``CODIGO_DO_ATIVO``, ``EMPRESA``, ``ISIN``, ``DATA_DE_VENCIMENTO``, ...), dates as
        ``date``, counts as ``Int64``, rates and nominal values as ``Decimal``, then the
        provenance columns.

    Raises
    ------
    ValueError
        When the export has no header row or a typed column holds text of another shape.
    """
    str_url, str_key = _DICT_SOURCES[bool_private]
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
    bytes_body = strip_preamble(bytes_export, str_first_label=STR_FIRST_LABEL)
    _check_repeated_header(bytes_body)
    with tempfile.TemporaryDirectory() as str_tmp:
        path_body = Path(str_tmp) / "body.csv"
        path_body.write_bytes(bytes_body)
        df_raw = read_table(
            path_body,
            str_sheet="",
            dict_dtypes=dict.fromkeys(CONTRACT_CHARACTERISTICS.tuple_required, "str"),
            cls_contract=CONTRACT_CHARACTERISTICS,
            str_csv_sep="\t",
            str_encoding=STR_SND_ENCODING,
        )
    return stamp_provenance(
        normalise_characteristics(df_raw),
        str_url=str_url,
        cls_contract=CONTRACT_CHARACTERISTICS,
        str_content_hash=hashlib.sha256(bytes_export).hexdigest(),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )
