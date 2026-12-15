import { buildFundamentalsQueryParams, FundamentalsFilters } from './fundamentals-query';

describe('buildFundamentalsQueryParams', () => {
  it('adds one technical signal and pagination parameters', () => {
    const filters: FundamentalsFilters = {
      search: 'apple',
      industry: 'Technology',
      quality: 'Strong',
      valuation: 'Attractive vs peers',
      technicalSignal: 'BUY',
      sort: 'quality_score',
      direction: 'desc',
      page: 2,
      pageSize: 25,
    };
    expect(buildFundamentalsQueryParams(filters)).toEqual({
      q: 'apple',
      industry: 'Technology',
      quality: 'Strong',
      valuation: 'Attractive vs peers',
      technical_signal: 'BUY',
      sort: 'quality_score',
      direction: 'desc',
      page: '2',
      page_size: '25',
    });
  });
});
