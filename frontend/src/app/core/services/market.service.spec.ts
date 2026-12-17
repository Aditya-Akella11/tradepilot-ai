import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { MarketService } from './market.service';

describe('MarketService request caching', () => {
  let service: MarketService;
  let httpTesting: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(MarketService);
    httpTesting = TestBed.inject(HttpTestingController);
  });

  afterEach(() => httpTesting.verify());

  it('reuses the stock catalog between page visits', async () => {
    const firstRequest = service.searchStocks('');
    httpTesting.expectOne('/api/market/stocks').flush([
      { ticker: 'AAPL', name: 'Apple Inc.' },
    ]);

    const firstResult = await firstRequest;
    const secondResult = await service.searchStocks('');

    httpTesting.expectNone('/api/market/stocks');
    expect(secondResult).toEqual(firstResult);
  });

  it('loads the lightweight ticker catalog without requesting stock summaries', async () => {
    const firstRequest = service.loadTickerCatalog();
    httpTesting.expectOne('/api/market/tickers').flush([
      { ticker: 'AAPL', name: 'Apple Inc.', sector: 'Technology' },
    ]);

    const firstResult = await firstRequest;
    const secondResult = await service.loadTickerCatalog();

    httpTesting.expectNone('/api/market/tickers');
    expect(secondResult).toEqual(firstResult);
  });

  it('reuses in-flight and completed ticker detail requests', async () => {
    const firstRequest = service.getStockDetail('aapl');
    const secondRequest = service.getStockDetail('AAPL');
    httpTesting
      .expectOne('/api/market/stocks/AAPL')
      .flush({ ticker: 'AAPL' });

    const [firstResult, secondResult] = await Promise.all([
      firstRequest,
      secondRequest,
    ]);
    const cachedResult = await service.getStockDetail('AAPL');

    httpTesting.expectNone('/api/market/stocks/AAPL');
    expect(secondResult).toEqual(firstResult);
    expect(cachedResult).toEqual(firstResult);
  });
});
