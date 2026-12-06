import { RiskLevel, SignalType, TrendBias } from '../../core/models/api.models';

export type MarketCapBucket = 'all' | '100+' | '10-100' | '2-10' | 'under-2';
export type ScreenerTrendPosition = '' | 'above_sma200' | 'below_sma200';
export type ScreenerSort =
  | 'score'
  | 'change_percent'
  | 'market_cap'
  | 'price'
  | 'ticker'
  | 'rsi'
  | 'price_vs_sma200_percent';
export type SortDirection = 'asc' | 'desc';

export interface ScreenerFilters {
  signal: SignalType | null;
  trendBias: TrendBias | null;
  riskLevels: RiskLevel[];
  sector: string;
  marketCapBucket: MarketCapBucket;
  rsiMin: number | null;
  rsiMax: number | null;
  trendPosition: ScreenerTrendPosition;
  search: string;
  sort: ScreenerSort;
  direction: SortDirection;
  page: number;
  pageSize: number;
}

export function buildScreenerQueryParams(
  filters: ScreenerFilters
): Record<string, string> {
  const params: Record<string, string> = {
    sort: filters.sort,
    direction: filters.direction,
    page: String(filters.page),
    page_size: String(filters.pageSize),
  };

  if (filters.signal) params['signal'] = filters.signal;
  if (filters.trendBias) params['trend_bias'] = filters.trendBias;
  if (filters.riskLevels.length) {
    params['risk_levels'] = filters.riskLevels.join(',');
  }
  if (filters.sector) params['sector'] = filters.sector;

  const marketCapBounds: Partial<Record<MarketCapBucket, [number?, number?]>> = {
    '100+': [100],
    '10-100': [10, 100],
    '2-10': [2, 10],
    'under-2': [undefined, 2],
  };
  const bounds = marketCapBounds[filters.marketCapBucket];
  if (bounds?.[0] !== undefined) {
    params['min_market_cap'] = String(bounds[0]);
  }
  if (bounds?.[1] !== undefined) {
    params['max_market_cap'] = String(bounds[1]);
  }

  if (Number.isFinite(filters.rsiMin) && filters.rsiMin !== null) {
    params['rsi_min'] = String(filters.rsiMin);
  }
  if (Number.isFinite(filters.rsiMax) && filters.rsiMax !== null) {
    params['rsi_max'] = String(filters.rsiMax);
  }
  if (filters.trendPosition) {
    params['trend_position'] = filters.trendPosition;
  }
  const query = filters.search.trim();
  if (query) params['q'] = query;

  return params;
}

export type ScreenerPreset = 'strong-buys' | 'oversold-watch' | 'above-trend';

export function createPresetFilters(
  preset: ScreenerPreset
): Partial<ScreenerFilters> {
  if (preset === 'strong-buys') {
    return { signal: 'BUY', riskLevels: ['Low', 'Moderate'] };
  }
  if (preset === 'oversold-watch') {
    return { signal: 'WATCH', rsiMax: 35 };
  }
  return { signal: 'BUY', trendPosition: 'above_sma200' };
}
