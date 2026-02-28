import { useState, useEffect, useCallback, useRef } from 'react';

const API = 'http://localhost:8000';

export function useLiveTrade() {
  const [position, setPosition] = useState(null);
  const [trades, setTrades] = useState([]);
  const [loading, setLoading] = useState(false);
  const intervalRef = useRef(null);

  const fetchPosition = useCallback(async () => {
    try {
      const res = await fetch(`${API}/live-position`);
      const data = await res.json();
      setPosition(data.position || null);
    } catch (err) {
      console.error('Failed to fetch position:', err);
    }
  }, []);

  const fetchTrades = useCallback(async () => {
    try {
      const res = await fetch(`${API}/trades/recent?limit=50`);
      const data = await res.json();
      setTrades(data.trades || []);
    } catch (err) {
      console.error('Failed to fetch trades:', err);
    }
  }, []);

  const closePosition = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(`${API}/position/close`, { method: 'POST' });
      if (res.ok) {
        setPosition(null);
        await fetchTrades();
      }
    } catch (err) {
      console.error('Failed to close position:', err);
    } finally {
      setLoading(false);
    }
  }, [fetchTrades]);

  // Conditional polling: 1s if position active, 5s otherwise
  useEffect(() => {
    fetchPosition();
    fetchTrades();

    const interval = position ? 1000 : 5000;

    if (intervalRef.current) clearInterval(intervalRef.current);
    intervalRef.current = setInterval(fetchPosition, interval);

    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [position !== null]); // re-setup when position presence changes

  return { position, trades, loading, closePosition, refreshTrades: fetchTrades };
}
