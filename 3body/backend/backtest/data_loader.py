"""Load and prepare historical OHLCV data for backtesting."""

import logging

import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = {"timestamp", "open", "high", "low", "close", "volume"}

# Binance raw klines CSV column order (12 columns, no header)
_BINANCE_RAW_COLUMNS = [
    "open_time", "open", "high", "low", "close", "volume",
    "close_time", "quote_volume", "num_trades",
    "taker_buy_base", "taker_buy_quote", "ignore",
]

# Column name aliases → canonical name
_COLUMN_ALIASES = {
    "open_time": "timestamp",
    "opentime": "timestamp",
    "time": "timestamp",
    "date": "timestamp",
    "ts": "timestamp",
}


class DataLoader:
    """Loads 1m OHLCV from CSV and resamples to 5m.

    Accepts:
    - Clean format: timestamp,open,high,low,close,volume
    - Binance raw format: 12-column headerless CSV
    - Binance header format: open_time,open,high,low,close,volume,...
    """

    @staticmethod
    def load_csv(path: str) -> pd.DataFrame:
        """Load and normalize an OHLCV CSV to standard format.

        Auto-detects Binance raw format (no header, 12 columns).
        Maps column aliases (open_time → timestamp).
        Converts microsecond timestamps to milliseconds if needed.
        Returns DataFrame with columns: timestamp, open, high, low, close, volume.
        """
        df = pd.read_csv(path, header="infer")

        # --- Detect headerless Binance raw CSV ---
        # If the first column name looks numeric, the file has no header.
        first_col = str(df.columns[0])
        if first_col.replace(".", "").replace("-", "").isdigit():
            logger.info("Detected headerless CSV, assuming Binance raw klines format")
            df = pd.read_csv(path, header=None)
            if len(df.columns) >= 12:
                df.columns = _BINANCE_RAW_COLUMNS[: len(df.columns)]
            elif len(df.columns) >= 6:
                df.columns = ["timestamp", "open", "high", "low", "close", "volume"][
                    : len(df.columns)
                ]
            else:
                raise ValueError(
                    f"Headerless CSV has only {len(df.columns)} columns, need at least 6"
                )

        # --- Lowercase all column names ---
        df.columns = [c.strip().lower() for c in df.columns]

        # --- Apply aliases ---
        df.rename(columns=_COLUMN_ALIASES, inplace=True)

        # --- Check required columns ---
        missing = REQUIRED_COLUMNS - set(df.columns)
        if missing:
            raise ValueError(
                f"CSV missing required columns after mapping: {missing}. "
                f"Available: {list(df.columns)}"
            )

        # --- Keep only what we need ---
        df = df[["timestamp", "open", "high", "low", "close", "volume"]].copy()

        # --- Numeric casting ---
        for col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        df = df.dropna(subset=list(REQUIRED_COLUMNS))
        df["timestamp"] = df["timestamp"].astype(int)

        # --- Detect microsecond timestamps and convert to milliseconds ---
        # Millisecond epoch for 2020-01-01 = 1577836800000 (13 digits)
        # Microsecond epoch for 2020-01-01 = 1577836800000000 (16 digits)
        if len(df) > 0 and df["timestamp"].iloc[0] > 1e15:
            logger.info("Detected microsecond timestamps, converting to milliseconds")
            df["timestamp"] = df["timestamp"] // 1000

        # --- Validate timestamp range ---
        # Reasonable range: 2015-01-01 to 2030-01-01 in milliseconds
        MIN_TS_MS = 1_420_070_400_000  # 2015-01-01
        MAX_TS_MS = 1_893_456_000_000  # 2030-01-01
        ts_min, ts_max = df["timestamp"].min(), df["timestamp"].max()
        if ts_min < MIN_TS_MS or ts_max > MAX_TS_MS:
            raise ValueError(
                f"Timestamps out of valid range [{MIN_TS_MS}, {MAX_TS_MS}]: "
                f"found [{ts_min}, {ts_max}]. "
                f"Ensure timestamps are in milliseconds (13 digits, e.g. 1609459200000)."
            )

        # --- Validate prices > 0 ---
        for col in ("open", "high", "low", "close"):
            if (df[col] <= 0).any():
                n_bad = (df[col] <= 0).sum()
                raise ValueError(f"Found {n_bad} rows with {col} <= 0")

        # --- Sort, deduplicate ---
        df = df.sort_values("timestamp").reset_index(drop=True)
        before = len(df)
        df = df.drop_duplicates(subset=["timestamp"]).reset_index(drop=True)
        if len(df) < before:
            logger.info("Removed %d duplicate timestamps", before - len(df))

        if len(df) < 2:
            raise ValueError(f"CSV must contain at least 2 rows, got {len(df)}")

        logger.info(
            "Loaded %d rows from %s (ts range: %d → %d)",
            len(df), path, df["timestamp"].iloc[0], df["timestamp"].iloc[-1],
        )
        return df

    @staticmethod
    def resample_5m(df_1m: pd.DataFrame) -> pd.DataFrame:
        """Resample 1m candles to 5m using standard OHLCV aggregation.

        Groups by floor(timestamp / 300_000) * 300_000.
        """
        df = df_1m.copy()
        df["group_ts"] = (df["timestamp"] // 300_000) * 300_000

        agg = df.groupby("group_ts").agg(
            timestamp=("group_ts", "first"),
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            volume=("volume", "sum"),
        ).reset_index(drop=True)

        agg["timestamp"] = agg["timestamp"].astype(int)
        return agg

    @staticmethod
    def resample_generic(df_1m: pd.DataFrame, interval_minutes: int) -> pd.DataFrame:
        """Resample 1m candles to any interval using standard OHLCV aggregation.

        Groups by floor(timestamp / interval_ms) * interval_ms.
        """
        ms = interval_minutes * 60_000
        df = df_1m.copy()
        df["group_ts"] = (df["timestamp"] // ms) * ms

        agg = df.groupby("group_ts").agg(
            timestamp=("group_ts", "first"),
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            volume=("volume", "sum"),
        ).reset_index(drop=True)

        agg["timestamp"] = agg["timestamp"].astype(int)
        return agg

    @staticmethod
    def get_1m_subcandles(df_1m: pd.DataFrame, bar_5m_ts: int) -> pd.DataFrame:
        """Return the 1m candles belonging to a specific 5m bar.

        A 5m bar at timestamp T contains 1m candles in [T, T+300_000).
        """
        mask = (df_1m["timestamp"] >= bar_5m_ts) & (
            df_1m["timestamp"] < bar_5m_ts + 300_000
        )
        return df_1m.loc[mask].reset_index(drop=True)
