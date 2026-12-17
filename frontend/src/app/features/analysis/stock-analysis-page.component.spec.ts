import { signal } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router } from '@angular/router';
import { of } from 'rxjs';
import { StockAnalysisPageComponent } from './stock-analysis-page.component';
import { MarketService } from '../../core/services/market.service';
import { StockDetail, StockSummary } from '../../core/models/api.models';

const cachedSummary: StockSummary = {
  ticker: 'AAPL',
  name: 'Apple Inc.',
  sector: 'Technology',
  price: 250,
  change: 1.5,
  change_percent: 0.6,
  five_day_change_percent: 1.2,
  market_cap: '3T',
  pe_ratio: '30',
  dividend_yield: '0.5%',
  week52_high: 260,
  week52_low: 200,
  signal: 'HOLD',
  trend_bias: 'Neutral',
  confidence_score: 60,
  risk_level: 'Moderate',
  beginner_one_liner: 'Apple has a steady recent trend.',
  data_source: 'from_database',
  data_source_label: 'From database',
  latest_bar_date: '2026-12-01',
};

describe('StockAnalysisPageComponent', () => {
  let component: StockAnalysisPageComponent;
  let fixture: ComponentFixture<StockAnalysisPageComponent>;
  let navigate: jasmine.Spy;
  let loadTickerCatalog: jasmine.Spy;
  let loadWatchlist: jasmine.Spy;
  let getStockDetail: jasmine.Spy;

  beforeEach(async () => {
    navigate = jasmine.createSpy('navigate');
    loadTickerCatalog = jasmine
      .createSpy('loadTickerCatalog')
      .and.resolveTo([cachedSummary]);
    loadWatchlist = jasmine.createSpy('loadWatchlist').and.resolveTo([]);
    getStockDetail = jasmine
      .createSpy('getStockDetail')
      .and.returnValue(new Promise<StockDetail>(() => {}));
    await TestBed.configureTestingModule({
      imports: [StockAnalysisPageComponent],
      providers: [
        {
          provide: MarketService,
          useValue: {
            watchlistError: signal<string | null>(null),
            watchlist: signal([]),
            selectedTicker: signal('AAPL'),
            loadTickerCatalog,
            loadWatchlist,
            getStockDetail,
          },
        },
        { provide: ActivatedRoute, useValue: { paramMap: of(new Map()) } },
        { provide: Router, useValue: { navigate } },
      ],
    }).compileComponents();

    fixture = TestBed.createComponent(StockAnalysisPageComponent);
    component = fixture.componentInstance;
  });

  it('navigates to look up a valid ticker not in the loaded list', () => {
    component.searchQuery.set(' shop ');

    component.submitSearch();

    expect(navigate).toHaveBeenCalledWith(['/analysis', 'SHOP']);
  });

  it('updates dropdown matches when the search query changes', () => {
    component.allStocks.set([cachedSummary]);
    component.searchQuery.set('apple');

    expect(component.searchMatches()).toEqual([cachedSummary]);

    component.searchQuery.set('NVDA');

    expect(component.searchMatches()).toEqual([]);
  });

  it('shows the cached summary while full stock details are loading', async () => {
    fixture.detectChanges();
    await Promise.resolve();
    await Promise.resolve();
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('Apple Inc.');
    expect(fixture.nativeElement.querySelector('[role="status"]')).not.toBeNull();
  });

  it('starts the selected ticker request without waiting for catalog or watchlist', () => {
    loadTickerCatalog.and.returnValue(new Promise<StockSummary[]>(() => {}));
    loadWatchlist.and.returnValue(new Promise<unknown[]>(() => {}));

    fixture.detectChanges();

    expect(getStockDetail).toHaveBeenCalledWith('AAPL');
  });
});
