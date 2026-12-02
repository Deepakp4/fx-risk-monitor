"""Fetch daily FX rates from two free, independent sources.

1. yfinance (Yahoo Finance): a market close for each pair, quoted directly.
2. ECB euro reference rates: every currency is published against EUR once a day
   (around 14:15 CET). Non-EUR pairs such as GBPUSD are derived "via EUR":

       GBPUSD = (USD per EUR) / (GBP per EUR)

Both fetchers return the same long format: date, pair, source, close.
The network calls are kept thin; the parsing and maths are separate functions
so the tests can check them without the internet.
"""

from __future__ import annotations

import io
import time
from datetime import date

import pandas as pd
import requests

YF_SOURCE = "yfinance"
ECB_SOURCE = "ecb"

ECB_URL = "https://data-api.ecb.europa.eu/service/data/EXR/D.{currencies}.EUR.SP00.A"
HTTP_TIMEOUT_SECONDS = 30
MAX_ATTEMPTS = 4


def split_pair(pair: str) -> tuple[str, str]:
    """'GBPUSD' -> ('GBP', 'USD')."""
    return pair[:3], pair[3:]


def _with_retries(action, what: str):  # type: ignore[no-untyped-def]
    """Run action(); on failure wait 2, 4, 8 seconds and try again.

    Free sources rate-limit or blip now and then, so one failure should not kill the run.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return action()
        except Exception as exc:  # noqa: BLE001 - we re-raise after the last attempt
            if attempt == MAX_ATTEMPTS:
                raise RuntimeError(f"{what} failed after {MAX_ATTEMPTS} attempts: {exc}") from exc
            wait = 2**attempt
            print(f"  {what} failed ({exc}); retrying in {wait}s")
            time.sleep(wait)


# ---------------------------------------------------------------- yfinance


def yf_ticker(pair: str) -> str:
    """Yahoo's ticker for an FX pair, e.g. GBPUSD -> 'GBPUSD=X'."""
    return f"{pair}=X"


def normalise_yfinance(raw: pd.DataFrame, pairs: list[str]) -> pd.DataFrame:
    """Turn a yf.download() result into the long format.

    yf.download with several tickers returns columns like ('Close', 'GBPUSD=X').
    We keep only the Close column for each pair and drop empty days.
    """
    closes = raw["Close"]
    if isinstance(closes, pd.Series):  # a single ticker comes back as a Series
        closes = closes.to_frame(yf_ticker(pairs[0]))

    frames = []
    for pair in pairs:
        ticker = yf_ticker(pair)
        if ticker not in closes.columns:
            continue
        s = closes[ticker].dropna()
        frames.append(
            pd.DataFrame(
                {
                    # Yahoo dates can carry a timezone; we only want the calendar date.
                    "date": pd.to_datetime(s.index).tz_localize(None).normalize(),
                    "pair": pair,
                    "source": YF_SOURCE,
                    "close": s.to_numpy(dtype=float),
                }
            )
        )
    if not frames:
        return pd.DataFrame(columns=["date", "pair", "source", "close"])
    return pd.concat(frames, ignore_index=True)


def fetch_yfinance(pairs: list[str], start: date, end: date) -> pd.DataFrame:
    """Daily closes from Yahoo Finance for start..end (both inclusive)."""
    import yfinance as yf  # imported here so tests and offline runs don't need it loaded

    tickers = [yf_ticker(p) for p in pairs]
    # yfinance's `end` is exclusive, so ask for one extra day.
    end_exclusive = pd.Timestamp(end) + pd.Timedelta(days=1)

    def download() -> pd.DataFrame:
        raw = yf.download(
            tickers,
            start=pd.Timestamp(start).strftime("%Y-%m-%d"),
            end=end_exclusive.strftime("%Y-%m-%d"),
            interval="1d",
            auto_adjust=False,
            progress=False,
            threads=False,
        )
        if raw is None or raw.empty:
            raise RuntimeError("yfinance returned no data")
        return raw

    raw = _with_retries(download, "yfinance download")
    out = normalise_yfinance(raw, pairs)
    # Keep strictly inside the window (Yahoo sometimes adds an extra edge row).
    mask = (out["date"] >= pd.Timestamp(start)) & (out["date"] <= pd.Timestamp(end))
    return out.loc[mask].reset_index(drop=True)


# --------------------------------------------------------------------- ECB


def ecb_currencies_needed(pairs: list[str]) -> list[str]:
    """Every non-EUR currency that appears in the pairs (EUR is the ECB's base)."""
    needed: set[str] = set()
    for pair in pairs:
        needed.update(c for c in split_pair(pair) if c != "EUR")
    return sorted(needed)


def parse_ecb_csv(text: str) -> pd.DataFrame:
    """Parse the ECB API's CSV into a wide table: index=date, one column per currency.

    Each value is "units of that currency per 1 EUR" (e.g. USD column ~1.08).
    """
    raw = pd.read_csv(io.StringIO(text), usecols=["CURRENCY", "TIME_PERIOD", "OBS_VALUE"])
    raw = raw.dropna(subset=["OBS_VALUE"])
    raw["TIME_PERIOD"] = pd.to_datetime(raw["TIME_PERIOD"])
    wide = raw.pivot(index="TIME_PERIOD", columns="CURRENCY", values="OBS_VALUE")
    wide.index.name = "date"
    wide.columns.name = None
    return wide.sort_index()


def derive_crosses(per_eur: pd.DataFrame, pairs: list[str]) -> pd.DataFrame:
    """Build each pair from 'per EUR' rates.

    BASEQUOTE = (QUOTE per EUR) / (BASE per EUR), with EUR per EUR = 1.
    Example: per EUR, USD=1.08 and GBP=0.84, so GBPUSD = 1.08 / 0.84 = 1.2857.
    A day is only produced if both legs have a value that day.
    """
    table = per_eur.copy()
    table["EUR"] = 1.0
    frames = []
    for pair in pairs:
        base, quote = split_pair(pair)
        s = (table[quote] / table[base]).dropna()
        frames.append(
            pd.DataFrame({"date": s.index, "pair": pair, "source": ECB_SOURCE, "close": s.to_numpy()})
        )
    return pd.concat(frames, ignore_index=True)


def fetch_ecb(pairs: list[str], start: date, end: date) -> pd.DataFrame:
    """ECB reference rates for start..end, turned into the requested pairs."""
    currencies = ecb_currencies_needed(pairs)
    url = ECB_URL.format(currencies="+".join(currencies))
    params = {
        "startPeriod": pd.Timestamp(start).strftime("%Y-%m-%d"),
        "endPeriod": pd.Timestamp(end).strftime("%Y-%m-%d"),
        "format": "csvdata",
    }

    def download() -> str:
        resp = requests.get(url, params=params, timeout=HTTP_TIMEOUT_SECONDS)
        resp.raise_for_status()
        return resp.text

    text = _with_retries(download, "ECB download")
    per_eur = parse_ecb_csv(text)
    missing = set(currencies) - set(per_eur.columns)
    if missing:
        raise RuntimeError(f"ECB response is missing currencies: {sorted(missing)}")
    return derive_crosses(per_eur, pairs)
