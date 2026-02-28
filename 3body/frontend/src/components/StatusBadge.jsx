export default function StatusBadge({ value }) {
  const classMap = {
    bullish: 'badge-up',
    bearish: 'badge-down',
    neutral: 'badge-neutral',
    strong: 'badge-up',
    moderate: 'badge-warn',
    weak: 'badge-neutral',
    high: 'badge-warn',
    low: 'badge-neutral',
    normal: 'badge-neutral',
    squeeze: 'badge-squeeze',
    none: 'badge-neutral',
  };

  return <span className={`badge ${classMap[value] || 'badge-neutral'}`}>{value}</span>;
}
