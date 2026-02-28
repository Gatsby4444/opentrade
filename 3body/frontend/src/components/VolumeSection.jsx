import StatusBadge from './StatusBadge';

function fmt(val, d = 2) {
  if (val == null) return '--';
  return Number(val).toFixed(d);
}

function fmtLarge(val) {
  if (val == null) return '--';
  const n = Number(val);
  if (Math.abs(n) >= 1e9) return (n / 1e9).toFixed(2) + 'B';
  if (Math.abs(n) >= 1e6) return (n / 1e6).toFixed(2) + 'M';
  if (Math.abs(n) >= 1e3) return (n / 1e3).toFixed(1) + 'K';
  return n.toFixed(2);
}

export default function VolumeSection({ data }) {
  if (!data) return null;
  const v = data.volume;
  if (!v) return null;

  return (
    <div className="card">
      <div className="section-title">
        Volume
        <StatusBadge value={data.volume_state} />
      </div>

      <div className="metric-row">
        <span className="metric-label">Volume</span>
        <span className="metric-value">{fmtLarge(v.volume)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">Vol MA (20)</span>
        <span className="metric-value">{fmtLarge(v.volume_ma20)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">Relative Vol</span>
        <span className="metric-value" style={{
          color: v.relative_volume >= 2 ? 'var(--yellow)' : v.relative_volume <= 0.5 ? 'var(--text-muted)' : undefined
        }}>
          {fmt(v.relative_volume)}x
        </span>
      </div>
      {v.volume_spike != null && (
        <div className="metric-row">
          <span className="metric-label">Spike</span>
          <span className="metric-value value-warn">{fmt(v.volume_spike)}x</span>
        </div>
      )}

      <div className="separator" />

      <div className="metric-row">
        <span className="metric-label">VWAP</span>
        <span className="metric-value value-accent">{fmt(v.vwap)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">OBV</span>
        <span className="metric-value">{fmtLarge(v.obv)}</span>
      </div>
    </div>
  );
}
