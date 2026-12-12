"""
Integration with the AwesomeAPI exchange-rate service (economia.awesomeapi.com.br):
public, free and keyless. Used both by the /sales/summary/fx route and by the
standalone fx-demo CLI, through the same get_rate() function, so the
cache/fallback logic is not duplicated.
"""

import logging
import os
import re
import threading
import time
from dataclasses import dataclass, replace

import httpx

logger = logging.getLogger(__name__)

_BASE_URL = os.getenv("FX_API_URL", "https://economia.awesomeapi.com.br/json/last")
_TIMEOUT_SECONDS = float(os.getenv("FX_TIMEOUT_SECONDS", "5"))
_CACHE_TTL_SECONDS = float(os.getenv("FX_CACHE_TTL_SECONDS", "300"))

_CURRENCY_CODE_PATTERN = re.compile(r"[A-Za-z]{3}")


class FxUnavailableError(RuntimeError):
    """The external API failed and there is no cached rate to fall back on."""


@dataclass
class FxRate:
    base_currency: str
    quote_currency: str
    rate: float
    fetched_at: float  # time.time() of when the rate was fetched from the API
    from_cache: bool = False
    stale: bool = False


# Per-process in-memory cache: {currency: FxRate}. A Lock because FastAPI runs
# sync routes in separate threads: without it, two concurrent requests could
# read/write the dict at the same time.
_cache_lock = threading.Lock()
_cache: dict[str, FxRate] = {}


def normalize_currency_code(currency: str) -> str:
    currency = currency.strip().upper()
    if not _CURRENCY_CODE_PATTERN.fullmatch(currency):
        raise ValueError(f"invalid currency code: '{currency}'. Use a 3-letter ISO code, e.g. USD.")
    return currency


def _fetch_from_api(currency: str) -> FxRate:
    pair = f"{currency}-BRL"
    response = httpx.get(f"{_BASE_URL}/{pair}", timeout=_TIMEOUT_SECONDS)
    response.raise_for_status()
    data = response.json()

    rate = float(data[pair.replace("-", "")]["bid"])
    return FxRate(base_currency=currency, quote_currency="BRL", rate=rate, fetched_at=time.time())


def get_rate(currency: str) -> FxRate:
    """
    Returns the currency->BRL rate. Uses a cache with a configurable TTL
    (FX_CACHE_TTL_SECONDS, default 5 min) so the API is not hit on every call:
    AwesomeAPI is free but still rate-limited. If the external API fails and a
    cached rate exists (even expired), it is reused as a fallback, flagged as
    stale.
    """
    currency = normalize_currency_code(currency)

    with _cache_lock:
        cached = _cache.get(currency)
        if cached and (time.time() - cached.fetched_at) < _CACHE_TTL_SECONDS:
            return replace(cached, from_cache=True)

    try:
        fx_rate = _fetch_from_api(currency)
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        logger.warning("Failed to fetch the %s rate from the external API: %s", currency, exc)
        with _cache_lock:
            cached = _cache.get(currency)
        if cached is None:
            raise FxUnavailableError(
                f"Could not get the {currency} exchange rate and there is no cached value."
            ) from exc
        return replace(cached, from_cache=True, stale=True)

    with _cache_lock:
        _cache[currency] = fx_rate
    return fx_rate
