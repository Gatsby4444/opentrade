"""Binance combined WebSocket stream for ticker + klines."""

import asyncio
import json
import logging
import time

import websockets

from backend.config import (
    COMBINED_STREAM_URL,
    WS_RECONNECT_DELAY_BASE,
    WS_RECONNECT_DELAY_MAX,
)
from backend.models.market_state import TickerData

logger = logging.getLogger(__name__)


class BinanceStream:
    """Manages a single combined WebSocket connection to Binance."""

    def __init__(self, market_cache, on_candle_closed=None, on_tick=None):
        self.market_cache = market_cache
        self.on_candle_closed = on_candle_closed  # async callback(timeframe)
        self.on_tick = on_tick  # sync callback(price, timestamp)
        self.ticker: TickerData = TickerData(
            price=0.0, change_pct=0.0, volume_instant=0.0, timestamp=0
        )
        self._running = False
        self._task: asyncio.Task | None = None

    async def start(self):
        self._running = True
        self._task = asyncio.create_task(self._connect_loop())

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    # ------------------------------------------------------------------
    # Connection loop with exponential backoff
    # ------------------------------------------------------------------
    async def _connect_loop(self):
        delay = WS_RECONNECT_DELAY_BASE
        while self._running:
            try:
                logger.info("Connecting to Binance WebSocket…")
                async with websockets.connect(
                    COMBINED_STREAM_URL, ping_interval=20, ping_timeout=10
                ) as ws:
                    logger.info("Binance WebSocket connected")
                    delay = WS_RECONNECT_DELAY_BASE  # reset on success
                    await self._listen(ws)
            except (
                websockets.ConnectionClosed,
                websockets.InvalidStatusCode,
                OSError,
            ) as exc:
                logger.warning("WebSocket disconnected: %s", exc)
            except asyncio.CancelledError:
                return
            except Exception:
                logger.exception("Unexpected WebSocket error")

            if self._running:
                logger.info("Reconnecting in %.1fs…", delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, WS_RECONNECT_DELAY_MAX)

    # ------------------------------------------------------------------
    # Message handler
    # ------------------------------------------------------------------
    async def _listen(self, ws):
        async for raw in ws:
            try:
                msg = json.loads(raw)
                stream = msg.get("stream", "")
                data = msg.get("data", {})

                if "@ticker" in stream:
                    self._handle_ticker(data)
                elif "@kline_" in stream:
                    await self._handle_kline(data)
            except Exception:
                logger.exception("Error processing message")

    def _handle_ticker(self, data: dict):
        self.ticker = TickerData(
            price=float(data.get("c", 0)),
            change_pct=float(data.get("P", 0)),
            volume_instant=float(data.get("v", 0)),
            timestamp=int(data.get("E", time.time() * 1000)),
        )
        # Fire tick callback for SL/TP monitoring
        if self.on_tick and self.ticker.price > 0:
            self.on_tick(self.ticker.price, self.ticker.timestamp)

    async def _handle_kline(self, data: dict):
        k = data.get("k", {})
        timeframe = k.get("i", "")
        is_closed = k.get("x", False)

        self.market_cache.update_candle(timeframe, k, is_closed)

        if is_closed and self.on_candle_closed:
            await self.on_candle_closed(timeframe)
