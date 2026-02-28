import { useState, useEffect, useCallback, useRef } from 'react';

const API = 'http://localhost:8000';

export function useStrategyStats() {
  const [regime, setRegime] = useState(null);
  const [stats, setStats] = useState({});
  const [activeStrategy, setActiveStrategy] = useState(null);
  const [shadowPositions, setShadowPositions] = useState({});
  const [shadowTrades, setShadowTrades] = useState([]);
  const intervalsRef = useRef([]);

  const fetchRegime = useCallback(async () => {
    try {
      const res = await fetch(`${API}/regime-state`);
      const data = await res.json();
      setRegime(data.regime ? data : null);
    } catch (err) {
      console.error('Failed to fetch regime:', err);
    }
  }, []);

  const fetchStats = useCallback(async () => {
    try {
      const res = await fetch(`${API}/strategy-stats`);
      const data = await res.json();
      setStats(data.stats || {});
      setActiveStrategy(data.active_strategy || null);
    } catch (err) {
      console.error('Failed to fetch stats:', err);
    }
  }, []);

  const fetchShadowPositions = useCallback(async () => {
    try {
      const res = await fetch(`${API}/shadow/positions`);
      const data = await res.json();
      setShadowPositions(data.positions || {});
    } catch (err) {
      console.error('Failed to fetch shadow positions:', err);
    }
  }, []);

  const fetchShadowTrades = useCallback(async (strategyId = null, limit = 100) => {
    try {
      const params = new URLSearchParams({ limit: String(limit) });
      if (strategyId) params.set('strategy_id', strategyId);
      const res = await fetch(`${API}/shadow/trades?${params}`);
      const data = await res.json();
      setShadowTrades(data.trades || []);
    } catch (err) {
      console.error('Failed to fetch shadow trades:', err);
    }
  }, []);

  useEffect(() => {
    fetchRegime();
    fetchStats();
    fetchShadowPositions();
    fetchShadowTrades();

    const i1 = setInterval(fetchRegime, 5000);
    const i2 = setInterval(fetchStats, 10000);
    const i3 = setInterval(fetchShadowPositions, 2000);
    intervalsRef.current = [i1, i2, i3];

    return () => intervalsRef.current.forEach(clearInterval);
  }, [fetchRegime, fetchStats, fetchShadowPositions, fetchShadowTrades]);

  return {
    regime, stats, activeStrategy, shadowPositions,
    shadowTrades, fetchShadowTrades,
  };
}
