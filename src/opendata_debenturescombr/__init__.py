"""opendata-debenturescombr package."""

from importlib.metadata import PackageNotFoundError, version

from .average_term import URL_AVERAGE_TERM, read_average_term
from .characteristics import URL_CHARACTERISTICS, URL_CHARACTERISTICS_PRIVATE, read_characteristics
from .conversions_swaps import URL_CONVERSIONS_SWAPS, read_conversions_swaps
from .event_unit_prices import URL_EVENT_UNIT_PRICES, read_event_unit_prices
from .events_agenda import URL_EVENTS_AGENDA, read_events_agenda
from .historical_prices import URL_HISTORICAL_PRICES, read_historical_prices
from .participants import (
    URL_AGENTES_FIDUCIARIOS,
    URL_BANCOS_MANDATARIOS,
    URL_COORDENADORES,
    URL_INSTITUICOES_DEPOSITARIAS,
    read_agentes_fiduciarios,
    read_bancos_mandatarios,
    read_coordenadores,
    read_instituicoes_depositarias,
)
from .primary_offers import URL_PRIMARY_OFFERS, read_primary_offers
from .primary_placement import (
    URL_DISTRIBUTION_PROGRAMS,
    URL_PLACEMENT_COMMISSION,
    URL_PLACEMENT_DESTINATION,
    read_distribution_programs,
    read_placement_commission,
    read_placement_destination,
)
from .register_exits import (
    URL_EARLY_MATURITIES,
    URL_EXCLUDED_REGISTRATIONS,
    read_early_maturities,
    read_excluded_registrations,
)
from .register_history import (
    URL_DAILY_JOURNAL,
    URL_DEFAULTS,
    URL_RENEGOTIATIONS,
    read_daily_journal,
    read_defaults,
    read_renegotiations,
)
from .secondary_market import URL_SECONDARY_MARKET, read_secondary_market
from .stock_by import URL_STOCK_BY, read_stock_by
from .stock_exports import read_stock_by_asset, read_stock_by_period
from .stock_to_mature import URL_STOCK_TO_MATURE, read_stock_to_mature


try:
    __version__ = version("opendata-debenturescombr")
except PackageNotFoundError:  # pragma: no cover - source tree without an installed dist
    __version__ = "0.0.0"


__all__ = [
    "__version__",
    "read_agentes_fiduciarios",
    "read_average_term",
    "read_bancos_mandatarios",
    "read_characteristics",
    "read_conversions_swaps",
    "read_coordenadores",
    "read_daily_journal",
    "read_defaults",
    "read_distribution_programs",
    "read_early_maturities",
    "read_event_unit_prices",
    "read_events_agenda",
    "read_excluded_registrations",
    "read_historical_prices",
    "read_instituicoes_depositarias",
    "read_placement_commission",
    "read_placement_destination",
    "read_primary_offers",
    "read_renegotiations",
    "read_secondary_market",
    "read_stock_by",
    "read_stock_by_asset",
    "read_stock_by_period",
    "read_stock_to_mature",
    "URL_AGENTES_FIDUCIARIOS",
    "URL_AVERAGE_TERM",
    "URL_BANCOS_MANDATARIOS",
    "URL_CHARACTERISTICS",
    "URL_CHARACTERISTICS_PRIVATE",
    "URL_CONVERSIONS_SWAPS",
    "URL_COORDENADORES",
    "URL_DAILY_JOURNAL",
    "URL_DEFAULTS",
    "URL_DISTRIBUTION_PROGRAMS",
    "URL_EARLY_MATURITIES",
    "URL_EVENT_UNIT_PRICES",
    "URL_EVENTS_AGENDA",
    "URL_EXCLUDED_REGISTRATIONS",
    "URL_HISTORICAL_PRICES",
    "URL_INSTITUICOES_DEPOSITARIAS",
    "URL_PLACEMENT_COMMISSION",
    "URL_PLACEMENT_DESTINATION",
    "URL_PRIMARY_OFFERS",
    "URL_RENEGOTIATIONS",
    "URL_SECONDARY_MARKET",
    "URL_STOCK_BY",
    "URL_STOCK_TO_MATURE",
]
