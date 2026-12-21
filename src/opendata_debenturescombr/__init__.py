"""opendata-debenturescombr package."""

from importlib.metadata import PackageNotFoundError, version

from .characteristics import URL_CHARACTERISTICS, URL_CHARACTERISTICS_PRIVATE, read_characteristics
from .event_unit_prices import URL_EVENT_UNIT_PRICES, read_event_unit_prices
from .events_agenda import URL_EVENTS_AGENDA, read_events_agenda
from .historical_prices import URL_HISTORICAL_PRICES, read_historical_prices
from .primary_offers import URL_PRIMARY_OFFERS, read_primary_offers
from .secondary_market import URL_SECONDARY_MARKET, read_secondary_market
from .stock_to_mature import URL_STOCK_TO_MATURE, read_stock_to_mature


try:
    __version__ = version("opendata-debenturescombr")
except PackageNotFoundError:  # pragma: no cover - source tree without an installed dist
    __version__ = "0.0.0"


__all__ = [
    "__version__",
    "read_characteristics",
    "read_event_unit_prices",
    "read_events_agenda",
    "read_historical_prices",
    "read_primary_offers",
    "read_secondary_market",
    "read_stock_to_mature",
    "URL_CHARACTERISTICS",
    "URL_CHARACTERISTICS_PRIVATE",
    "URL_EVENT_UNIT_PRICES",
    "URL_EVENTS_AGENDA",
    "URL_HISTORICAL_PRICES",
    "URL_PRIMARY_OFFERS",
    "URL_SECONDARY_MARKET",
    "URL_STOCK_TO_MATURE",
]
