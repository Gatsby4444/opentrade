import { useState } from 'react';

export default function RiskTester({ onValidate, loading }) {
  const [form, setForm] = useState({
    direction: 'LONG',
    entry_price: '',
    stop_price: '',
    take_profit_price: '',
  });
  const [result, setResult] = useState(null);

  const handleChange = (field, value) => {
    setForm(prev => ({ ...prev, [field]: value }));
    setResult(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const plan = {
      direction: form.direction,
      entry_price: parseFloat(form.entry_price),
      stop_price: parseFloat(form.stop_price),
      take_profit_price: parseFloat(form.take_profit_price),
    };
    if (!plan.entry_price || !plan.stop_price || !plan.take_profit_price) return;
    const res = await onValidate(plan);
    if (res) setResult(res);
  };

  return (
    <div className="card">
      <div className="section-title">Risk Engine Test</div>

      <form onSubmit={handleSubmit}>
        <div className="form-group">
          <label className="form-label">Direction</label>
          <select
            className="form-select"
            value={form.direction}
            onChange={e => handleChange('direction', e.target.value)}
          >
            <option value="LONG">LONG</option>
            <option value="SHORT">SHORT</option>
          </select>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 10 }}>
          <div className="form-group">
            <label className="form-label">Entry</label>
            <input
              className="form-input"
              type="number"
              step="0.01"
              placeholder="50000"
              value={form.entry_price}
              onChange={e => handleChange('entry_price', e.target.value)}
            />
          </div>
          <div className="form-group">
            <label className="form-label">Stop</label>
            <input
              className="form-input"
              type="number"
              step="0.01"
              placeholder="49000"
              value={form.stop_price}
              onChange={e => handleChange('stop_price', e.target.value)}
            />
          </div>
          <div className="form-group">
            <label className="form-label">Take Profit</label>
            <input
              className="form-input"
              type="number"
              step="0.01"
              placeholder="52000"
              value={form.take_profit_price}
              onChange={e => handleChange('take_profit_price', e.target.value)}
            />
          </div>
        </div>

        <button className="form-btn form-btn-primary" type="submit" disabled={loading}>
          Validate
        </button>
      </form>

      {result && (
        <div style={{ marginTop: 14 }}>
          {result.approved ? (
            <div>
              <div className="alert alert-success" style={{ fontWeight: 600 }}>Approved</div>
              {result.order_plan && (
                <>
                  <div className="metric-row">
                    <span className="metric-label">Direction</span>
                    <span className="metric-value">{result.order_plan.direction}</span>
                  </div>
                  <div className="metric-row">
                    <span className="metric-label">Size</span>
                    <span className="metric-value">{result.order_plan.size_units}</span>
                  </div>
                  <div className="metric-row">
                    <span className="metric-label">Notional</span>
                    <span className="metric-value">${result.order_plan.notional_usd}</span>
                  </div>
                  <div className="metric-row">
                    <span className="metric-label">R:R</span>
                    <span className="metric-value value-up">{result.order_plan.risk_reward}</span>
                  </div>
                  <div className="metric-row">
                    <span className="metric-label">Fees Est.</span>
                    <span className="metric-value">${result.order_plan.fees_estimated}</span>
                  </div>
                  <div className="metric-row">
                    <span className="metric-label">Risk/unit</span>
                    <span className="metric-value value-down">{result.order_plan.risk_per_unit}</span>
                  </div>
                  <div className="metric-row">
                    <span className="metric-label">Reward/unit</span>
                    <span className="metric-value value-up">{result.order_plan.reward_per_unit}</span>
                  </div>
                </>
              )}
            </div>
          ) : (
            <div>
              <div className="alert alert-error" style={{ fontWeight: 600 }}>Rejected</div>
              <ul style={{ paddingLeft: 16, fontSize: '0.78rem', color: 'var(--red)' }}>
                {result.rejection_reasons.map((r, i) => (
                  <li key={i} style={{ marginBottom: 4 }}>{r}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
