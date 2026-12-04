import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router } from '@angular/router';
import { of } from 'rxjs';
import { StockAnalysisPageComponent } from './stock-analysis-page.component';
import { MarketService } from '../../core/services/market.service';

describe('StockAnalysisPageComponent', () => {
  let component: StockAnalysisPageComponent;
  let navigate: jasmine.Spy;

  beforeEach(async () => {
    navigate = jasmine.createSpy('navigate');
    await TestBed.configureTestingModule({
      imports: [StockAnalysisPageComponent],
      providers: [
        {
          provide: MarketService,
          useValue: {
            watchlistError: signal<string | null>(null),
            watchlist: signal([]),
            selectedTicker: signal('AAPL'),
          },
        },
        { provide: ActivatedRoute, useValue: { paramMap: of(new Map()) } },
        { provide: Router, useValue: { navigate } },
      ],
    }).compileComponents();

    component = TestBed.createComponent(
      StockAnalysisPageComponent
    ).componentInstance;
  });

  it('navigates to look up a valid ticker not in the loaded list', () => {
    component.searchQuery = ' shop ';

    component.submitSearch();

    expect(navigate).toHaveBeenCalledWith(['/analysis', 'SHOP']);
  });
});
