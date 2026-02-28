import { useState } from 'react';

export default function WalletActions({ onInit, onDeposit, onWithdraw, loading, error, setError }) {
  const [initAmt, setInitAmt] = useState('');
  const [depAmt, setDepAmt] = useState('');
  const [depNote, setDepNote] = useState('');
  const [wdAmt, setWdAmt] = useState('');
  const [wdNote, setWdNote] = useState('');

  const handleInit = async (e) => {
    e.preventDefault();
    const val = parseFloat(initAmt);
    if (!val || val <= 0) return;
    await onInit(val);
    setInitAmt('');
  };

  const handleDeposit = async (e) => {
    e.preventDefault();
    const val = parseFloat(depAmt);
    if (!val || val <= 0) return;
    await onDeposit(val, depNote || undefined);
    setDepAmt('');
    setDepNote('');
  };

  const handleWithdraw = async (e) => {
    e.preventDefault();
    const val = parseFloat(wdAmt);
    if (!val || val <= 0) return;
    await onWithdraw(val, wdNote || undefined);
    setWdAmt('');
    setWdNote('');
  };

  return (
    <div className="card">
      <div className="section-title">Actions</div>

      {error && (
        <div className="alert alert-error" onClick={() => setError(null)} style={{ cursor: 'pointer' }}>
          {error}
        </div>
      )}

      <form onSubmit={handleInit} style={{ marginBottom: 16 }}>
        <div className="form-label">Initialize Wallet</div>
        <div className="form-row">
          <div style={{ flex: 1 }}>
            <input
              className="form-input"
              type="number"
              step="0.01"
              min="0"
              placeholder="Amount USD"
              value={initAmt}
              onChange={e => setInitAmt(e.target.value)}
            />
          </div>
          <button className="form-btn form-btn-primary" type="submit" disabled={loading}>
            Init
          </button>
        </div>
      </form>

      <div className="separator" />

      <form onSubmit={handleDeposit} style={{ marginBottom: 16 }}>
        <div className="form-label">Deposit</div>
        <div className="form-row">
          <div style={{ flex: 1 }}>
            <input
              className="form-input"
              type="number"
              step="0.01"
              min="0"
              placeholder="Amount"
              value={depAmt}
              onChange={e => setDepAmt(e.target.value)}
            />
          </div>
          <div style={{ flex: 1 }}>
            <input
              className="form-input"
              type="text"
              placeholder="Note (optional)"
              value={depNote}
              onChange={e => setDepNote(e.target.value)}
            />
          </div>
          <button className="form-btn form-btn-primary" type="submit" disabled={loading}>
            Deposit
          </button>
        </div>
      </form>

      <div className="separator" />

      <form onSubmit={handleWithdraw}>
        <div className="form-label">Withdraw</div>
        <div className="form-row">
          <div style={{ flex: 1 }}>
            <input
              className="form-input"
              type="number"
              step="0.01"
              min="0"
              placeholder="Amount"
              value={wdAmt}
              onChange={e => setWdAmt(e.target.value)}
            />
          </div>
          <div style={{ flex: 1 }}>
            <input
              className="form-input"
              type="text"
              placeholder="Note (optional)"
              value={wdNote}
              onChange={e => setWdNote(e.target.value)}
            />
          </div>
          <button className="form-btn form-btn-secondary" type="submit" disabled={loading}>
            Withdraw
          </button>
        </div>
      </form>
    </div>
  );
}
