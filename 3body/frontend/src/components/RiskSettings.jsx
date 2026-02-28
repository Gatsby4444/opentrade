import { useState, useEffect } from 'react';

export default function RiskSettings({ settings, onSave, loading }) {
  const [form, setForm] = useState({
    capital_per_trade_usd: 100,
    fee_rate_percent: 0.04,
    slippage_percent: 0.01,
    min_rr: 1.5,
    max_one_position: true,
    allow_trade_if_profit_gt_fees: true,
    leverage: 1,
  });
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (settings) setForm(settings);
  }, [settings]);

  const handleChange = (field, value) => {
    setForm(prev => ({ ...prev, [field]: value }));
    setSaved(false);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    const result = await onSave(form);
    if (result) setSaved(true);
  };

  return (
    <div className="card">
      <div className="section-title">Risk Settings</div>

      {saved && <div className="alert alert-success">Settings saved</div>}

      <form onSubmit={handleSave}>
        <div className="form-group">
          <label className="form-label">Capital per Trade (USD)</label>
          <input
            className="form-input"
            type="number"
            step="1"
            min="1"
            value={form.capital_per_trade_usd}
            onChange={e => handleChange('capital_per_trade_usd', parseFloat(e.target.value) || 0)}
          />
        </div>

        <div className="form-group">
          <label className="form-label">Fee Rate (%)</label>
          <input
            className="form-input"
            type="number"
            step="0.001"
            min="0"
            value={form.fee_rate_percent}
            onChange={e => handleChange('fee_rate_percent', parseFloat(e.target.value) || 0)}
          />
        </div>

        <div className="form-group">
          <label className="form-label">Slippage (%)</label>
          <input
            className="form-input"
            type="number"
            step="0.001"
            min="0"
            value={form.slippage_percent}
            onChange={e => handleChange('slippage_percent', parseFloat(e.target.value) || 0)}
          />
        </div>

        <div className="form-group">
          <label className="form-label">Leverage</label>
          <input
            className="form-input"
            type="number"
            step="1"
            min="1"
            value={form.leverage}
            onChange={e => handleChange('leverage', parseFloat(e.target.value) || 1)}
          />
        </div>

        <div className="form-group">
          <label className="form-label">Minimum R:R</label>
          <input
            className="form-input"
            type="number"
            step="0.1"
            min="0.1"
            value={form.min_rr}
            onChange={e => handleChange('min_rr', parseFloat(e.target.value) || 0)}
          />
        </div>

        <div className="form-group">
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={form.max_one_position}
              onChange={e => handleChange('max_one_position', e.target.checked)}
            />
            <span className="form-label" style={{ margin: 0 }}>Max 1 position at a time</span>
          </label>
        </div>

        <div className="form-group">
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={form.allow_trade_if_profit_gt_fees}
              onChange={e => handleChange('allow_trade_if_profit_gt_fees', e.target.checked)}
            />
            <span className="form-label" style={{ margin: 0 }}>Require profit &gt; fees</span>
          </label>
        </div>

        <button className="form-btn form-btn-primary" type="submit" disabled={loading}>
          Save Settings
        </button>
      </form>
    </div>
  );
}
