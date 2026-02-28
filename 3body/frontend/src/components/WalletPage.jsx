import { useWallet } from '../hooks/useWallet';
import WalletInfo from './WalletInfo';
import WalletActions from './WalletActions';
import RiskSettings from './RiskSettings';
import TransactionLedger from './TransactionLedger';
import RiskTester from './RiskTester';

export default function WalletPage() {
  const {
    wallet,
    transactions,
    txCount,
    riskSettings,
    loading,
    error,
    setError,
    initBalance,
    deposit,
    withdraw,
    updateRiskSettings,
    validateTradePlan,
    fetchTransactions,
  } = useWallet();

  return (
    <div>
      <div className="grid" style={{ marginBottom: 14 }}>
        <WalletInfo wallet={wallet} />
        <WalletActions
          onInit={initBalance}
          onDeposit={deposit}
          onWithdraw={withdraw}
          loading={loading}
          error={error}
          setError={setError}
        />
      </div>

      <div className="grid" style={{ marginBottom: 14 }}>
        <RiskSettings
          settings={riskSettings}
          onSave={updateRiskSettings}
          loading={loading}
        />
        <RiskTester
          onValidate={validateTradePlan}
          loading={loading}
        />
      </div>

      <TransactionLedger
        transactions={transactions}
        txCount={txCount}
        onFilter={(type) => fetchTransactions(200, type)}
      />
    </div>
  );
}
