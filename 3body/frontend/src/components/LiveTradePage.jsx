import { useLiveTrade } from '../hooks/useLiveTrade';
import { fmtPnl, fmtUsd, fmtTs, fmtBtc } from '../utils/formatters';

export default function LiveTradePage() {
  const { position, trades, loading, closePosition } = useLiveTrade();

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* Active Position */}
      <div className="card">
        <div className="section-title">Active Position</div>

        {!position ? (
          <div style={{ color: 'var(--text-muted)', padding: '20px 0', textAlign: 'center' }}>
            No active position
          </div>
        ) : (
          <div>
            <div style={{ display: 'flex', gap: 12, marginBottom: 16, flexWrap: 'wrap' }}>
              <span
                className={`status-badge ${position.direction === 'LONG' ? 'bullish' : 'bearish'}`}
                style={{ fontSize: 14, padding: '4px 12px' }}
              >
                {position.direction}
              </span>
              <span style={{ color: 'var(--text-muted)', fontSize: 12, alignSelf: 'center' }}>
                {position.strategy_id}
              </span>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 12 }}>
              <DataCell label="Entry" value={fmtUsd(position.entry_price)} />
              <DataCell label="Stop" value={fmtUsd(position.stop_price)} color="var(--red)" />
              <DataCell label="Take Profit" value={fmtUsd(position.take_profit_price)} color="var(--green)" />
              <DataCell label="R:R" value={position.risk_reward?.toFixed(2)} />
              <DataCell label="Size" value={fmtBtc(position.size_units)} />
              <DataCell label="Margin" value={fmtUsd(position.margin_required)} />
              <DataCell label="Live Price" value={fmtUsd(position.live_price)} />
              <DataCell
                label="PnL"
                value={position.live_pnl_usd != null ? `${fmtPnl(position.live_pnl_usd)} (${position.live_pnl_pct?.toFixed(2)}%)` : '-'}
                color={position.live_pnl_usd >= 0 ? 'var(--green)' : 'var(--red)'}
              />
            </div>

            <div style={{ marginTop: 16, display: 'flex', gap: 8, alignItems: 'center' }}>
              <button
                className="form-btn"
                style={{ background: 'var(--red)', color: '#fff', border: 'none' }}
                onClick={closePosition}
                disabled={loading}
              >
                {loading ? 'Closing...' : 'Close Position'}
              </button>
              <span style={{ color: 'var(--text-muted)', fontSize: 11 }}>
                Opened {fmtTs(position.open_ts)}
              </span>
            </div>
          </div>
        )}
      </div>

      {/* Recent Trades */}
      <div className="card">
        <div className="section-title">Recent Trades</div>

        {trades.length === 0 ? (
          <div style={{ color: 'var(--text-muted)', padding: '12px 0' }}>
            No trades yet
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Direction</th>
                  <th>Entry</th>
                  <th>Exit</th>
                  <th>PnL</th>
                  <th>Fees</th>
                  <th>Reason</th>
                  <th>Time</th>
                </tr>
              </thead>
              <tbody>
                {trades.map((t, i) => (
                  <tr key={t.trade_id || i}>
                    <td>
                      <span className={`status-badge ${t.direction === 'LONG' ? 'bullish' : 'bearish'}`}>
                        {t.direction}
                      </span>
                    </td>
                    <td style={{ fontFamily: 'var(--font-mono)' }}>{fmtUsd(t.entry_price)}</td>
                    <td style={{ fontFamily: 'var(--font-mono)' }}>{fmtUsd(t.exit_price)}</td>
                    <td style={{
                      fontFamily: 'var(--font-mono)',
                      color: (t.pnl_usd ?? 0) >= 0 ? 'var(--green)' : 'var(--red)',
                    }}>
                      {fmtPnl(t.pnl_usd)}
                    </td>
                    <td style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-muted)' }}>
                      {fmtUsd(t.fees_usd, 4)}
                    </td>
                    <td>
                      <span style={{
                        color: t.close_reason === 'TP' ? 'var(--green)' :
                               t.close_reason === 'SL' ? 'var(--red)' : 'var(--yellow)',
                        fontWeight: 500,
                      }}>
                        {t.close_reason ?? '-'}
                      </span>
                    </td>
                    <td style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                      {fmtTs(t.close_ts)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

function DataCell({ label, value, color }) {
  return (
    <div>
      <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 2 }}>{label}</div>
      <div style={{
        fontFamily: 'var(--font-mono)',
        fontSize: 14,
        color: color || 'var(--text-primary)',
      }}>
        {value ?? '-'}
      </div>
    </div>
  );
}
