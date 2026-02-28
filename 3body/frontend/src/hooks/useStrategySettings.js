import { useState, useCallback } from 'react';

const API = 'http://localhost:8000';

export function useStrategySettings() {
  const [settings, setSettings] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [saved, setSaved] = useState(false);

  const fetchSettings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API}/strategy-settings`);
      const data = await res.json();
      setSettings(data);
    } catch (err) {
      setError('Failed to load settings');
      console.error('Failed to fetch strategy settings:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  const updateSettings = useCallback(async (partial) => {
    setLoading(true);
    setError(null);
    setSaved(false);
    try {
      const res = await fetch(`${API}/strategy-settings`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(partial),
      });
      if (!res.ok) throw new Error(`PUT failed: ${res.status}`);
      await res.json();

      // Coherence check: refetch from GET to confirm persistence
      const verifyRes = await fetch(`${API}/strategy-settings`);
      if (!verifyRes.ok) throw new Error(`GET verify failed: ${verifyRes.status}`);
      const verified = await verifyRes.json();

      // Validate that every changed field was actually persisted
      for (const [key, value] of Object.entries(partial)) {
        if (verified[key] !== value) {
          throw new Error(`Field "${key}" not persisted: expected ${value}, got ${verified[key]}`);
        }
      }

      setSettings(verified);
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
      return verified;
    } catch (err) {
      setError('Failed to save settings');
      console.error('Failed to update settings:', err);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  const resetSettings = useCallback(async () => {
    setLoading(true);
    setError(null);
    setSaved(false);
    try {
      const res = await fetch(`${API}/strategy-settings/reset`, { method: 'POST' });
      if (!res.ok) throw new Error(`POST reset failed: ${res.status}`);
      await res.json();

      // Coherence check: refetch from GET to confirm reset
      const verifyRes = await fetch(`${API}/strategy-settings`);
      if (!verifyRes.ok) throw new Error(`GET verify failed: ${verifyRes.status}`);
      const verified = await verifyRes.json();

      setSettings(verified);
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
      return verified;
    } catch (err) {
      setError('Failed to reset settings');
      console.error('Failed to reset settings:', err);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  return { settings, loading, error, saved, fetchSettings, updateSettings, resetSettings };
}
