"""opendata-debenturescombr package."""

from importlib.metadata import PackageNotFoundError, version

from .characteristics import URL_CHARACTERISTICS, URL_CHARACTERISTICS_PRIVATE, read_characteristics
from .secondary_market import URL_SECONDARY_MARKET, read_secondary_market


try:
    __version__ = version("opendata-debenturescombr")
except PackageNotFoundError:  # pragma: no cover - source tree without an installed dist
    __version__ = "0.0.0"


__all__ = [
    "__version__",
    "read_characteristics",
    "read_secondary_market",
    "URL_CHARACTERISTICS",
    "URL_CHARACTERISTICS_PRIVATE",
    "URL_SECONDARY_MARKET",
]
