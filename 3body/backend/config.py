"""Centralized configuration for the 3body trading engine."""

SYMBOL = "BTCUSDT"
SYMBOL_LOWER = SYMBOL.lower()

TIMEFRAMES = ["1m", "5m", "15m", "1h"]
BUFFER_SIZE = 1000

# Binance endpoints
BINANCE_WS_BASE = "wss://stream.binance.com:9443"
BINANCE_REST_BASE = "https://api.binance.com"
BINANCE_KLINES_ENDPOINT = f"{BINANCE_REST_BASE}/api/v3/klines"

# WebSocket stream names
TICKER_STREAM = f"{SYMBOL_LOWER}@ticker"
KLINE_STREAMS = [f"{SYMBOL_LOWER}@kline_{tf}" for tf in TIMEFRAMES]
ALL_STREAMS = [TICKER_STREAM] + KLINE_STREAMS

COMBINED_STREAM_URL = f"{BINANCE_WS_BASE}/stream?streams=" + "/".join(ALL_STREAMS)

# Reconnection
WS_RECONNECT_DELAY_BASE = 1.0
WS_RECONNECT_DELAY_MAX = 60.0

# API
API_HOST = "0.0.0.0"
API_PORT = 8000
TICKER_BROADCAST_INTERVAL = 0.5  # seconds

# Indicator parameters
EMA_PERIODS = [9, 20, 50, 100, 200]
SMA_PERIODS = [200]
ADX_PERIOD = 14
ATR_PERIOD = 14
ATR_PERCENTILE_WINDOW = 200
BB_PERIOD = 20
BB_STD = 2.0
KC_PERIOD = 20
KC_ATR_MULT = 1.5
RSI_PERIOD = 14
RSI_FAST_PERIOD = 7
STOCH_K = 14
STOCH_D = 3
STOCH_SMOOTH = 3
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
MOM_PERIOD = 10
CCI_PERIOD = 14
VOLUME_MA_PERIOD = 20
STRUCTURE_PERIOD = 20
EMA_SLOPE_LOOKBACK = 5

# Database
import os as _os
_DATA_DIR = _os.path.join(_os.path.dirname(__file__), "data")
DB_PATH = _os.path.join(_DATA_DIR, "3body.db")
DB_URL = f"sqlite:///{DB_PATH}"

# Wallet defaults
DEFAULT_INITIAL_BALANCE = 10000.0

# Risk defaults
DEFAULT_CAPITAL_PER_TRADE = 100.0   # USD fixed per trade
DEFAULT_FEE_RATE = 0.04             # percent (taker)
DEFAULT_SLIPPAGE = 0.01             # percent
DEFAULT_MIN_RR = 1.5                # minimum risk/reward ratio
DEFAULT_LEVERAGE = 1                 # no leverage by default

# Trading loop
MIN_BARS_BETWEEN_TRADES = 1          # cooldown: skip N candles after a trade closes
