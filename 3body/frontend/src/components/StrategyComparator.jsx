import { useState } from 'react';
import { useStrategyStats } from '../hooks/useStrategyStats';

const REGIME_COLORS = {
  TRENDING: 'var(--green)',
  RANGING: 'var(--blue)',
  HIGH_VOL: 'var(--red)',
  LOW_VOL: 'var(--text-muted)',
};

const STRATEGY_LABELS = {
  trend_following_v1: 'Trend Following',
  mean_reversion_v1: 'Mean Reversion',
  breakout_vol_v1: 'Breakout Volatility',
  trend_structure_v1: 'Trend Structure',
};

function fmtPnl(val) {
  if (val == null) return '—';
  const sign = val >= 0 ? '+' : '';
  return `$${sign}${val.toFixed(2)}`;
}

function fmtTs(ts) {
  if (ts == null) return '—';
  const d = new Date(ts * 1000);
  if (isNaN(d.getTime()) || d.getFullYear() > 2100) return '—';
  return d.toLocaleString(undefined, {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
  });
}

function fmtPct(val) {
  if (val == null) return '—';
  return `${val.toFixed(1)}%`;
}

const mono = { fontFamily: 'var(--font-mono)' };
const cellPad = { padding: '4px 8px' };

export default function StrategyComparator() {
  const {
    regime, stats, activeStrategy, shadowPositions,
    shadowTrades, fetchShadowTrades,
  } = useStrategyStats();

  const [tradeFilter, setTradeFilter] = useState('all');

  const strategyIds = Object.keys(stats);

  // Find best shadow strategy
  const shadowStats = strategyIds
    .filter(sid => sid !== activeStrategy && stats[sid]?.shadow?.count > 0)
    .map(sid => ({ sid, ...stats[sid].shadow }));
  const bestShadow = shadowStats.length > 0
    ? shadowStats.reduce((a, b) => a.total_pnl > b.total_pnl ? a : b)
    : null;

  const filteredTrades = tradeFilter === 'all'
    ? shadowTrades
    : shadowTrades.filter(t => t.strategy_id === tradeFilter);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* Regime Header */}
      <div className="card">
        <div className="section-title">Market Regime</div>
        {regime ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
            <span
              style={{
                display: 'inline-block',
                padding: '6px 16px',
                borderRadius: 6,
                fontWeight: 600,
                fontSize: 14,
                background: REGIME_COLORS[regime.regime] || 'var(--text-muted)',
                color: '#fff',
              }}
            >
              {regime.regime}
            </span>
            <span style={{ color: 'var(--text-muted)', fontSize: 12 }}>
              Confidence: {(regime.confidence * 100).toFixed(0)}%
            </span>
            <div style={{ display: 'flex', gap: 16, fontSize: 12, color: 'var(--text-secondary)' }}>
              {regime.adx != null && <span>ADX: {regime.adx.toFixed(1)}</span>}
              {regime.bb_bandwidth != null && <span>BB BW: {(regime.bb_bandwidth * 100).toFixed(2)}%</span>}
              {regime.atr_percentile != null && <span>ATR%: {regime.atr_percentile.toFixed(0)}</span>}
            </div>
          </div>
        ) : (
          <div style={{ color: 'var(--text-muted)', padding: '12px 0' }}>
            Waiting for first candle close...
          </div>
        )}
      </div>

      {/* Combined Strategy Table */}
      <div className="card">
        <div className="section-title">Strategy Performance (All Trades)</div>
        {strategyIds.length === 0 ? (
          <div style={{ color: 'var(--text-muted)', padding: '12px 0' }}>
            No strategy data yet
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Strategy</th>
                  <th>Status</th>
                  <th>Trades</th>
                  <th>Win Rate</th>
                  <th>Total PnL</th>
                  <th>Avg PnL</th>
                  <th>Best</th>
                  <th>Worst</th>
                </tr>
              </thead>
              <tbody>
                {strategyIds.map(sid => {
                  const s = stats[sid];
                  const isActive = sid === activeStrategy;
                  return (
                    <tr
                      key={sid}
                      style={isActive ? {
                        background: 'var(--card-highlight, rgba(59, 130, 246, 0.08))',
                      } : {}}
                    >
                      <td style={{ fontWeight: 500 }}>
                        {STRATEGY_LABELS[sid] || sid}
                      </td>
                      <td>
                        <span
                          className={`status-badge ${isActive ? 'bullish' : ''}`}
                          style={!isActive ? {
                            background: 'var(--bg-secondary)',
                            color: 'var(--text-muted)',
                          } : {}}
                        >
                          {isActive ? 'ACTIVE' : 'Shadow'}
                        </span>
                      </td>
                      <td style={mono}>
                        {s.trades_count}
                        {s.real_trades > 0 && s.shadow_trades > 0 && (
                          <span style={{ fontSize: 10, color: 'var(--text-muted)', marginLeft: 4 }}>
                            ({s.real_trades}R/{s.shadow_trades}S)
                          </span>
                        )}
                      </td>
                      <td style={mono}>{s.trades_count > 0 ? fmtPct(s.win_rate) : '—'}</td>
                      <td style={{ ...mono, color: s.total_pnl >= 0 ? 'var(--green)' : 'var(--red)' }}>
                        {fmtPnl(s.total_pnl)}
                      </td>
                      <td style={{ ...mono, color: s.avg_pnl >= 0 ? 'var(--green)' : 'var(--red)' }}>
                        {fmtPnl(s.avg_pnl)}
                      </td>
                      <td style={{ ...mono, color: 'var(--green)' }}>{fmtPnl(s.best_trade)}</td>
                      <td style={{ ...mono, color: 'var(--red)' }}>{fmtPnl(s.worst_trade)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Active vs Shadow Comparison */}
      <div className="card">
        <div className="section-title">Active vs Shadow Comparison</div>
        {strategyIds.length === 0 ? (
          <div style={{ color: 'var(--text-muted)', padding: '12px 0' }}>No data yet</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Strategy</th>
                  <th>Role</th>
                  <th style={{ textAlign: 'center', borderRight: '2px solid var(--border)' }} colSpan={3}>
                    Real Trades
                  </th>
                  <th style={{ textAlign: 'center', borderRight: '2px solid var(--border)' }} colSpan={3}>
                    Shadow Trades
                  </th>
                  <th style={{ textAlign: 'center' }} colSpan={2}>Delta</th>
                </tr>
                <tr>
                  <th></th>
                  <th></th>
                  <th>Count</th>
                  <th>Win%</th>
                  <th style={{ borderRight: '2px solid var(--border)' }}>PnL</th>
                  <th>Count</th>
                  <th>Win%</th>
                  <th style={{ borderRight: '2px solid var(--border)' }}>PnL</th>
                  <th>PnL</th>
                  <th>Win%</th>
                </tr>
              </thead>
              <tbody>
                {strategyIds.map(sid => {
                  const s = stats[sid];
                  const r = s.real || {};
                  const sh = s.shadow || {};
                  const deltaPnl = (sh.total_pnl || 0) - (r.total_pnl || 0);
                  const deltaWr = (sh.win_rate || 0) - (r.win_rate || 0);
                  const isActive = sid === activeStrategy;
                  return (
                    <tr key={sid} style={isActive ? {
                      background: 'var(--card-highlight, rgba(59, 130, 246, 0.08))',
                    } : {}}>
                      <td style={{ fontWeight: 500 }}>{STRATEGY_LABELS[sid] || sid}</td>
                      <td>
                        <span className={`status-badge ${isActive ? 'bullish' : ''}`}
                          style={!isActive ? { background: 'var(--bg-secondary)', color: 'var(--text-muted)' } : {}}>
                          {isActive ? 'ACTIVE' : 'Shadow'}
                        </span>
                      </td>
                      {/* Real */}
                      <td style={mono}>{r.count || 0}</td>
                      <td style={mono}>{fmtPct(r.win_rate)}</td>
                      <td style={{ ...mono, borderRight: '2px solid var(--border)', color: (r.total_pnl || 0) >= 0 ? 'var(--green)' : 'var(--red)' }}>
                        {fmtPnl(r.total_pnl)}
                      </td>
                      {/* Shadow */}
                      <td style={mono}>{sh.count || 0}</td>
                      <td style={mono}>{fmtPct(sh.win_rate)}</td>
                      <td style={{ ...mono, borderRight: '2px solid var(--border)', color: (sh.total_pnl || 0) >= 0 ? 'var(--green)' : 'var(--red)' }}>
                        {fmtPnl(sh.total_pnl)}
                      </td>
                      {/* Delta */}
                      <td style={{
                        ...mono,
                        fontWeight: 600,
                        color: deltaPnl > 0 ? 'var(--green)' : deltaPnl < 0 ? 'var(--red)' : 'var(--text-muted)',
                      }}>
                        {fmtPnl(deltaPnl)}
                      </td>
                      <td style={{
                        ...mono,
                        color: deltaWr > 0 ? 'var(--green)' : deltaWr < 0 ? 'var(--red)' : 'var(--text-muted)',
                      }}>
                        {deltaWr > 0 ? '+' : ''}{deltaWr.toFixed(1)}%
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Best Shadow Insight */}
        {bestShadow && bestShadow.total_pnl > 0 && (
          <div style={{
            marginTop: 12, padding: '8px 14px', borderRadius: 6,
            background: 'rgba(34, 197, 94, 0.08)', border: '1px solid rgba(34, 197, 94, 0.2)',
            fontSize: 13,
          }}>
            <span style={{ fontWeight: 600 }}>Best shadow: </span>
            <span>{STRATEGY_LABELS[bestShadow.sid] || bestShadow.sid}</span>
            <span style={{ ...mono, marginLeft: 8, color: 'var(--green)' }}>
              {fmtPnl(bestShadow.total_pnl)}
            </span>
            <span style={{ ...mono, marginLeft: 8, color: 'var(--text-muted)' }}>
              ({bestShadow.count} trades, {fmtPct(bestShadow.win_rate)} win rate)
            </span>
          </div>
        )}
      </div>

      {/* Shadow Positions */}
      <div className="card">
        <div className="section-title">Active Shadow Positions</div>
        {Object.keys(shadowPositions).length === 0 ? (
          <div style={{ color: 'var(--text-muted)', padding: '12px 0' }}>
            No shadow positions active
          </div>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 12 }}>
            {Object.entries(shadowPositions).map(([sid, pos]) => (
              <div
                key={sid}
                style={{
                  padding: 12,
                  borderRadius: 8,
                  border: '1px solid var(--border)',
                  background: 'var(--bg-secondary)',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                  <span style={{ fontWeight: 500, fontSize: 13 }}>
                    {STRATEGY_LABELS[sid] || sid}
                  </span>
                  {pos ? (
                    <span className={`status-badge ${pos.direction === 'LONG' ? 'bullish' : 'bearish'}`}>
                      {pos.direction}
                    </span>
                  ) : (
                    <span style={{ color: 'var(--text-muted)', fontSize: 12 }}>Idle</span>
                  )}
                </div>
                {pos ? (
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 4, fontSize: 12 }}>
                    <div>
                      <span style={{ color: 'var(--text-muted)' }}>Entry: </span>
                      <span style={mono}>${pos.entry_price?.toFixed(2)}</span>
                    </div>
                    <div>
                      <span style={{ color: 'var(--text-muted)' }}>PnL: </span>
                      <span style={{
                        ...mono,
                        color: (pos.live_pnl_usd || 0) >= 0 ? 'var(--green)' : 'var(--red)',
                      }}>
                        {fmtPnl(pos.live_pnl_usd)}
                      </span>
                    </div>
                    <div>
                      <span style={{ color: 'var(--text-muted)' }}>SL: </span>
                      <span style={{ ...mono, color: 'var(--red)' }}>
                        ${pos.stop_price?.toFixed(2)}
                      </span>
                    </div>
                    <div>
                      <span style={{ color: 'var(--text-muted)' }}>TP: </span>
                      <span style={{ ...mono, color: 'var(--green)' }}>
                        ${pos.take_profit_price?.toFixed(2)}
                      </span>
                    </div>
                  </div>
                ) : (
                  <div style={{ color: 'var(--text-muted)', fontSize: 12 }}>No position</div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Shadow Trade History */}
      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
          <div className="section-title" style={{ margin: 0 }}>Shadow Trade History</div>
          <select
            value={tradeFilter}
            onChange={e => {
              setTradeFilter(e.target.value);
              fetchShadowTrades(e.target.value === 'all' ? null : e.target.value);
            }}
            style={{
              padding: '4px 10px', borderRadius: 6,
              background: 'var(--bg-secondary)', color: 'var(--text-primary)',
              border: '1px solid var(--border)', fontSize: 12,
            }}
          >
            <option value="all">All Strategies</option>
            {strategyIds.filter(sid => sid !== activeStrategy).map(sid => (
              <option key={sid} value={sid}>{STRATEGY_LABELS[sid] || sid}</option>
            ))}
          </select>
        </div>
        {filteredTrades.length === 0 ? (
          <div style={{ color: 'var(--text-muted)', padding: '12px 0' }}>
            No closed shadow trades yet
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Strategy</th>
                  <th>Dir</th>
                  <th>Entry ($)</th>
                  <th>Exit ($)</th>
                  <th>Size (BTC)</th>
                  <th>PnL ($)</th>
                  <th>Fees ($)</th>
                  <th>Reason</th>
                  <th>Date</th>
                </tr>
              </thead>
              <tbody>
                {filteredTrades.map(t => {
                  const net = (t.pnl_usd || 0) - (t.fees_usd || 0);
                  return (
                    <tr key={t.trade_id} style={{ borderBottom: '1px solid var(--border)' }}>
                      <td style={cellPad}>{STRATEGY_LABELS[t.strategy_id] || t.strategy_id}</td>
                      <td style={cellPad}>
                        <span className={`status-badge ${t.direction === 'LONG' ? 'bullish' : 'bearish'}`}
                          style={{ fontSize: 10, padding: '2px 6px' }}>
                          {t.direction}
                        </span>
                      </td>
                      <td style={{ ...cellPad, ...mono }}>${Number(t.entry_price).toFixed(2)}</td>
                      <td style={{ ...cellPad, ...mono }}>${Number(t.exit_price).toFixed(2)}</td>
                      <td style={{ ...cellPad, ...mono }}>{Number(t.size_units).toFixed(6)}</td>
                      <td style={{
                        ...cellPad, ...mono,
                        color: net >= 0 ? 'var(--green)' : 'var(--red)',
                      }}>
                        {fmtPnl(net)}
                      </td>
                      <td style={{ ...cellPad, ...mono }}>${Number(t.fees_usd).toFixed(4)}</td>
                      <td style={cellPad}>
                        <span style={{
                          fontSize: 10, fontWeight: 600,
                          color: t.close_reason === 'TP' ? 'var(--green)' : t.close_reason === 'SL' ? 'var(--red)' : 'var(--text-muted)',
                        }}>
                          {t.close_reason}
                        </span>
                      </td>
                      <td style={{ ...cellPad, ...mono, fontSize: 11 }}>{fmtTs(t.close_ts)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
