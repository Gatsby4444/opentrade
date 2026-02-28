function fmt(val, d = 2) {
  if (val == null) return '--';
  return Number(val).toFixed(d);
}

export default function StructureSection({ data }) {
  if (!data) return null;
  const s = data.structure;
  if (!s) return null;

  return (
    <div className="card">
      <div className="section-title">Structure</div>

      <div className="metric-row">
        <span className="metric-label">High (20)</span>
        <span className="metric-value value-up">{fmt(s.highest_high_20)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">Low (20)</span>
        <span className="metric-value value-down">{fmt(s.lowest_low_20)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">Range</span>
        <span className="metric-value">{fmt(s.range_size)}</span>
      </div>

      <div className="separator" />

      <div className="metric-row">
        <span className="metric-label">Breakout Up</span>
        {s.breakout_up
          ? <span className="badge badge-up">Break</span>
          : <span className="metric-value" style={{ color: 'var(--text-muted)' }}>--</span>
        }
      </div>
      <div className="metric-row">
        <span className="metric-label">Breakout Down</span>
        {s.breakout_down
          ? <span className="badge badge-down">Break</span>
          : <span className="metric-value" style={{ color: 'var(--text-muted)' }}>--</span>
        }
      </div>

      <div className="separator" />

      <div className="metric-row">
        <span className="metric-label">Dist. EMA200</span>
        <span className="metric-value" style={{
          color: s.dist_ema200 > 0 ? 'var(--green)' : s.dist_ema200 < 0 ? 'var(--red)' : undefined
        }}>
          {s.dist_ema200 != null ? (s.dist_ema200 > 0 ? '+' : '') + fmt(s.dist_ema200) + '%' : '--'}
        </span>
      </div>
      <div className="metric-row">
        <span className="metric-label">Dist. VWAP</span>
        <span className="metric-value" style={{
          color: s.dist_vwap > 0 ? 'var(--green)' : s.dist_vwap < 0 ? 'var(--red)' : undefined
        }}>
          {s.dist_vwap != null ? (s.dist_vwap > 0 ? '+' : '') + fmt(s.dist_vwap) + '%' : '--'}
        </span>
      </div>
    </div>
  );
}
