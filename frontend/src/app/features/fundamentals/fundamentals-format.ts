export function formatMissing(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : String(value);
}

export function formatScore(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : String(Math.round(value));
}

export function formatPercent(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : `${value.toFixed(2)}%`;
}

export function formatMultiple(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : `${value.toFixed(2)}x`;
}

export function formatCurrency(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : `$${value.toFixed(2)}`;
}
