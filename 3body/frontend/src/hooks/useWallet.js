import { useState, useEffect, useCallback } from 'react';

const API = 'http://localhost:8000';

export function useWallet() {
  const [wallet, setWallet] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [txCount, setTxCount] = useState(0);
  const [riskSettings, setRiskSettings] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const fetchWallet = useCallback(async () => {
    try {
      const res = await fetch(`${API}/wallet`);
      setWallet(await res.json());
    } catch (e) {
      console.error('Failed to fetch wallet:', e);
    }
  }, []);

  const fetchTransactions = useCallback(async (limit = 200, txType = null) => {
    try {
      let url = `${API}/wallet/transactions?limit=${limit}`;
      if (txType) url += `&tx_type=${txType}`;
      const res = await fetch(url);
      const data = await res.json();
      setTransactions(data.transactions || []);
      setTxCount(data.total_count || 0);
    } catch (e) {
      console.error('Failed to fetch transactions:', e);
    }
  }, []);

  const fetchRiskSettings = useCallback(async () => {
    try {
      const res = await fetch(`${API}/risk-settings`);
      setRiskSettings(await res.json());
    } catch (e) {
      console.error('Failed to fetch risk settings:', e);
    }
  }, []);

  const refreshAll = useCallback(() => {
    fetchWallet();
    fetchTransactions();
    fetchRiskSettings();
  }, [fetchWallet, fetchTransactions, fetchRiskSettings]);

  useEffect(() => { refreshAll(); }, [refreshAll]);

  const apiCall = useCallback(async (url, body) => {
    setError(null);
    setLoading(true);
    try {
      const res = await fetch(`${API}${url}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || 'Request failed');
        return null;
      }
      refreshAll();
      return data;
    } catch (e) {
      setError(e.message);
      return null;
    } finally {
      setLoading(false);
    }
  }, [refreshAll]);

  const initBalance = (amount) => apiCall('/wallet/init', { initial_balance: amount });
  const deposit = (amount, note) => apiCall('/wallet/deposit', { amount, note });
  const withdraw = (amount, note) => apiCall('/wallet/withdraw', { amount, note });
  const updateRiskSettings = (settings) => apiCall('/risk-settings', settings);
  const validateTradePlan = (plan) => apiCall('/risk/validate-tradeplan', plan);

  return {
    wallet,
    transactions,
    txCount,
    riskSettings,
    loading,
    error,
    setError,
    initBalance,
    deposit,
    withdraw,
    updateRiskSettings,
    validateTradePlan,
    fetchTransactions,
    refreshAll,
  };
}
