import { useState } from 'react';
import { fmtTs, fmtUsd } from '../utils/formatters';

const TX_TYPES = ['ALL', 'DEPOSIT', 'WITHDRAW', 'FEE', 'OPEN', 'CLOSE', 'PNL'];

function fmtAmt(val) {
  if (val == null) return '--';
  const n = Number(val);
  const sign = n >= 0 ? '+' : '';
  return '$' + sign + n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function typeColor(type) {
  if (type === 'DEPOSIT') return 'var(--green)';
  if (type === 'WITHDRAW') return 'var(--red)';
  if (type === 'FEE') return 'var(--yellow)';
  if (type === 'PNL') return 'var(--accent)';
  return 'var(--text-primary)';
}

export default function TransactionLedger({ transactions, txCount, onFilter }) {
  const [filter, setFilter] = useState('ALL');

  const handleFilter = (type) => {
    setFilter(type);
    onFilter(type === 'ALL' ? null : type);
  };

  return (
    <div className="card">
      <div className="section-title">
        Transactions
        <span style={{ fontSize: '0.65rem', color: 'var(--text-muted)' }}>{txCount} total</span>
      </div>

      <div style={{ display: 'flex', gap: 4, marginBottom: 10, flexWrap: 'wrap' }}>
        {TX_TYPES.map(t => (
          <button
            key={t}
            className={`form-btn ${t === filter ? 'form-btn-primary' : 'form-btn-secondary'}`}
            style={{ padding: '3px 8px', fontSize: '0.65rem' }}
            onClick={() => handleFilter(t)}
          >
            {t}
          </button>
        ))}
      </div>

      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Type</th>
              <th>Amount</th>
              <th>Balance</th>
              <th>Note</th>
            </tr>
          </thead>
          <tbody>
            {transactions.length === 0 ? (
              <tr>
                <td colSpan={5} style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
                  No transactions
                </td>
              </tr>
            ) : (
              transactions.map(tx => (
                <tr key={tx.id}>
                  <td style={{ whiteSpace: 'nowrap' }}>{fmtTs(tx.timestamp)}</td>
                  <td>
                    <span style={{ color: typeColor(tx.tx_type), fontWeight: 600 }}>
                      {tx.tx_type}
                    </span>
                  </td>
                  <td style={{ color: tx.amount >= 0 ? 'var(--green)' : 'var(--red)' }}>
                    {fmtAmt(tx.amount)}
                  </td>
                  <td>{fmtUsd(tx.balance_after)}</td>
                  <td style={{ color: 'var(--text-secondary)', maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {tx.note || '--'}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
