# 3body Trading Engine

Quantitative trading engine for BTCUSDT scalping and day trading.

## Step 1 — Data Engine + Indicators + Dashboard

Real-time market data from Binance, technical indicator computation on closed candles, and a live dashboard.

## Architecture

```
backend/
  main.py              → FastAPI app entry point
  config.py            → Centralized configuration
  data/
    binance_stream.py  → WebSocket connection to Binance
    market_cache.py    → In-memory OHLCV buffer (1000 candles/TF)
  indicators/
    indicator_engine.py → All indicator computations
  models/
    market_state.py    → Pydantic data models
  api/
    routes.py          → REST + WebSocket endpoints

frontend/              → React dashboard (Vite)
```

## Setup

### Backend

```bash
# Create virtual environment (Python 3.12 required)
python3 -m venv venv

# Activate (Windows Git Bash)
source venv/Scripts/activate

# Install dependencies
pip install -r backend/requirements.txt

# Start the server (from project root)
python -m uvicorn backend.main:app --reload
```

The API runs on `http://localhost:8000`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The dashboard runs on `http://localhost:5173`.

## API Endpoints

| Endpoint | Description |
|---|---|
| `GET /health` | System status and uptime |
| `GET /market-state?timeframe=5m` | Full MarketState for a timeframe |
| `WS /ws/market-data` | Live ticker + market state updates |

## Timeframes

1m, 5m, 15m, 1h — indicators are only recalculated when a candle closes.

## Indicators

- **Trend**: EMA 9/20/50/100/200, SMA 200, EMA200 slope, ADX, +DI/-DI
- **Volatility**: ATR, ATR percentile, Bollinger Bands, Keltner Channel, compression flag
- **Momentum**: RSI 14/7, Stochastic, MACD + histogram, Momentum, CCI
- **Volume**: Volume MA20, relative volume, spike ratio, VWAP, OBV
- **Structure**: Highest high/lowest low (20), range, breakout flags, distances to EMA200/VWAP
