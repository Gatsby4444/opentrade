function fmt(val) {
  if (val == null) return '--';
  return Number(val).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export default function WalletInfo({ wallet }) {
  if (!wallet) {
    return (
      <div className="card">
        <div className="section-title">Wallet</div>
        <p style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>
          No wallet initialized. Use the form below to set an initial balance.
        </p>
      </div>
    );
  }

  return (
    <div className="card">
      <div className="section-title">Wallet</div>

      <div className="metric-row">
        <span className="metric-label">Total Equity</span>
        <span className="metric-value" style={{ fontSize: '1rem', fontWeight: 700 }}>
          ${fmt(wallet.balance_total)}
        </span>
      </div>
      <div className="metric-row">
        <span className="metric-label">Available</span>
        <span className="metric-value value-up">${fmt(wallet.balance_available)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">Reserved</span>
        <span className="metric-value">${fmt(wallet.balance_reserved)}</span>
      </div>
      <div className="metric-row">
        <span className="metric-label">Open Position</span>
        {wallet.has_open_position
          ? <span className="badge badge-warn">Active</span>
          : <span className="badge badge-neutral">None</span>
        }
      </div>
    </div>
  );
}
