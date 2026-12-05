"""테스트용 가짜 yfinance 응답 만들기."""
from __future__ import annotations

import numpy as np
import pandas as pd


def fake_download(closes: dict[str, list[float]], volumes: dict[str, list[float]] | None = None,
                  end: str = "2026-12-04") -> pd.DataFrame:
    """yf.download(group_by="ticker") 모양의 DataFrame. 각 목록의 마지막 값이 end 날짜다."""
    n = max(len(v) for v in closes.values())
    index = pd.bdate_range(end=end, periods=n)
    frames = {}
    for ticker, values in closes.items():
        pad = [np.nan] * (n - len(values))
        vol = (volumes or {}).get(ticker, [1000.0] * len(values))
        vpad = [np.nan] * (n - len(vol))
        frames[(ticker, "Close")] = pd.Series(pad + list(values), index=index, dtype=float)
        frames[(ticker, "Volume")] = pd.Series(vpad + list(vol), index=index, dtype=float)
    df = pd.DataFrame(frames)
    df.columns = pd.MultiIndex.from_tuples(df.columns)
    return df
