function fmt(val) {
  if (val == null) return '--';
  return Number(val).toFixed(2);
}

function valColor(price, ref) {
  if (price == null || ref == null) return undefined;
  return price > ref ? 'var(--green)' : 'var(--red)';
}

export default function TrendSection({ data, price }) {
  if (!data) return null;
  const t = data.trend;
  if (!t) return null;

  const emas = [
    { label: 'EMA 9', value: t.ema9 },
    { label: 'EMA 20', value: t.ema20 },
    { label: 'EMA 50', value: t.ema50 },
    { label: 'EMA 100', value: t.ema100 },
    { label: 'EMA 200', value: t.ema200 },
    { label: 'SMA 200', value: t.sma200 },
  ];

  return (
    <div className="card">
      <div className="section-title">Trend</div>

      {emas.map(({ label, value }) => (
        <div className="metric-row" key={label}>
          <span className="metric-label">{label}</span>
          <span className="metric-value" style={{ color: valColor(price, value) }}>
            {fmt(value)}
          </span>
        </div>
      ))}

      <div className="metric-row">
        <span className="metric-label">EMA200 Slope</span>
        <span className="metric-value" style={{
          color: t.ema200_slope > 0 ? 'var(--green)' : t.ema200_slope < 0 ? 'var(--red)' : undefined
        }}>
          {t.ema200_slope != null ? fmt(t.ema200_slope) : '--'}
        </span>
      </div>

      <div className="separator" />

      <div className="metric-row">
        <span className="metric-label">ADX (14)</span>
        <span className="metric-value" style={{
          color: t.adx >= 25 ? 'var(--green)' : t.adx >= 20 ? 'var(--yellow)' : 'var(--text-muted)'
        }}>
          {fmt(t.adx)}
        </span>
      </div>
      <div className="metric-row">
        <span className="metric-label">+DI</span>
        <span className="metric-value value-up">{fmt(t.plus_di)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">-DI</span>
        <span className="metric-value value-down">{fmt(t.minus_di)}</span>
      </div>
    </div>
  );
}
