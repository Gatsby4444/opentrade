import StatusBadge from './StatusBadge';

function fmt(val, d = 2) {
  if (val == null) return '--';
  return Number(val).toFixed(d);
}

export default function VolatilitySection({ data }) {
  if (!data) return null;
  const v = data.volatility;
  if (!v) return null;

  return (
    <div className="card">
      <div className="section-title">
        Volatility
        <StatusBadge value={data.volatility_state} />
      </div>

      <div className="metric-row">
        <span className="metric-label">ATR (14)</span>
        <span className="metric-value">{fmt(v.atr)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">ATR Percentile</span>
        <span className="metric-value" style={{
          color: v.atr_percentile >= 75 ? 'var(--yellow)' : v.atr_percentile <= 25 ? 'var(--accent)' : undefined
        }}>
          {fmt(v.atr_percentile, 0)}%
        </span>
      </div>
      <div className="metric-row">
        <span className="metric-label">True Range</span>
        <span className="metric-value">{fmt(v.true_range)}</span>
      </div>

      <div className="separator" />

      <div className="metric-row">
        <span className="metric-label">BB Upper</span>
        <span className="metric-value">{fmt(v.bb_upper)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">BB Mid</span>
        <span className="metric-value">{fmt(v.bb_mid)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">BB Lower</span>
        <span className="metric-value">{fmt(v.bb_lower)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">BB Bandwidth</span>
        <span className="metric-value">{fmt(v.bb_bandwidth, 3)}</span>
      </div>

      <div className="separator" />

      <div className="metric-row">
        <span className="metric-label">KC Upper</span>
        <span className="metric-value">{fmt(v.kc_upper)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">KC Mid</span>
        <span className="metric-value">{fmt(v.kc_mid)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">KC Lower</span>
        <span className="metric-value">{fmt(v.kc_lower)}</span>
      </div>

      <div className="separator" />

      <div className="metric-row">
        <span className="metric-label">Compression</span>
        <StatusBadge value={data.compression_state} />
      </div>
    </div>
  );
}
