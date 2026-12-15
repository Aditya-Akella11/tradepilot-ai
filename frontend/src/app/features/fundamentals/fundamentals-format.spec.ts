import {
  formatCurrency,
  formatMissing,
  formatMultiple,
  formatPercent,
  formatScore,
} from './fundamentals-format';

describe('fundamentals formatting', () => {
  it('formats values and preserves missing values as an em dash', () => {
    expect(formatMissing(null)).toBe('—');
    expect(formatScore(73.4)).toBe('73');
    expect(formatPercent(12.345)).toBe('12.35%');
    expect(formatMultiple(21)).toBe('21.00x');
    expect(formatCurrency(150)).toBe('$150.00');
  });
});
