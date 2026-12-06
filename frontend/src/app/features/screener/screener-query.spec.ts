import {
  buildScreenerQueryParams,
  createPresetFilters,
  ScreenerFilters,
} from './screener-query';

describe('buildScreenerQueryParams', () => {
  it('builds the API query from selected filters and a market-cap bucket', () => {
    const filters: ScreenerFilters = {
      signal: 'BUY',
      trendBias: 'Bullish',
      riskLevels: ['Low', 'Moderate'],
      sector: 'Technology',
      marketCapBucket: '10-100',
      rsiMin: 25,
      rsiMax: null,
      trendPosition: 'above_sma200',
      search: '  apple  ',
      sort: 'score',
      direction: 'desc',
      page: 3,
      pageSize: 25,
    };

    expect(buildScreenerQueryParams(filters)).toEqual({
      signal: 'BUY',
      trend_bias: 'Bullish',
      risk_levels: 'Low,Moderate',
      sector: 'Technology',
      min_market_cap: '10',
      max_market_cap: '100',
      rsi_min: '25',
      trend_position: 'above_sma200',
      q: 'apple',
      sort: 'score',
      direction: 'desc',
      page: '3',
      page_size: '25',
    });
  });

  it('omits empty and invalid optional filters while keeping pagination and sorting', () => {
    const filters: ScreenerFilters = {
      signal: null,
      trendBias: null,
      riskLevels: [],
      sector: '',
      marketCapBucket: 'all',
      rsiMin: Number.NaN,
      rsiMax: null,
      trendPosition: '',
      search: ' ',
      sort: 'ticker',
      direction: 'asc',
      page: 1,
      pageSize: 25,
    };

    expect(buildScreenerQueryParams(filters)).toEqual({
      sort: 'ticker',
      direction: 'asc',
      page: '1',
      page_size: '25',
    });
  });

  it('creates the single-signal filter values for every preset', () => {
    expect(createPresetFilters('strong-buys')).toEqual({
      signal: 'BUY',
      riskLevels: ['Low', 'Moderate'],
    });
    expect(createPresetFilters('oversold-watch')).toEqual({
      signal: 'WATCH',
      rsiMax: 35,
    });
    expect(createPresetFilters('above-trend')).toEqual({
      signal: 'BUY',
      trendPosition: 'above_sma200',
    });
  });
});
