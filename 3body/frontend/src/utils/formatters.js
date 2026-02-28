/**
 * Shared formatting utilities for consistent display across all components.
 * All timestamps are expected in SECONDS (Unix epoch).
 */

/** Format a number with fixed decimals, or return placeholder. */
export function fmt(val, decimals = 2) {
  if (val == null) return '-';
  return Number(val).toFixed(decimals);
}

/** Format as percentage: "45.20%" */
export function fmtPct(val) {
  if (val == null) return '-';
  return `${Number(val).toFixed(2)}%`;
}

/** Format as USD: "$1234.56" */
export function fmtUsd(val, decimals = 2) {
  if (val == null) return '-';
  return `$${Number(val).toFixed(decimals)}`;
}

/** Format PnL with sign and $: "$+12.50" / "$-3.20" */
export function fmtPnl(val) {
  if (val == null) return '-';
  const sign = val >= 0 ? '+' : '';
  return `$${sign}${Number(val).toFixed(2)}`;
}

/** Format PnL with more precision: "$+0.0042" */
export function fmtPnlPrecise(val) {
  if (val == null) return '-';
  const sign = val >= 0 ? '+' : '';
  return `$${sign}${Number(val).toFixed(4)}`;
}

/**
 * Format a Unix timestamp (seconds) to a compact date string.
 * Returns MM/DD HH:MM format.
 */
export function fmtTs(ts) {
  if (ts == null) return '-';
  const d = new Date(ts * 1000);
  if (isNaN(d.getTime()) || d.getFullYear() > 2100 || d.getFullYear() < 2000) return '-';
  return d.toLocaleString(undefined, {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
  });
}

/**
 * Format a Unix timestamp (seconds) to a full date string.
 * Returns locale string like "2/28/2026, 3:45:12 PM".
 */
export function fmtTsFull(ts) {
  if (ts == null) return '-';
  const d = new Date(ts * 1000);
  if (isNaN(d.getTime()) || d.getFullYear() > 2100 || d.getFullYear() < 2000) return '-';
  return d.toLocaleString();
}

/** Format BTC size: "0.001234 BTC" */
export function fmtBtc(val) {
  if (val == null) return '-';
  return `${Number(val).toFixed(6)} BTC`;
}
