import httpx
import pytest

from sales_analytics import fx


def test_normalize_currency_code():
    assert fx.normalize_currency_code(" usd ") == "USD"
    for bad in ["US", "USDT", "U$D", "123"]:
        with pytest.raises(ValueError):
            fx.normalize_currency_code(bad)


def test_fetch_parses_awesomeapi_payload(monkeypatch):
    def fake_get(url, timeout):
        assert url.endswith("/USD-BRL")
        return httpx.Response(
            200, json={"USDBRL": {"bid": "5.4321"}}, request=httpx.Request("GET", url)
        )

    monkeypatch.setattr(fx.httpx, "get", fake_get)
    rate = fx._fetch_from_api("USD")
    assert (rate.base_currency, rate.quote_currency, rate.rate) == ("USD", "BRL", 5.4321)


def test_rate_is_cached_within_ttl(monkeypatch):
    calls = []

    def fake_fetch(currency):
        calls.append(currency)
        return fx.FxRate(currency, "BRL", 5.0, fetched_at=fx.time.time())

    monkeypatch.setattr(fx, "_fetch_from_api", fake_fetch)
    first = fx.get_rate("usd")
    second = fx.get_rate("USD")

    assert calls == ["USD"]
    assert first.from_cache is False
    assert second.from_cache is True
    assert second.rate == 5.0


def test_falls_back_to_stale_cache_when_api_fails(monkeypatch):
    monkeypatch.setattr(fx, "_CACHE_TTL_SECONDS", 0)  # every cached value is expired
    monkeypatch.setattr(fx, "_fetch_from_api", lambda c: fx.FxRate(c, "BRL", 5.0, fetched_at=0.0))
    fx.get_rate("EUR")

    def failing(currency):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(fx, "_fetch_from_api", failing)
    rate = fx.get_rate("EUR")
    assert rate.rate == 5.0
    assert rate.from_cache is True
    assert rate.stale is True


def test_raises_when_api_fails_without_cache(monkeypatch):
    def failing(currency):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(fx, "_fetch_from_api", failing)
    with pytest.raises(fx.FxUnavailableError):
        fx.get_rate("GBP")
