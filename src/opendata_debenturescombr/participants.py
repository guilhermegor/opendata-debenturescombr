"""SND participant registers, one row per participant-asset pair.

Covers agentes fiduciários, bancos mandatários, coordenadores and instituições depositárias.

Each export (``consultaadados/participantes/*_e.asp``) is a sequence of participant blocks, not a
flat table; ``utils.participants_frame`` documents the grammar and the inferred column. The
exports are regenerated on every request, so each reader caches one download per reference day.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from opendata_debenturescombr._internal.config.contracts import (
    CONTRACT_AGENTES_FIDUCIARIOS,
    CONTRACT_BANCOS_MANDATARIOS,
    CONTRACT_COORDENADORES,
    CONTRACT_INSTITUICOES_DEPOSITARIAS,
)
from opendata_debenturescombr._internal.utils.daily_cache import (
    download_daily,
    resolve_cache_dir,
)
from opendata_debenturescombr._internal.utils.http_downloader import DownloadFn, download_file
from opendata_debenturescombr._internal.utils.participants_frame import (
    build_participants_frame,
)
from opendata_debenturescombr._internal.utils.provenance import (
    hash_artifact,
    resolve_package_version,
    stamp_provenance,
)
from opendata_debenturescombr._internal.utils.snd_export import STR_SND_ENCODING
from opendata_debenturescombr._internal.utils.tabular_reader import (
    FileContract,  # noqa: TID251 -- type annotation only
)
from opendata_debenturescombr._internal.utils.typing import type_checker


_URL_BASE = "https://www.debentures.com.br/exploreosnd/consultaadados/participantes/"
URL_AGENTES_FIDUCIARIOS = _URL_BASE + "agentesfiduciarios_e.asp"
URL_BANCOS_MANDATARIOS = _URL_BASE + "bancosmandatarios_e.asp"
URL_COORDENADORES = _URL_BASE + "coordenadores_e.asp"
URL_INSTITUICOES_DEPOSITARIAS = _URL_BASE + "instituicoesdepositarias_e.asp"

_STR_TITLE_AGENTES_FIDUCIARIOS = "Relação de Agentes Fiduciários"
_STR_TITLE_BANCOS_MANDATARIOS = "Relação de Bancos Mandatários"
_STR_TITLE_COORDENADORES = "Relação de Coordenadores - Gerado em"
_STR_TITLE_INSTITUICOES_DEPOSITARIAS = "Relação de Instituições Depositárias"


@type_checker
def _decode_whole(path_export: Path) -> str:
    r"""Decode the cached export, refusing one that was cut off mid-line.

    Every line ends in ``\r\n``; the coordenadores export also ends with one lone ``;`` (the
    opening wrapper of a cell that never comes), which is dropped before the check.

    Parameters
    ----------
    path_export : pathlib.Path
        The cached export.

    Returns
    -------
    str
        The decoded text.

    Raises
    ------
    ValueError
        When the text does not end at a line boundary.
    """
    str_text = path_export.read_bytes().decode(STR_SND_ENCODING)
    if not str_text.rstrip(";").endswith("\n"):
        raise ValueError("SND participant export ends mid-line: cut off")
    return str_text


@type_checker
def _parse_export(path_export: Path, *, str_title: str, bool_orphans: bool) -> pd.DataFrame:
    """Parse the cached export, refusing one that holds no participant row."""
    df_rows = build_participants_frame(
        _decode_whole(path_export), str_title=str_title, bool_orphans=bool_orphans
    )
    if df_rows.empty:
        raise ValueError("SND participant export holds no participant row")
    return df_rows


@type_checker
def _parse_or_evict(path_export: Path, *, str_title: str, bool_orphans: bool) -> pd.DataFrame:
    """Parse the cached export, deleting it from the cache when the source refuses parsing."""
    try:
        return _parse_export(path_export, str_title=str_title, bool_orphans=bool_orphans)
    except ValueError:
        path_export.unlink(missing_ok=True)
        raise


@type_checker
def _read_register(
    str_url: str,
    *,
    cls_contract: FileContract,
    str_title: str,
    dt_reference: date | None,
    path_cache_dir: Path | None,
    bool_use_cache: bool,
    fn_download: DownloadFn,
    bool_orphans: bool = False,
) -> pd.DataFrame:
    """Download one register (daily cache), parse its blocks and stamp provenance.

    Parameters
    ----------
    str_url : str
        The register's export URL.
    cls_contract : FileContract
        The register's output contract.
    str_title : str
        The report title the export must open with.
    dt_reference : datetime.date, optional
        The day keying the daily cache; defaults to today.
    path_cache_dir : pathlib.Path, optional
        Directory for the daily cache.
    bool_use_cache : bool
        ``False`` re-downloads even when the day's file is cached.
    fn_download : DownloadFn
        The download seam.
    bool_orphans : bool, optional
        Allow leading asset rows with no participant (instituições depositárias).

    Returns
    -------
    pd.DataFrame
        One row per participant-asset pair, then the provenance columns.
    """
    path_export = download_daily(
        str_url,
        path_cache_dir=resolve_cache_dir(path_cache_dir),
        str_key=cls_contract.str_source_key.replace("_", "-"),
        dt_reference=dt_reference or date.today(),
        str_suffix=".txt",
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
    df_rows = _parse_or_evict(path_export, str_title=str_title, bool_orphans=bool_orphans)
    return stamp_provenance(
        df_rows,
        str_url=str_url,
        cls_contract=cls_contract,
        str_content_hash=hash_artifact(path_export),
        str_package_version=resolve_package_version("opendata-debenturescombr"),
    )


@type_checker
def read_agentes_fiduciarios(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND register of agentes fiduciários and the assets each one serves.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/participantes/agentesfiduciarios_e.asp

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
        One row per participant-asset pair: ``INFERIDO_PARTICIPANTE`` (the name line, which
        carries no label in the file), ``CONTATO`` and ``TELEFONE`` (labels of the contact
        line), ``EMISSORES``, ``ATIVOS`` and ``SITUACAO`` (labels of the asset header), all
        text as written, then the provenance columns. A participant with no listed asset gets
        one row with empty asset columns.

    Raises
    ------
    ValueError
        When the export ends mid-line, holds no participant row, or breaks the block layout
        (a first line that is not the report title, contact labels other than ``Contato`` and
        ``Telefone`` once each in order with a colon, a line with more than two tabs, a header
        other than ``Emissores/Ativos/Situação`` or one outside a freshly opened block, a block
        cut or followed by a new name before its header, a name or contact line out of place).
        A refused export is deleted from the cache first, so a retry downloads it again.
    """
    return _read_register(
        URL_AGENTES_FIDUCIARIOS,
        cls_contract=CONTRACT_AGENTES_FIDUCIARIOS,
        str_title=_STR_TITLE_AGENTES_FIDUCIARIOS,
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )


@type_checker
def read_bancos_mandatarios(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND register of bancos mandatários and the assets each one serves.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/participantes/bancosmandatarios_e.asp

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
        Same columns as :func:`read_agentes_fiduciarios`.

    Raises
    ------
    ValueError
        When the export ends mid-line, holds no participant row, or breaks the block layout
        (a first line that is not the report title, contact labels other than ``Contato`` and
        ``Telefone`` once each in order with a colon, a line with more than two tabs, a header
        other than ``Emissores/Ativos/Situação`` or one outside a freshly opened block, a block
        cut or followed by a new name before its header, a name or contact line out of place).
        A refused export is deleted from the cache first, so a retry downloads it again.
    """
    return _read_register(
        URL_BANCOS_MANDATARIOS,
        cls_contract=CONTRACT_BANCOS_MANDATARIOS,
        str_title=_STR_TITLE_BANCOS_MANDATARIOS,
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )


@type_checker
def read_coordenadores(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND register of coordenadores and the assets each one served.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/participantes/coordenadores_e.asp

    This export wraps every cell in ``;`` (``;CONTATO:N/D``); the wrapper is stripped.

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
        Same columns as :func:`read_agentes_fiduciarios`.

    Raises
    ------
    ValueError
        When the export ends mid-line, holds no participant row, or breaks the block layout
        (a first line that is not the report title, contact labels other than ``Contato`` and
        ``Telefone`` once each in order with a colon, a line with more than two tabs, a header
        other than ``Emissores/Ativos/Situação`` or one outside a freshly opened block, a block
        cut or followed by a new name before its header, a name or contact line out of place).
        A refused export is deleted from the cache first, so a retry downloads it again.
    """
    return _read_register(
        URL_COORDENADORES,
        cls_contract=CONTRACT_COORDENADORES,
        str_title=_STR_TITLE_COORDENADORES,
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )


@type_checker
def read_instituicoes_depositarias(
    *,
    dt_reference: date | None = None,
    path_cache_dir: Path | None = None,
    bool_use_cache: bool = True,
    fn_download: DownloadFn = download_file,
) -> pd.DataFrame:
    """Read the SND register of instituições depositárias and the assets each one serves.

    Source: https://www.debentures.com.br/exploreosnd/consultaadados/participantes/instituicoesdepositarias_e.asp

    The export opens with a long run of asset rows that precede every participant block; they
    come back with an empty ``INFERIDO_PARTICIPANTE``; an export with those rows but no participant
    block is refused.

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
        Same columns as :func:`read_agentes_fiduciarios`.

    Raises
    ------
    ValueError
        When the export ends mid-line, holds no participant row, or breaks the block layout
        (a first line that is not the report title, contact labels other than ``Contato`` and
        ``Telefone`` once each in order with a colon, a line with more than two tabs, a header
        other than ``Emissores/Ativos/Situação`` or one outside a freshly opened block, a block
        cut or followed by a new name before its header, a name or contact line out of place).
        A refused export is deleted from the cache first, so a retry downloads it again.
    """
    return _read_register(
        URL_INSTITUICOES_DEPOSITARIAS,
        cls_contract=CONTRACT_INSTITUICOES_DEPOSITARIAS,
        str_title=_STR_TITLE_INSTITUICOES_DEPOSITARIAS,
        bool_orphans=True,
        dt_reference=dt_reference,
        path_cache_dir=path_cache_dir,
        bool_use_cache=bool_use_cache,
        fn_download=fn_download,
    )
