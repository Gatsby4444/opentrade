"""In-memory cache for OHLCV candle data per timeframe."""

import logging
import pandas as pd
import httpx

from backend.config import (
    BINANCE_KLINES_ENDPOINT,
    SYMBOL,
    TIMEFRAMES,
    BUFFER_SIZE,
)

logger = logging.getLogger(__name__)


class MarketCache:
    """Holds DataFrames of OHLCV candles per timeframe with a rolling buffer."""

    def __init__(self):
        self.candles: dict[str, pd.DataFrame] = {}
        self.needs_recalc: dict[str, bool] = {tf: False for tf in TIMEFRAMES}

    # ------------------------------------------------------------------
    # Bootstrap from REST
    # ------------------------------------------------------------------
    async def init_from_rest(self):
        """Fetch historical klines from Binance REST API for all timeframes."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            for tf in TIMEFRAMES:
                try:
                    resp = await client.get(
                        BINANCE_KLINES_ENDPOINT,
                        params={
                            "symbol": SYMBOL,
                            "interval": tf,
                            "limit": BUFFER_SIZE,
                        },
                    )
                    resp.raise_for_status()
                    raw = resp.json()
                    df = self._parse_klines(raw)
                    self.candles[tf] = df
                    self.needs_recalc[tf] = True
                    logger.info(
                        "Loaded %d candles for %s %s", len(df), SYMBOL, tf
                    )
                except Exception:
                    logger.exception("Failed to load candles for %s", tf)
                    self.candles[tf] = self._empty_df()

    # ------------------------------------------------------------------
    # Live updates
    # ------------------------------------------------------------------
    def update_candle(
        self, timeframe: str, candle: dict, is_closed: bool
    ) -> None:
        """Update the latest candle or append a new closed candle."""
        if timeframe not in self.candles:
            self.candles[timeframe] = self._empty_df()

        df = self.candles[timeframe]
        ts = int(candle["t"])
        row = {
            "timestamp": ts,
            "open": float(candle["o"]),
            "high": float(candle["h"]),
            "low": float(candle["l"]),
            "close": float(candle["c"]),
            "volume": float(candle["v"]),
        }

        if len(df) > 0 and df.iloc[-1]["timestamp"] == ts:
            # Update in-place (same candle still open)
            for col, val in row.items():
                df.at[df.index[-1], col] = val
        else:
            # New candle
            new_row = pd.DataFrame([row])
            self.candles[timeframe] = pd.concat(
                [df, new_row], ignore_index=True
            )

        if is_closed:
            # Trim buffer
            if len(self.candles[timeframe]) > BUFFER_SIZE:
                self.candles[timeframe] = (
                    self.candles[timeframe]
                    .iloc[-BUFFER_SIZE:]
                    .reset_index(drop=True)
                )
            self.needs_recalc[timeframe] = True

    def get_dataframe(self, timeframe: str) -> pd.DataFrame:
        return self.candles.get(timeframe, self._empty_df())

    def consume_recalc(self, timeframe: str) -> bool:
        """Return True if recalc is needed and reset the flag."""
        if self.needs_recalc.get(timeframe, False):
            self.needs_recalc[timeframe] = False
            return True
        return False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _parse_klines(raw: list) -> pd.DataFrame:
        rows = []
        for k in raw:
            rows.append(
                {
                    "timestamp": int(k[0]),
                    "open": float(k[1]),
                    "high": float(k[2]),
                    "low": float(k[3]),
                    "close": float(k[4]),
                    "volume": float(k[5]),
                }
            )
        return pd.DataFrame(rows)

    @staticmethod
    def _empty_df() -> pd.DataFrame:
        return pd.DataFrame(
            columns=["timestamp", "open", "high", "low", "close", "volume"]
        )
