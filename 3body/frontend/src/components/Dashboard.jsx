import { useState } from 'react';
import { useWebSocket } from '../hooks/useWebSocket';
import { useTheme } from '../hooks/useTheme';
import PriceHeader from './PriceHeader';
import TrendSection from './TrendSection';
import VolatilitySection from './VolatilitySection';
import MomentumSection from './MomentumSection';
import VolumeSection from './VolumeSection';
import StructureSection from './StructureSection';
import WalletPage from './WalletPage';
import LiveTradePage from './LiveTradePage';
import StrategyComparator from './StrategyComparator';
import BacktestPage from './BacktestPage';
import SettingsPage from './SettingsPage';

const TIMEFRAMES = ['1m', '5m', '15m', '1h'];
const TABS = [
  { id: 'market', label: 'Market' },
  { id: 'wallet', label: 'Wallet / Setup' },
  { id: 'trade', label: 'Live Trade' },
  { id: 'strategies', label: 'Strategies' },
  { id: 'backtest', label: 'Backtest' },
  { id: 'settings', label: 'Settings' },
];

export default function Dashboard() {
  const { ticker, marketStates, connected } = useWebSocket();
  const { theme, toggle } = useTheme();
  const [selectedTf, setSelectedTf] = useState('5m');
  const [currentTab, setCurrentTab] = useState('market');

  const state = marketStates[selectedTf] || null;
  const price = ticker?.price ?? state?.last_price ?? null;

  return (
    <div className="dashboard">
      <div className="dashboard-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
          <div>
            <div className="dashboard-title">3body Engine</div>
            <div className="dashboard-subtitle">Quantitative Trading</div>
          </div>
          <div className="tab-selector">
            {TABS.map(tab => (
              <button
                key={tab.id}
                className={`tab-btn ${tab.id === currentTab ? 'active' : ''}`}
                onClick={() => setCurrentTab(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>
        <div className="header-controls">
          {currentTab === 'market' && (
            <div className="tf-selector">
              {TIMEFRAMES.map(tf => (
                <button
                  key={tf}
                  className={`tf-btn ${tf === selectedTf ? 'active' : ''}`}
                  onClick={() => setSelectedTf(tf)}
                >
                  {tf}
                </button>
              ))}
            </div>
          )}
          <button className="theme-toggle" onClick={toggle} title="Toggle theme">
            {theme === 'dark' ? '\u2600' : '\u263E'}
          </button>
        </div>
      </div>

      {currentTab === 'market' && (
        <>
          <div style={{ marginBottom: 14 }}>
            <PriceHeader ticker={ticker} state={state} connected={connected} />
          </div>

          <div className="grid">
            <TrendSection data={state} price={price} />
            <VolatilitySection data={state} />
            <MomentumSection data={state} />
            <VolumeSection data={state} />
            <StructureSection data={state} />
          </div>

          <div className="footer">
            {state && (
              <span>
                Updated {new Date(state.timestamp).toLocaleTimeString()} &middot;{' '}
              </span>
            )}
            Closed candles only
          </div>
        </>
      )}

      {currentTab === 'wallet' && <WalletPage />}
      {currentTab === 'trade' && <LiveTradePage />}
      {currentTab === 'strategies' && <StrategyComparator />}
      {currentTab === 'backtest' && <BacktestPage />}
      {currentTab === 'settings' && <SettingsPage />}
    </div>
  );
}
