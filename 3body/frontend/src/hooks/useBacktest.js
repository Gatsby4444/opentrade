import { useState, useCallback } from 'react';

const API = 'http://localhost:8000';

export function useBacktest() {
  const [runs, setRuns] = useState([]);
  const [report, setReport] = useState(null);
  const [trades, setTrades] = useState([]);
  const [shadowTrades, setShadowTrades] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const fetchRuns = useCallback(async () => {
    try {
      const res = await fetch(`${API}/backtest/list`);
      const data = await res.json();
      setRuns(data);
    } catch (err) {
      console.error('Failed to fetch backtest list:', err);
    }
  }, []);

  const runBacktest = useCallback(async (config) => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API}/backtest/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config),
      });
      const data = await res.json();
      const runId = data.id;

      // Poll until completed
      let attempts = 0;
      while (attempts < 120) {
        await new Promise(r => setTimeout(r, 2000));
        const pollRes = await fetch(`${API}/backtest/${runId}`);
        const pollData = await pollRes.json();

        if (pollData.status === 'completed') {
          setReport(pollData);
          await fetchRuns();
          setLoading(false);
          return pollData;
        }
        if (pollData.status === 'failed') {
          setError(pollData.error || 'Backtest failed');
          setLoading(false);
          return null;
        }
        attempts++;
      }
      setError('Backtest timed out');
      setLoading(false);
      return null;
    } catch (err) {
      setError(err.message);
      setLoading(false);
      return null;
    }
  }, [fetchRuns]);

  const fetchReport = useCallback(async (runId) => {
    try {
      const res = await fetch(`${API}/backtest/${runId}`);
      const data = await res.json();
      setReport(data);
      return data;
    } catch (err) {
      console.error('Failed to fetch report:', err);
    }
  }, []);

  const fetchTrades = useCallback(async (runId) => {
    try {
      const [activeRes, shadowRes] = await Promise.all([
        fetch(`${API}/backtest/${runId}/trades`),
        fetch(`${API}/backtest/${runId}/shadow-trades`),
      ]);
      const activeData = await activeRes.json();
      const shadowData = await shadowRes.json();
      setTrades(activeData.trades || []);
      setShadowTrades(shadowData.trades || []);
    } catch (err) {
      console.error('Failed to fetch trades:', err);
    }
  }, []);

  const compareRuns = useCallback(async (idA, idB) => {
    try {
      const res = await fetch(`${API}/backtest/${idA}/compare/${idB}`);
      return await res.json();
    } catch (err) {
      console.error('Failed to compare:', err);
      return null;
    }
  }, []);

  return {
    runs, report, trades, shadowTrades, loading, error,
    fetchRuns, runBacktest, fetchReport, fetchTrades, compareRuns,
  };
}
