import StatusBadge from './StatusBadge';

function fmt(val, decimals = 2) {
  if (val == null) return '--';
  return Number(val).toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export default function PriceHeader({ ticker, state, connected }) {
  const price = ticker?.price ?? state?.last_price ?? 0;
  const changePct = ticker?.change_pct ?? 0;
  const isUp = changePct >= 0;

  return (
    <div className="card">
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span className={`status-dot ${connected ? 'connected' : 'disconnected'}`} />
          <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', fontWeight: 500, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            {connected ? 'Live' : 'Offline'}
          </span>
        </div>
        <span style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-secondary)' }}>
          BTCUSDT
        </span>
      </div>

      <div className="price-main" style={{ color: isUp ? 'var(--green)' : 'var(--red)' }}>
        ${fmt(price)}
      </div>

      <div className="price-meta">
        <div className="price-meta-item">
          24h{' '}
          <span style={{ color: isUp ? 'var(--green)' : 'var(--red)' }}>
            {isUp ? '+' : ''}{fmt(changePct)}%
          </span>
        </div>
        <div className="price-meta-item">
          Vol <span>{ticker?.volume_instant ? `${fmt(ticker.volume_instant, 0)} BTC` : '--'}</span>
        </div>
        {state && (
          <div style={{ display: 'flex', gap: 6 }}>
            <StatusBadge value={state.trend_direction} />
            <StatusBadge value={state.trend_strength} />
          </div>
        )}
      </div>
    </div>
  );
}
