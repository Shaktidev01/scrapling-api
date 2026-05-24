from .remoteok import RemoteOKScraper
from .weworkremotely import WeWorkRemotelyScraper
from .arbeitnow import ArbeitnowScraper
from .hn_hiring import HNHiringScraper
from .themuse import TheMuseScraper
from .remotive import RemotiveScraper
from .generic import GenericScraper

SCRAPER_REGISTRY: dict[str, type] = {
    "remoteok": RemoteOKScraper,
    "weworkremotely": WeWorkRemotelyScraper,
    "arbeitnow": ArbeitnowScraper,
    "hn_hiring": HNHiringScraper,
    "themuse": TheMuseScraper,
    "remotive": RemotiveScraper,
}

__all__ = list(SCRAPER_REGISTRY.keys()) + ["GenericScraper", "SCRAPER_REGISTRY"]
