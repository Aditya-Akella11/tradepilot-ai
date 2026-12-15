export type FundamentalsSort =
  | 'quality_score'
  | 'valuation_score'
  | 'revenue_growth'
  | 'roe'
  | 'pe_ratio'
  | 'market_cap'
  | 'ticker';

export interface FundamentalsFilters {
  search: string;
  industry: string;
  quality: string;
  valuation: string;
  technicalSignal: '' | 'BUY' | 'WATCH' | 'HOLD' | 'SELL';
  sort: FundamentalsSort;
  direction: 'asc' | 'desc';
  page: number;
  pageSize: number;
}

export function buildFundamentalsQueryParams(filters: FundamentalsFilters): Record<string, string> {
  const params: Record<string, string> = {
    q: filters.search,
    sort: filters.sort,
    direction: filters.direction,
    page: String(filters.page),
    page_size: String(filters.pageSize),
  };
  if (filters.industry) params['industry'] = filters.industry;
  if (filters.quality) params['quality'] = filters.quality;
  if (filters.valuation) params['valuation'] = filters.valuation;
  if (filters.technicalSignal) params['technical_signal'] = filters.technicalSignal;
  return params;
}

