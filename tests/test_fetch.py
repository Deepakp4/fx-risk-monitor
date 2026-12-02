import numpy as np
import pandas as pd
import pytest

from src.fetch import (
    derive_crosses,
    ecb_currencies_needed,
    normalise_yfinance,
    parse_ecb_csv,
)

ECB_CSV = """KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE,OBS_STATUS
EXR.D.GBP.EUR.SP00.A,D,GBP,EUR,SP00,A,2026-11-26,0.84,A
EXR.D.GBP.EUR.SP00.A,D,GBP,EUR,SP00,A,2026-11-27,0.85,A
EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-11-26,1.08,A
EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-11-27,1.10,A
"""


def test_currencies_needed_skips_eur() -> None:
    assert ecb_currencies_needed(["GBPUSD", "EURUSD", "AUDNZD"]) == ["AUD", "GBP", "NZD", "USD"]


def test_parse_ecb_csv_makes_one_column_per_currency() -> None:
    wide = parse_ecb_csv(ECB_CSV)
    assert list(wide.columns) == ["GBP", "USD"]
    assert wide.loc["2026-11-26", "USD"] == 1.08


def test_cross_via_eur_matches_hand_calculation() -> None:
    wide = parse_ecb_csv(ECB_CSV)
    out = derive_crosses(wide, ["GBPUSD", "EURUSD", "EURGBP"]).set_index(["pair", "date"])
    # GBPUSD = USD per EUR / GBP per EUR = 1.08 / 0.84
    assert out.loc[("GBPUSD", pd.Timestamp("2026-11-26")), "close"] == pytest.approx(1.08 / 0.84)
    # EURUSD is just the USD rate itself
    assert out.loc[("EURUSD", pd.Timestamp("2026-11-27")), "close"] == pytest.approx(1.10)
    assert (out["source"] == "ecb").all()


def test_cross_skips_days_where_one_leg_is_missing() -> None:
    wide = parse_ecb_csv(ECB_CSV)
    wide.loc[pd.Timestamp("2026-11-27"), "GBP"] = np.nan
    out = derive_crosses(wide, ["GBPUSD"])
    assert list(out["date"]) == [pd.Timestamp("2026-11-26")]


def test_normalise_yfinance_long_format() -> None:
    idx = pd.to_datetime(["2026-11-30", "2026-12-01"])
    cols = pd.MultiIndex.from_product([["Close", "Open"], ["GBPUSD=X", "USDJPY=X"]])
    raw = pd.DataFrame(
        [[1.30, 150.0, 1.29, 149.0], [1.31, np.nan, 1.30, 150.5]], index=idx, columns=cols
    )
    out = normalise_yfinance(raw, ["GBPUSD", "USDJPY"])
    assert list(out.columns) == ["date", "pair", "source", "close"]
    # USDJPY's NaN day is dropped, GBPUSD keeps both days
    assert out.groupby("pair").size().to_dict() == {"GBPUSD": 2, "USDJPY": 1}
    assert out.loc[out["pair"] == "GBPUSD", "close"].tolist() == [1.30, 1.31]
