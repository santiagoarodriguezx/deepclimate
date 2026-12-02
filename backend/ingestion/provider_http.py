"""Shared per-host request pacing and bounded retry for ingestion connectors."""

import datetime
import email.utils
import random
import threading
import time
from urllib.parse import urlsplit

import httpx


_HOST_MIN_INTERVAL_SECONDS = {
    "siata.gov.co": 0.5,
    "api.open-meteo.com": 0.5,
    "power.larc.nasa.gov": 0.5,
    "s3-radaresideam.s3.us-east-1.amazonaws.com": 0.25,
}
_DEFAULT_MIN_INTERVAL_SECONDS = 0.25
_next_request_at: dict[str, float] = {}
_pacing_lock = threading.Lock()


def pace_provider_request(url: str) -> None:
    """Space calls to the same provider within this process; this is not a global quota."""
    host = (urlsplit(url).hostname or "").lower()
    if not host:
        raise ValueError("La URL del proveedor debe incluir un host.")
    interval = _HOST_MIN_INTERVAL_SECONDS.get(host, _DEFAULT_MIN_INTERVAL_SECONDS)
    with _pacing_lock:
        now = time.monotonic()
        allowed_at = _next_request_at.get(host, now)
        delay = max(0.0, allowed_at - now)
        _next_request_at[host] = max(now, allowed_at) + interval
    if delay:
        time.sleep(delay)


def _retry_after_seconds(header: str | None) -> float | None:
    if not header:
        return None
    try:
        return max(0.0, min(60.0, float(header)))
    except ValueError:
        try:
            retry_at = email.utils.parsedate_to_datetime(header)
        except (TypeError, ValueError, OverflowError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=datetime.timezone.utc)
        delay = (retry_at - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
        return max(0.0, min(60.0, delay))


def provider_retry_delay(attempt: int, retry_after: str | None = None) -> float:
    provider_delay = _retry_after_seconds(retry_after)
    if provider_delay is not None:
        return provider_delay
    base = min(8.0, 0.5 * (2 ** attempt))
    return base * random.uniform(0.8, 1.2)


def paced_get(
    url: str,
    *,
    params: dict | None = None,
    timeout: float = 20.0,
    attempts: int = 3,
) -> httpx.Response:
    """GET with host pacing, Retry-After support, and bounded transient retries."""
    max_attempts = max(1, min(5, int(attempts)))
    for attempt in range(max_attempts):
        pace_provider_request(url)
        try:
            response = httpx.get(url, params=params, timeout=timeout, follow_redirects=True)
        except httpx.HTTPError:
            if attempt + 1 == max_attempts:
                raise
            time.sleep(provider_retry_delay(attempt))
            continue
        if response.status_code == 429 or response.status_code >= 500:
            if attempt + 1 < max_attempts:
                delay = provider_retry_delay(attempt, response.headers.get("Retry-After"))
                response.close()
                time.sleep(delay)
                continue
        response.raise_for_status()
        return response
    raise RuntimeError("La solicitud al proveedor terminó sin respuesta utilizable.")
