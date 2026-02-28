import { useState, useEffect } from 'react';
import { useStrategySettings } from '../hooks/useStrategySettings';

const SECTIONS = [
  {
    title: 'Regime Detection',
    fields: [
      { key: 'regime_adx_trend', label: 'ADX Trend Threshold', step: 1, min: 10, max: 50 },
      { key: 'regime_adx_weak', label: 'ADX Weak Threshold', step: 1, min: 5, max: 40 },
      { key: 'regime_atr_high_pct', label: 'ATR High Percentile', step: 1, min: 50, max: 95 },
      { key: 'regime_atr_low_pct', label: 'ATR Low Percentile', step: 1, min: 5, max: 50 },
      { key: 'regime_bb_wide', label: 'BB Wide Threshold (ratio)', step: 0.002, min: 0.005, max: 0.1 },
    ],
  },
  {
    title: 'Trend Following',
    fields: [
      { key: 'tf_adx_min', label: 'ADX Minimum', step: 1, min: 10, max: 40 },
      { key: 'tf_atr_sl_mult', label: 'ATR SL Multiplier', step: 0.1, min: 0.5, max: 5 },
      { key: 'tf_atr_tp_mult', label: 'ATR TP Multiplier', step: 0.1, min: 1, max: 8 },
      { key: 'tf_pullback_tolerance', label: 'Pullback Tolerance (%)', step: 0.001, min: 0.001, max: 0.02 },
    ],
  },
  {
    title: 'Mean Reversion',
    fields: [
      { key: 'mr_rsi_oversold', label: 'RSI Oversold', step: 1, min: 15, max: 45 },
      { key: 'mr_rsi_overbought', label: 'RSI Overbought', step: 1, min: 55, max: 85 },
      { key: 'mr_atr_sl_mult', label: 'ATR SL Multiplier', step: 0.1, min: 0.5, max: 4 },
      { key: 'mr_bb_proximity', label: 'BB Proximity (%)', step: 0.001, min: 0.001, max: 0.01 },
    ],
  },
  {
    title: 'Breakout Volatility',
    fields: [
      { key: 'bv_atr_sl_mult', label: 'ATR SL Multiplier', step: 0.1, min: 0.5, max: 4 },
      { key: 'bv_atr_tp_mult', label: 'ATR TP Multiplier', step: 0.1, min: 1, max: 6 },
      {
        key: 'bv_compression_mode', label: 'Compression Mode', type: 'select',
        options: [
          { value: 'bb_inside_kc', label: 'BB inside KC (strict)' },
          { value: 'bandwidth_percentile', label: 'Bandwidth Percentile (relaxed)' },
        ],
      },
      { key: 'bv_compression_lookback', label: 'Compression Lookback (bars)', step: 1, min: 1, max: 20, isInt: true },
    ],
  },
  {
    title: 'Trading',
    fields: [
      { key: 'cooldown_bars', label: 'Cooldown Bars', step: 1, min: 0, max: 20, isInt: true },
    ],
  },
  {
    title: 'Quant Engine V1',
    fields: [
      { key: 'enable_structure_engine', label: 'Enable Structure Engine', type: 'toggle' },
      { key: 'htf_alignment_required', label: 'HTF Alignment Required', type: 'toggle' },
      { key: 'context_filter_enabled', label: 'Context Filter', type: 'toggle' },
      { key: 'max_trades_per_day', label: 'Max Trades / Day', step: 1, min: 1, max: 20, isInt: true },
    ],
  },
  {
    title: 'Trailing Stop',
    fields: [
      { key: 'trailing_stop_enabled', label: 'Enable Trailing Stop', type: 'toggle' },
      { key: 'trailing_atr_trigger', label: 'ATR Trigger', step: 0.1, min: 0.5, max: 5 },
      { key: 'trailing_atr_distance', label: 'ATR Distance', step: 0.1, min: 0.1, max: 3 },
      { key: 'breakeven_atr_trigger', label: 'Break-Even ATR Trigger', step: 0.1, min: 0.3, max: 3 },
    ],
  },
  {
    title: 'Trend Structure V1',
    fields: [
      { key: 'ts_atr_sl_mult', label: 'ATR SL Multiplier', step: 0.1, min: 0.5, max: 5 },
      { key: 'ts_atr_tp_mult', label: 'ATR TP Multiplier', step: 0.1, min: 1, max: 8 },
    ],
  },
];

function SettingsField({ field, value, onChange }) {
  if (field.type === 'toggle') {
    return (
      <label style={{ fontSize: 11, display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8, cursor: 'pointer' }}>
        <input
          type="checkbox"
          checked={!!value}
          onChange={e => onChange(field.key, e.target.checked)}
        />
        <span style={{ opacity: 0.7 }}>{field.label}</span>
      </label>
    );
  }

  if (field.type === 'select') {
    return (
      <label style={{ fontSize: 11, display: 'block', marginBottom: 8 }}>
        <span style={{ opacity: 0.7 }}>{field.label}</span>
        <select
          value={value || ''}
          onChange={e => onChange(field.key, e.target.value)}
          style={{ display: 'block', width: '100%', padding: '4px 8px', marginTop: 2, fontSize: 11 }}
        >
          {field.options.map(opt => (
            <option key={opt.value} value={opt.value}>{opt.label}</option>
          ))}
        </select>
      </label>
    );
  }

  return (
    <label style={{ fontSize: 11, display: 'block', marginBottom: 8 }}>
      <span style={{ opacity: 0.7 }}>{field.label}</span>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 2 }}>
        <input
          type="number"
          step={field.step}
          min={field.min}
          max={field.max}
          value={value ?? ''}
          onChange={e => {
            const raw = e.target.value.replace(',', '.');
            const v = field.isInt ? parseInt(raw, 10) : parseFloat(raw);
            if (!isNaN(v) && v >= field.min && v <= field.max) onChange(field.key, v);
          }}
          style={{ width: 100, padding: '4px 8px', fontSize: 11 }}
        />
        <span style={{ fontSize: 10, opacity: 0.4 }}>
          [{field.min} - {field.max}]
        </span>
      </div>
    </label>
  );
}

const API = 'http://localhost:8000';

export default function SettingsPage() {
  const { settings, loading, error, saved, fetchSettings, updateSettings, resetSettings } = useStrategySettings();
  const [form, setForm] = useState({});
  const [dirty, setDirty] = useState(false);
  const [rerunStatus, setRerunStatus] = useState(null);

  useEffect(() => { fetchSettings(); }, [fetchSettings]);

  useEffect(() => {
    if (settings) {
      setForm({ ...settings });
      setDirty(false);
    }
  }, [settings]);

  const handleChange = (key, value) => {
    setForm(prev => ({ ...prev, [key]: value }));
    setDirty(true);
  };

  const handleSave = async () => {
    // Only send changed fields
    const changes = {};
    for (const [key, value] of Object.entries(form)) {
      if (settings && settings[key] !== value) {
        changes[key] = value;
      }
    }
    if (Object.keys(changes).length > 0) {
      await updateSettings(changes);
      setDirty(false);
    }
  };

  const handleReset = async () => {
    if (window.confirm('Reset all strategy settings to defaults?')) {
      await resetSettings();
      setDirty(false);
    }
  };

  const handleApplyAndRerun = async () => {
    // 1. Save current settings first
    if (dirty) await handleSave();

    // 2. Get the last backtest run to re-use its CSV/config
    setRerunStatus('loading');
    try {
      const listRes = await fetch(`${API}/backtest/list`);
      const runs = await listRes.json();
      if (!runs || runs.length === 0) {
        setRerunStatus('no_runs');
        setTimeout(() => setRerunStatus(null), 3000);
        return;
      }
      const lastRun = runs[0];

      // 3. Get its config
      const reportRes = await fetch(`${API}/backtest/${lastRun.id}`);
      const report = await reportRes.json();
      const cfg = report.config;
      if (!cfg || !cfg.csv_path) {
        setRerunStatus('no_config');
        setTimeout(() => setRerunStatus(null), 3000);
        return;
      }

      // 4. Re-run with same CSV but new settings (applied via settings cache)
      const runRes = await fetch(`${API}/backtest/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          csv_path: cfg.csv_path,
          initial_balance: cfg.initial_balance,
          capital_per_trade: cfg.capital_per_trade,
          fee_rate_pct: cfg.fee_rate_pct,
          slippage_pct: cfg.slippage_pct,
          min_rr: cfg.min_rr,
          leverage: cfg.leverage,
        }),
      });
      const result = await runRes.json();
      setRerunStatus(`started:${result.id}`);
      setTimeout(() => setRerunStatus(null), 5000);
    } catch (err) {
      console.error('Re-run failed:', err);
      setRerunStatus('error');
      setTimeout(() => setRerunStatus(null), 3000);
    }
  };

  if (loading && !settings) {
    return <div style={{ padding: 20, opacity: 0.5 }}>Loading settings...</div>;
  }

  return (
    <div style={{ padding: '10px 0' }}>
      <div className="card" style={{ padding: 14, marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
          <div>
            <div style={{ fontSize: 13, fontWeight: 600 }}>Strategy & Regime Settings</div>
            <div style={{ fontSize: 10, opacity: 0.5, marginTop: 2 }}>
              Changes apply immediately to live trading and future backtests
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            {saved && <span style={{ color: 'var(--green)', fontSize: 11 }}>Saved</span>}
            {error && <span style={{ color: 'var(--red)', fontSize: 11 }}>{error}</span>}
            <button
              onClick={handleApplyAndRerun}
              disabled={loading || rerunStatus === 'loading'}
              style={{ padding: '4px 12px', fontSize: 11, border: '1px solid var(--border)', borderRadius: 4, cursor: 'pointer' }}
              title="Save settings and re-run the last backtest with new settings"
            >
              {rerunStatus === 'loading' ? 'Re-running...' : 'Apply & Re-run'}
            </button>
            <button
              onClick={handleReset}
              style={{ padding: '4px 12px', fontSize: 11, opacity: 0.7 }}
            >
              Reset Defaults
            </button>
            <button
              onClick={handleSave}
              disabled={!dirty || loading}
              style={{
                padding: '6px 18px', fontSize: 12, fontWeight: 600,
                background: dirty ? 'var(--accent)' : 'transparent',
                color: dirty ? '#fff' : 'inherit',
                border: '1px solid var(--border)',
                borderRadius: 4,
                cursor: dirty ? 'pointer' : 'default',
                opacity: dirty ? 1 : 0.5,
              }}
            >
              {loading ? 'Saving...' : 'Save'}
            </button>
          </div>
        </div>

        {rerunStatus && rerunStatus.startsWith('started:') && (
          <div style={{ fontSize: 11, color: 'var(--green)', marginBottom: 8 }}>
            Backtest started (ID: {rerunStatus.split(':')[1].slice(0, 8)}...) — check Backtest tab for results
          </div>
        )}
        {rerunStatus === 'no_runs' && (
          <div style={{ fontSize: 11, color: 'var(--red)', marginBottom: 8 }}>
            No previous backtest found. Run one from the Backtest tab first.
          </div>
        )}
        {rerunStatus === 'error' && (
          <div style={{ fontSize: 11, color: 'var(--red)', marginBottom: 8 }}>
            Re-run failed. Check console for details.
          </div>
        )}
        {settings && (
          <div style={{ fontSize: 10, opacity: 0.4, marginBottom: 10 }}>
            Version: {settings.updated_at ? new Date(settings.updated_at * 1000).toLocaleString() : 'default'}
          </div>
        )}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: 14 }}>
        {SECTIONS.map(section => (
          <div key={section.title} className="card" style={{ padding: 14 }}>
            <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 10, borderBottom: '1px solid var(--border)', paddingBottom: 6 }}>
              {section.title}
            </div>
            {section.fields.map(field => (
              <SettingsField
                key={field.key}
                field={field}
                value={form[field.key]}
                onChange={handleChange}
              />
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}
