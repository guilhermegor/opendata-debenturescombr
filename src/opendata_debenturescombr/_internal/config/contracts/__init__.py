"""Data contracts for the project's input files (config layer).

A contract is **declarative configuration** of an input's expected shape — which columns a
source must carry, which must hold valid CNPJs — *not* data access, so contracts live in
``config`` beside the other declarative config (``inputs.yaml``, ``connection_db``), imported
by the model loaders and the controller boundary.

Convention: **one file per source** under this package (``cadastro.py``, ``orders.py``, …),
each defining a single ``FileContract`` instance; this aggregator re-exports them (plus the
machinery from ``utils.tabular_reader``) so callers import from one place:
``from config.contracts import EXAMPLE_SOURCE, find_file_problems``.

``EXAMPLE_SOURCE`` is a reference instance — copy ``example_source.py`` per real source and
delete the example once your own contracts exist.
"""

from __future__ import annotations

from opendata_debenturescombr._internal.config.contracts.average_term import (
    CONTRACT_AVERAGE_TERM,
    STR_FIRST_LABEL_AVERAGE_TERM,
)
from opendata_debenturescombr._internal.config.contracts.characteristics import (
    CONTRACT_CHARACTERISTICS,
    STR_FIRST_LABEL,
)
from opendata_debenturescombr._internal.config.contracts.conversions_swaps import (
    CONTRACT_CONVERSIONS_SWAPS,
    STR_FIRST_LABEL_CONVERSIONS,
)
from opendata_debenturescombr._internal.config.contracts.event_unit_prices import (
    CONTRACT_EVENT_UNIT_PRICES,
    STR_FIRST_LABEL_EVENT_UNIT_PRICES,
)
from opendata_debenturescombr._internal.config.contracts.events_agenda import (
    CONTRACT_EVENTS_AGENDA,
    STR_FIRST_LABEL_EVENTS_AGENDA,
)
from opendata_debenturescombr._internal.config.contracts.example_source import EXAMPLE_SOURCE
from opendata_debenturescombr._internal.config.contracts.historical_prices import (
    CONTRACT_HISTORICAL_PRICES,
    STR_FIRST_LABEL_HISTORICAL_PRICES,
)
from opendata_debenturescombr._internal.config.contracts.participants import (
    CONTRACT_AGENTES_FIDUCIARIOS,
    CONTRACT_BANCOS_MANDATARIOS,
    CONTRACT_COORDENADORES,
    CONTRACT_INSTITUICOES_DEPOSITARIAS,
)
from opendata_debenturescombr._internal.config.contracts.primary_offers import (
    CONTRACT_PRIMARY_OFFERS,
    STR_FIRST_LABEL_PRIMARY_OFFERS,
)
from opendata_debenturescombr._internal.config.contracts.primary_placement import (
    CONTRACT_DISTRIBUTION_PROGRAMS,
    CONTRACT_PLACEMENT_COMMISSION,
    CONTRACT_PLACEMENT_DESTINATION,
    STR_FIRST_LABEL_COMMISSION,
    STR_FIRST_LABEL_DESTINATION,
    STR_FIRST_LABEL_PROGRAMS,
)
from opendata_debenturescombr._internal.config.contracts.register_exits import (
    CONTRACT_EARLY_MATURITIES,
    CONTRACT_EXCLUDED_REGISTRATIONS,
)
from opendata_debenturescombr._internal.config.contracts.register_history import (
    CONTRACT_DAILY_JOURNAL,
    CONTRACT_DEFAULTS,
    CONTRACT_RENEGOTIATIONS,
)
from opendata_debenturescombr._internal.config.contracts.secondary_market import (
    CONTRACT_SECONDARY_MARKET,
    STR_FIRST_LABEL_SECONDARY_MARKET,
)
from opendata_debenturescombr._internal.config.contracts.stock_by import (
    CONTRACT_STOCK_BY,
    DICT_STOCK_BY_FIRST_LABELS,
)
from opendata_debenturescombr._internal.config.contracts.stock_exports import (
    CONTRACT_STOCK_BY_ASSET,
    CONTRACT_STOCK_BY_PERIOD,
    STR_FIRST_LABEL_STOCK,
)
from opendata_debenturescombr._internal.config.contracts.stock_to_mature import (
    CONTRACT_STOCK_TO_MATURE,
    STR_FIRST_LABEL_STOCK_TO_MATURE,
)
from opendata_debenturescombr._internal.utils.tabular_reader import (
    ContractError,
    FileContract,  # noqa: TID251 -- contracts are constructed here
    find_file_problems,
)


__all__ = [
    "CONTRACT_AGENTES_FIDUCIARIOS",
    "CONTRACT_AVERAGE_TERM",
    "CONTRACT_BANCOS_MANDATARIOS",
    "CONTRACT_CHARACTERISTICS",
    "CONTRACT_CONVERSIONS_SWAPS",
    "CONTRACT_COORDENADORES",
    "CONTRACT_DAILY_JOURNAL",
    "CONTRACT_DEFAULTS",
    "CONTRACT_DISTRIBUTION_PROGRAMS",
    "CONTRACT_EARLY_MATURITIES",
    "CONTRACT_EVENT_UNIT_PRICES",
    "CONTRACT_EVENTS_AGENDA",
    "CONTRACT_EXCLUDED_REGISTRATIONS",
    "CONTRACT_HISTORICAL_PRICES",
    "CONTRACT_INSTITUICOES_DEPOSITARIAS",
    "CONTRACT_PLACEMENT_COMMISSION",
    "CONTRACT_PLACEMENT_DESTINATION",
    "CONTRACT_PRIMARY_OFFERS",
    "CONTRACT_RENEGOTIATIONS",
    "CONTRACT_SECONDARY_MARKET",
    "CONTRACT_STOCK_BY",
    "CONTRACT_STOCK_BY_ASSET",
    "CONTRACT_STOCK_BY_PERIOD",
    "CONTRACT_STOCK_TO_MATURE",
    "ContractError",
    "DICT_STOCK_BY_FIRST_LABELS",
    "EXAMPLE_SOURCE",
    "FileContract",
    "find_file_problems",
    "STR_FIRST_LABEL",
    "STR_FIRST_LABEL_AVERAGE_TERM",
    "STR_FIRST_LABEL_COMMISSION",
    "STR_FIRST_LABEL_CONVERSIONS",
    "STR_FIRST_LABEL_DESTINATION",
    "STR_FIRST_LABEL_EVENT_UNIT_PRICES",
    "STR_FIRST_LABEL_EVENTS_AGENDA",
    "STR_FIRST_LABEL_HISTORICAL_PRICES",
    "STR_FIRST_LABEL_PRIMARY_OFFERS",
    "STR_FIRST_LABEL_PROGRAMS",
    "STR_FIRST_LABEL_SECONDARY_MARKET",
    "STR_FIRST_LABEL_STOCK",
    "STR_FIRST_LABEL_STOCK_TO_MATURE",
]
