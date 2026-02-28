import { useState, useEffect } from 'react';
import { useBacktest } from '../hooks/useBacktest';

const STORAGE_KEY = 'backtest_form_v1';
const API = 'http://localhost:8000';

import { fmt as fmtShared, fmtPct as fmtPctShared, fmtUsd as fmtUsdShared, fmtTs as fmtTsShared } from '../utils/formatters';

const fmt = (v, d = 2) => fmtShared(v, d);
const fmtPct = (v) => fmtPctShared(v);
const fmtUsd = (v, d = 2) => fmtUsdShared(v, d);
const fmtTs = (ts) => fmtTsShared(ts);

const DEFAULT_FORM = {
  csv_path: '',
  initial_balance: 10000,
  capital_per_trade: 100,
  fee_rate_pct: 0.04,
  slippage_pct: 0.0,
  leverage: 1,
};

function loadFormFromStorage() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return { ...DEFAULT_FORM, ...JSON.parse(raw) };
  } catch { /* ignore */ }
  return null;
}

function saveFormToStorage(form) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(form));
  } catch { /* ignore */ }
}

function MetricCard({ label, value, color }) {
  return (
    <div className="card" style={{ padding: '10px 14px', minWidth: 120 }}>
      <div style={{ fontSize: 11, opacity: 0.6, marginBottom: 4 }}>{label}</div>
      <div style={{ fontSize: 16, fontWeight: 600, color: color || 'inherit' }}>
        {value}
      </div>
    </div>
  );
}

function EquityCurve({ curve }) {
  if (!curve || curve.length === 0) return null;
  const equities = curve.map(p => p.equity);
  const min = Math.min(...equities);
  const max = Math.max(...equities);
  const range = max - min || 1;
  const w = 600;
  const h = 120;
  const step = w / Math.max(curve.length - 1, 1);

  const points = equities.map((eq, i) => {
    const x = i * step;
    const y = h - ((eq - min) / range) * (h - 10) - 5;
    return `${x},${y}`;
  }).join(' ');

  return (
    <div className="card" style={{ padding: 14 }}>
      <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8 }}>Equity Curve</div>
      <svg width={w} height={h} style={{ width: '100%', height: 'auto' }} viewBox={`0 0 ${w} ${h}`}>
        <polyline
          fill="none"
          stroke="var(--accent)"
          strokeWidth="1.5"
          points={points}
        />
      </svg>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10, opacity: 0.5 }}>
        <span>${fmt(min, 0)}</span>
        <span>${fmt(max, 0)}</span>
      </div>
    </div>
  );
}

function TradeTable({ trades, title }) {
  if (!trades || trades.length === 0) {
    return <div style={{ opacity: 0.5, padding: 10 }}>No {title.toLowerCase()}</div>;
  }
  return (
    <div style={{ overflowX: 'auto' }}>
      <table style={{ width: '100%', fontSize: 11, borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ borderBottom: '1px solid var(--border)' }}>
            <th style={{ padding: '6px 8px', textAlign: 'left' }}>Strategy</th>
            <th style={{ padding: '6px 8px', textAlign: 'left' }}>Dir</th>
            <th style={{ padding: '6px 8px', textAlign: 'right' }}>Entry ($)</th>
            <th style={{ padding: '6px 8px', textAlign: 'right' }}>Exit ($)</th>
            <th style={{ padding: '6px 8px', textAlign: 'right' }}>Size (BTC)</th>
            <th style={{ padding: '6px 8px', textAlign: 'right' }}>Notional ($)</th>
            <th style={{ padding: '6px 8px', textAlign: 'right' }}>PnL ($)</th>
            <th style={{ padding: '6px 8px', textAlign: 'right' }}>Fees ($)</th>
            <th style={{ padding: '6px 8px', textAlign: 'left' }}>Reason</th>
            <th style={{ padding: '6px 8px', textAlign: 'left' }}>Date</th>
            <th style={{ padding: '6px 8px', textAlign: 'left' }}>Regime</th>
          </tr>
        </thead>
        <tbody>
          {trades.map((t) => (
            <tr key={t.trade_id} style={{ borderBottom: '1px solid var(--border)', opacity: 0.9 }}>
              <td style={{ padding: '4px 8px' }}>{t.strategy_id}</td>
              <td style={{ padding: '4px 8px', color: t.direction === 'LONG' ? 'var(--green)' : 'var(--red)' }}>
                {t.direction}
              </td>
              <td style={{ padding: '4px 8px', textAlign: 'right' }}>{fmt(t.entry_price)}</td>
              <td style={{ padding: '4px 8px', textAlign: 'right' }}>{fmt(t.exit_price)}</td>
              <td style={{ padding: '4px 8px', textAlign: 'right' }}>{t.size_units != null ? Number(t.size_units).toFixed(6) : '-'}</td>
              <td style={{ padding: '4px 8px', textAlign: 'right' }}>{fmtUsd(t.notional_usd)}</td>
              <td style={{
                padding: '4px 8px', textAlign: 'right',
                color: (t.pnl_usd || 0) >= 0 ? 'var(--green)' : 'var(--red)',
              }}>
                {fmtUsd(t.pnl_usd, 4)}
              </td>
              <td style={{ padding: '4px 8px', textAlign: 'right' }}>{fmtUsd(t.fees_usd, 4)}</td>
              <td style={{ padding: '4px 8px' }}>{t.close_reason || '-'}</td>
              <td style={{ padding: '4px 8px', fontSize: 10 }}>{fmtTs(t.entry_ts)}</td>
              <td style={{ padding: '4px 8px' }}>{t.regime || '-'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function StrategyBreakdownTable({ breakdown }) {
  if (!breakdown || breakdown.length === 0) return null;
  return (
    <div className="card" style={{ padding: 14 }}>
      <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8 }}>Strategy Breakdown</div>
      <table style={{ width: '100%', fontSize: 11, borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ borderBottom: '1px solid var(--border)' }}>
            <th style={{ padding: '6px 8px', textAlign: 'left' }}>Strategy</th>
            <th style={{ padding: '6px 8px', textAlign: 'right' }}>Trades</th>
            <th style={{ padding: '6px 8px', textAlign: 'right' }}>Win Rate</th>
            <th style={{ padding: '6px 8px', textAlign: 'right' }}>Total PnL</th>
            <th style={{ padding: '6px 8px', textAlign: 'right' }}>Avg PnL</th>
            <th style={{ padding: '6px 8px', textAlign: 'right' }}>Best</th>
            <th style={{ padding: '6px 8px', textAlign: 'right' }}>Worst</th>
          </tr>
        </thead>
        <tbody>
          {breakdown.map((b) => (
            <tr key={b.strategy_id} style={{ borderBottom: '1px solid var(--border)' }}>
              <td style={{ padding: '4px 8px' }}>{b.strategy_id}</td>
              <td style={{ padding: '4px 8px', textAlign: 'right' }}>{b.total_trades}</td>
              <td style={{ padding: '4px 8px', textAlign: 'right' }}>{fmtPct(b.win_rate)}</td>
              <td style={{
                padding: '4px 8px', textAlign: 'right',
                color: (b.total_pnl || 0) >= 0 ? 'var(--green)' : 'var(--red)',
              }}>
                {fmtUsd(b.total_pnl, 4)}
              </td>
              <td style={{ padding: '4px 8px', textAlign: 'right' }}>{fmtUsd(b.avg_pnl, 4)}</td>
              <td style={{ padding: '4px 8px', textAlign: 'right', color: 'var(--green)' }}>{fmtUsd(b.best_trade, 4)}</td>
              <td style={{ padding: '4px 8px', textAlign: 'right', color: 'var(--red)' }}>{fmtUsd(b.worst_trade, 4)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PipelineDebug({ instrumentation }) {
  if (!instrumentation) return null;
  const inst = instrumentation;
  return (
    <div className="card" style={{ padding: 14, marginBottom: 14 }}>
      <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 10 }}>Pipeline Debug</div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: 12 }}>
        <div>
          <div style={{ fontSize: 11, fontWeight: 600, marginBottom: 4, opacity: 0.7 }}>Signals Generated</div>
          {Object.entries(inst.signals_generated || {}).map(([sid, count]) => (
            <div key={sid} style={{ fontSize: 10, display: 'flex', justifyContent: 'space-between' }}>
              <span>{sid}</span><span style={{ fontWeight: 600 }}>{count}</span>
            </div>
          ))}
          {Object.keys(inst.signals_generated || {}).length === 0 && (
            <div style={{ fontSize: 10, opacity: 0.4 }}>None</div>
          )}
        </div>
        <div>
          <div style={{ fontSize: 11, fontWeight: 600, marginBottom: 4, opacity: 0.7 }}>Approved / Rejected</div>
          {Object.keys({ ...(inst.signals_approved || {}), ...(inst.signals_rejected || {}) }).map(sid => (
            <div key={sid} style={{ fontSize: 10, display: 'flex', justifyContent: 'space-between' }}>
              <span>{sid}</span>
              <span>
                <span style={{ color: 'var(--green)' }}>{inst.signals_approved?.[sid] || 0}</span>
                {' / '}
                <span style={{ color: 'var(--red)' }}>{inst.signals_rejected?.[sid] || 0}</span>
              </span>
            </div>
          ))}
        </div>
        <div>
          <div style={{ fontSize: 11, fontWeight: 600, marginBottom: 4, opacity: 0.7 }}>Trades Opened</div>
          {Object.keys({ ...(inst.trades_opened_active || {}), ...(inst.trades_opened_shadow || {}) }).map(sid => (
            <div key={sid} style={{ fontSize: 10, display: 'flex', justifyContent: 'space-between' }}>
              <span>{sid}</span>
              <span>
                Active: {inst.trades_opened_active?.[sid] || 0}
                {' | Shadow: '}
                {inst.trades_opened_shadow?.[sid] || 0}
              </span>
            </div>
          ))}
        </div>
        <div>
          <div style={{ fontSize: 11, fontWeight: 600, marginBottom: 4, opacity: 0.7 }}>Breakout Indicators</div>
          <div style={{ fontSize: 10, display: 'flex', justifyContent: 'space-between' }}>
            <span>Compression True bars</span><span style={{ fontWeight: 600 }}>{inst.compression_true_count}</span>
          </div>
          <div style={{ fontSize: 10, display: 'flex', justifyContent: 'space-between' }}>
            <span>Breakout Up bars</span><span style={{ fontWeight: 600 }}>{inst.breakout_up_count}</span>
          </div>
          <div style={{ fontSize: 10, display: 'flex', justifyContent: 'space-between' }}>
            <span>Breakout Down bars</span><span style={{ fontWeight: 600 }}>{inst.breakout_down_count}</span>
          </div>
        </div>
      </div>
      {inst.rejection_reasons && Object.keys(inst.rejection_reasons).length > 0 && (
        <div style={{ marginTop: 10 }}>
          <div style={{ fontSize: 11, fontWeight: 600, marginBottom: 4, opacity: 0.7 }}>Top Rejection Reasons</div>
          {Object.entries(inst.rejection_reasons).map(([reason, count]) => (
            <div key={reason} style={{ fontSize: 10, display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ opacity: 0.8 }}>{reason}</span><span style={{ fontWeight: 600 }}>{count}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function BacktestPage() {
  const {
    runs, report, trades, shadowTrades, loading, error,
    fetchRuns, runBacktest, fetchReport, fetchTrades,
  } = useBacktest();

  const [form, setForm] = useState(() => loadFormFromStorage() || DEFAULT_FORM);
  const [tradeTab, setTradeTab] = useState('active');
  const [lastConfigLoaded, setLastConfigLoaded] = useState(false);

  useEffect(() => { fetchRuns(); }, [fetchRuns]);

  // Auto-load last config on first render if no localStorage
  useEffect(() => {
    if (lastConfigLoaded) return;
    const stored = loadFormFromStorage();
    if (stored && stored.csv_path) {
      setLastConfigLoaded(true);
      return;
    }
    fetch(`${API}/backtest/last-config`)
      .then(r => r.json())
      .then(data => {
        if (data.config) {
          const cfg = data.config;
          const loaded = {
            csv_path: cfg.csv_path || '',
            initial_balance: cfg.initial_balance || 10000,
            capital_per_trade: cfg.capital_per_trade || 100,
            fee_rate_pct: cfg.fee_rate_pct || 0.04,
            slippage_pct: cfg.slippage_pct || 0,
            leverage: cfg.leverage || 1,
          };
          setForm(loaded);
          saveFormToStorage(loaded);
        }
      })
      .catch(() => {})
      .finally(() => setLastConfigLoaded(true));
  }, [lastConfigLoaded]);

  // Persist form to localStorage on every change
  useEffect(() => { saveFormToStorage(form); }, [form]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.csv_path) return;
    await runBacktest(form);
  };

  const handleLoadLastConfig = async () => {
    try {
      const res = await fetch(`${API}/backtest/last-config`);
      const data = await res.json();
      if (data.config) {
        const cfg = data.config;
        setForm({
          csv_path: cfg.csv_path || '',
          initial_balance: cfg.initial_balance || 10000,
          capital_per_trade: cfg.capital_per_trade || 100,
          fee_rate_pct: cfg.fee_rate_pct || 0.04,
          slippage_pct: cfg.slippage_pct || 0,
          leverage: cfg.leverage || 1,
        });
      }
    } catch (err) {
      console.error('Failed to load last config:', err);
    }
  };

  const selectRun = async (runId) => {
    await fetchReport(runId);
    await fetchTrades(runId);
  };

  const m = report?.metrics;

  return (
    <div style={{ padding: '10px 0' }}>
      {/* Form */}
      <div className="card" style={{ padding: 14, marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
          <div style={{ fontSize: 13, fontWeight: 600 }}>Run Backtest</div>
          <button
            onClick={handleLoadLastConfig}
            style={{ fontSize: 10, padding: '3px 10px', opacity: 0.7, cursor: 'pointer' }}
            title="Load CSV path and parameters from the last backtest run"
          >
            Load Last Run Config
          </button>
        </div>
        <form onSubmit={handleSubmit} style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'end' }}>
          <label style={{ fontSize: 11 }}>
            CSV Path
            <input
              type="text"
              value={form.csv_path}
              onChange={e => setForm({ ...form, csv_path: e.target.value })}
              placeholder="/path/to/btcusdt_1m.csv"
              style={{ display: 'block', width: 280, padding: '4px 8px', marginTop: 2 }}
            />
          </label>
          <label style={{ fontSize: 11 }}>
            Balance
            <input type="number" value={form.initial_balance}
              onChange={e => setForm({ ...form, initial_balance: +e.target.value })}
              style={{ display: 'block', width: 80, padding: '4px 8px', marginTop: 2 }} />
          </label>
          <label style={{ fontSize: 11 }}>
            Capital/Trade
            <input type="number" value={form.capital_per_trade}
              onChange={e => setForm({ ...form, capital_per_trade: +e.target.value })}
              style={{ display: 'block', width: 80, padding: '4px 8px', marginTop: 2 }} />
          </label>
          <label style={{ fontSize: 11 }}>
            Fee %
            <input type="number" step="0.001" value={form.fee_rate_pct}
              onChange={e => setForm({ ...form, fee_rate_pct: +e.target.value })}
              style={{ display: 'block', width: 70, padding: '4px 8px', marginTop: 2 }} />
          </label>
          <label style={{ fontSize: 11 }}>
            Slippage %
            <input type="number" step="0.001" value={form.slippage_pct}
              onChange={e => setForm({ ...form, slippage_pct: +e.target.value })}
              style={{ display: 'block', width: 70, padding: '4px 8px', marginTop: 2 }} />
          </label>
          <label style={{ fontSize: 11 }}>
            Leverage
            <input type="number" value={form.leverage}
              onChange={e => setForm({ ...form, leverage: +e.target.value })}
              style={{ display: 'block', width: 60, padding: '4px 8px', marginTop: 2 }} />
          </label>
          <button type="submit" disabled={loading}
            style={{ padding: '6px 18px', fontSize: 12, fontWeight: 600 }}>
            {loading ? 'Running...' : 'Run'}
          </button>
        </form>
        {error && <div style={{ color: 'var(--red)', marginTop: 8, fontSize: 11 }}>{error}</div>}
      </div>

      {/* Previous Runs */}
      {runs.length > 0 && (
        <div className="card" style={{ padding: 14, marginBottom: 14 }}>
          <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8 }}>Previous Runs</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {runs.map(run => (
              <button
                key={run.id}
                onClick={() => selectRun(run.id)}
                style={{
                  padding: '4px 10px', fontSize: 10, cursor: 'pointer',
                  border: '1px solid var(--border)',
                  background: report?.id === run.id ? 'var(--accent)' : 'transparent',
                  color: report?.id === run.id ? '#fff' : 'inherit',
                  borderRadius: 4,
                }}
              >
                {run.status === 'completed' ? 'OK' : run.status === 'failed' ? 'FAIL' : 'RUN'}{' '}
                {new Date(run.created_at * 1000).toLocaleString().slice(0, 17)}
                {' | '}PnL: {fmt(run.metrics_summary?.total_pnl, 2)}
                {' | '}WR: {fmtPct(run.metrics_summary?.win_rate)}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Report */}
      {report && report.status === 'completed' && m && (
        <>
          {/* Metrics */}
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 14 }}>
            <MetricCard label="Total Trades" value={m.total_trades} />
            <MetricCard label="Win Rate" value={fmtPct(m.win_rate)}
              color={m.win_rate >= 50 ? 'var(--green)' : 'var(--red)'} />
            <MetricCard label="Profit Factor" value={fmt(m.profit_factor, 2)} />
            <MetricCard label="Sharpe" value={m.sharpe_ratio != null ? fmt(m.sharpe_ratio, 2) : '-'} />
            <MetricCard label="Total PnL" value={`$${fmt(m.total_pnl, 2)}`}
              color={m.total_pnl >= 0 ? 'var(--green)' : 'var(--red)'} />
            <MetricCard label="Total Fees" value={`$${fmt(m.total_fees, 2)}`} />
            <MetricCard label="Max DD" value={fmtPct(m.max_drawdown_pct)} color="var(--red)" />
            <MetricCard label="Return" value={fmtPct(m.return_pct)}
              color={m.return_pct >= 0 ? 'var(--green)' : 'var(--red)'} />
            <MetricCard label="Buy&Hold" value={fmtPct(m.buy_and_hold_return_pct)}
              color={m.buy_and_hold_return_pct >= 0 ? 'var(--green)' : 'var(--red)'} />
            <MetricCard label="Expectancy" value={`$${fmt(m.expectancy, 4)}`}
              color={m.expectancy >= 0 ? 'var(--green)' : 'var(--red)'} />
            {m.avg_winner != null && (
              <MetricCard label="Avg Winner" value={`$${fmt(m.avg_winner, 4)}`} color="var(--green)" />
            )}
            {m.avg_loser != null && (
              <MetricCard label="Avg Loser" value={`$${fmt(m.avg_loser, 4)}`} color="var(--red)" />
            )}
            <MetricCard label="Max Consec L" value={m.max_consecutive_losses ?? 0} color="var(--red)" />
            {m.avg_bars_in_trade != null && (
              <MetricCard label="Avg Bars/Trade" value={fmt(m.avg_bars_in_trade, 1)} />
            )}
            {m.sortino_ratio != null && (
              <MetricCard label="Sortino" value={fmt(m.sortino_ratio, 2)} />
            )}
            {m.calmar_ratio != null && (
              <MetricCard label="Calmar" value={fmt(m.calmar_ratio, 2)} />
            )}
            {m.trades_per_day_avg != null && (
              <MetricCard label="Trades/Day" value={fmt(m.trades_per_day_avg, 1)} />
            )}
          </div>

          {/* Expectancy per Regime */}
          {m.expectancy_per_regime && Object.keys(m.expectancy_per_regime).length > 0 && (
            <div className="card" style={{ padding: 14, marginBottom: 14 }}>
              <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8 }}>Expectancy per Regime</div>
              <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
                {Object.entries(m.expectancy_per_regime).map(([regime, exp]) => (
                  <div key={regime} style={{ fontSize: 11 }}>
                    <span style={{ fontWeight: 600 }}>{regime}</span>:{' '}
                    <span style={{ color: exp >= 0 ? 'var(--green)' : 'var(--red)' }}>
                      ${fmt(exp, 4)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Regime Distribution */}
          {m.regime_distribution && Object.keys(m.regime_distribution).length > 0 && (
            <div className="card" style={{ padding: 14, marginBottom: 14 }}>
              <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8 }}>Regime Distribution</div>
              <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
                {Object.entries(m.regime_distribution).map(([regime, pct]) => (
                  <div key={regime} style={{ fontSize: 11 }}>
                    <span style={{ fontWeight: 600 }}>{regime}</span>: {fmtPct(pct)}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Pipeline Debug */}
          <PipelineDebug instrumentation={report.instrumentation} />

          {/* Equity Curve */}
          <EquityCurve curve={report.equity_curve} />

          {/* Strategy Breakdown */}
          <div style={{ marginTop: 14 }}>
            <StrategyBreakdownTable breakdown={report.strategy_breakdown} />
          </div>

          {/* Trade Table */}
          <div className="card" style={{ padding: 14, marginTop: 14 }}>
            <div style={{ display: 'flex', gap: 10, marginBottom: 8 }}>
              <button
                onClick={() => setTradeTab('active')}
                style={{
                  fontSize: 11, fontWeight: 600, padding: '4px 12px',
                  background: tradeTab === 'active' ? 'var(--accent)' : 'transparent',
                  color: tradeTab === 'active' ? '#fff' : 'inherit',
                  border: '1px solid var(--border)', borderRadius: 4, cursor: 'pointer',
                }}
              >Active Trades ({trades.length})</button>
              <button
                onClick={() => setTradeTab('shadow')}
                style={{
                  fontSize: 11, fontWeight: 600, padding: '4px 12px',
                  background: tradeTab === 'shadow' ? 'var(--accent)' : 'transparent',
                  color: tradeTab === 'shadow' ? '#fff' : 'inherit',
                  border: '1px solid var(--border)', borderRadius: 4, cursor: 'pointer',
                }}
              >Shadow Trades ({shadowTrades.length})</button>
            </div>
            {tradeTab === 'active' && <TradeTable trades={trades} title="Active Trades" />}
            {tradeTab === 'shadow' && <TradeTable trades={shadowTrades} title="Shadow Trades" />}
          </div>
        </>
      )}

      {report && report.status === 'running' && (
        <div className="card" style={{ padding: 20, textAlign: 'center' }}>
          Backtest running...
        </div>
      )}

      {report && report.status === 'failed' && (
        <div className="card" style={{ padding: 20, color: 'var(--red)' }}>
          Backtest failed: {report.error}
        </div>
      )}
    </div>
  );
}
