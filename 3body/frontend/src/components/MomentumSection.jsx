function fmt(val, d = 2) {
  if (val == null) return '--';
  return Number(val).toFixed(d);
}

function rsiColor(val) {
  if (val == null) return undefined;
  if (val >= 70) return 'var(--red)';
  if (val <= 30) return 'var(--green)';
  return undefined;
}

function rsiTag(val) {
  if (val == null) return '';
  if (val >= 70) return ' OB';
  if (val <= 30) return ' OS';
  return '';
}

export default function MomentumSection({ data }) {
  if (!data) return null;
  const m = data.momentum;
  if (!m) return null;

  return (
    <div className="card">
      <div className="section-title">Momentum</div>

      <div className="metric-row">
        <span className="metric-label">RSI (14)</span>
        <span className="metric-value" style={{ color: rsiColor(m.rsi14) }}>
          {fmt(m.rsi14)}{rsiTag(m.rsi14)}
        </span>
      </div>
      <div className="metric-row">
        <span className="metric-label">RSI (7)</span>
        <span className="metric-value" style={{ color: rsiColor(m.rsi7) }}>
          {fmt(m.rsi7)}{rsiTag(m.rsi7)}
        </span>
      </div>

      <div className="separator" />

      <div className="metric-row">
        <span className="metric-label">Stoch %K</span>
        <span className="metric-value" style={{ color: rsiColor(m.stoch_k) }}>
          {fmt(m.stoch_k)}
        </span>
      </div>
      <div className="metric-row">
        <span className="metric-label">Stoch %D</span>
        <span className="metric-value" style={{ color: rsiColor(m.stoch_d) }}>
          {fmt(m.stoch_d)}
        </span>
      </div>

      <div className="separator" />

      <div className="metric-row">
        <span className="metric-label">MACD</span>
        <span className="metric-value" style={{
          color: m.macd > 0 ? 'var(--green)' : m.macd < 0 ? 'var(--red)' : undefined
        }}>
          {fmt(m.macd)}
        </span>
      </div>
      <div className="metric-row">
        <span className="metric-label">Signal</span>
        <span className="metric-value">{fmt(m.macd_signal)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">Histogram</span>
        <span className="metric-value" style={{
          color: m.macd_hist > 0 ? 'var(--green)' : m.macd_hist < 0 ? 'var(--red)' : undefined
        }}>
          {fmt(m.macd_hist)}
        </span>
      </div>

      <div className="separator" />

      <div className="metric-row">
        <span className="metric-label">Momentum (10)</span>
        <span className="metric-value" style={{
          color: m.momentum > 0 ? 'var(--green)' : m.momentum < 0 ? 'var(--red)' : undefined
        }}>
          {fmt(m.momentum)}
        </span>
      </div>
      <div className="metric-row">
        <span className="metric-label">CCI (14)</span>
        <span className="metric-value" style={{
          color: m.cci > 100 ? 'var(--red)' : m.cci < -100 ? 'var(--green)' : undefined
        }}>
          {fmt(m.cci)}
        </span>
      </div>
    </div>
  );
}
