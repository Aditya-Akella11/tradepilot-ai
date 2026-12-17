import { CommonModule } from '@angular/common';
import { Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatIconModule } from '@angular/material/icon';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { IntradayCandlePoint, PriceStance, StockCatalogEntry, StockDetail, Timeframe } from '../../core/models/api.models';
import { MarketService } from '../../core/services/market.service';
import {
  IndicatorLightweightChartComponent,
  PriceLightweightChartComponent,
  rangeChangePercent,
  sliceByTimeframe,
} from '../../shared/components/lightweight-charts.component';
import {
  RiskBadgeComponent,
  SignalBadgeComponent,
} from '../../shared/components/signal-badge.component';
import { SignalBreakdownComponent } from '../../shared/components/signal-breakdown.component';

@Component({
  selector: 'app-stock-analysis-page',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    MatIconModule,
    PriceLightweightChartComponent,
    IndicatorLightweightChartComponent,
    SignalBadgeComponent,
    RiskBadgeComponent,
    SignalBreakdownComponent,
    RouterLink,
  ],
  templateUrl: './stock-analysis-page.component.html',
})
export class StockAnalysisPageComponent implements OnInit, OnDestroy {
  private readonly market = inject(MarketService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  readonly Math = Math;

  readonly timeframes: Timeframe[] = ['1D', '5D', '1M', '3M', '6M', 'YTD', '1Y', '5Y', 'ALL'];
  readonly allStocks = signal<StockCatalogEntry[]>([]);
  readonly detail = signal<StockDetail | null>(null);
  readonly loading = signal(true);
  readonly loadingTicker = signal('AAPL');
  readonly notFoundMsg = signal<string | null>(null);

  readonly timeframe = signal<Timeframe>('6M');
  readonly watchlistError = this.market.watchlistError;
  readonly chartStyle = signal<'area' | 'candles'>('area');
  readonly showSma20 = signal(true);
  readonly showSma50 = signal(true);
  readonly searchFocused = signal(false);
  readonly intradayPoints = signal<IntradayCandlePoint[] | null>(null);
  readonly intradayNote = signal<string | null>(null);

  /** Trading days inside the currently selected chart range. */
  readonly barsInRange = computed(() => {
    const d = this.detail();
    if (!d) return 0;
    if (this.timeframe() === '1D') return 1;
    return sliceByTimeframe(d.history, this.timeframe()).length;
  });

  /** Total stored trading days for this ticker (full history). */
  readonly totalBars = computed(() => this.detail()?.history.length ?? 0);

  // An indicator panel is only DISPLAYED when the selected range contains
  // enough trading days for it to mean something.
  readonly showRsi = computed(() => this.barsInRange() >= 30);
  readonly showMacd = computed(() => this.barsInRange() >= 60);
  readonly showMa = computed(() => this.barsInRange() >= 20);
  readonly sma50Available = computed(() => this.barsInRange() >= 50);
  /** SMA200 is gated on FULL stored history, not on the selected range. */
  readonly sma200Available = computed(() => this.totalBars() >= 200);
  readonly showVolume = computed(() => this.barsInRange() >= 20);

  readonly rangeChange = computed(() => {
    const d = this.detail();
    if (!d) return 0;
    if (this.timeframe() === '1D' && this.intradayPoints()?.length) {
      return rangeChangePercent(this.intradayPoints()!.map((pt) => ({ close: pt.close })));
    }
    return rangeChangePercent(sliceByTimeframe(d.history, this.timeframe()));
  });

  async setTimeframe(tf: Timeframe): Promise<void> {
    this.timeframe.set(tf);
    this.intradayNote.set(null);
    if (tf !== '1D') {
      this.intradayPoints.set(null);
      return;
    }
    const ticker = this.detail()?.ticker;
    if (!ticker) return;
    try {
      const res = await this.market.getIntraday(ticker);
      if (res.available && res.points.length > 1) {
        this.intradayPoints.set(res.points);
      } else {
        this.intradayPoints.set(null);
        this.intradayNote.set(
          'Intraday not available on current API plan - showing last trading day (previous close vs last close).'
        );
      }
    } catch {
      this.intradayPoints.set(null);
      this.intradayNote.set(
        'Intraday not available on current API plan - showing last trading day (previous close vs last close).'
      );
    }
  }

  readonly searchQuery = signal('');

  readonly searchMatches = computed(() => {
    const q = this.searchQuery().trim().toLowerCase();
    const list = this.allStocks();
    if (!q) return list;
    return list.filter(
      (s) =>
        s.ticker.toLowerCase().includes(q) ||
        s.name.toLowerCase().includes(q) ||
        s.sector.toLowerCase().includes(q)
    );
  });

  readonly loadingSummary = computed(() =>
    this.allStocks().find((stock) => stock.ticker === this.loadingTicker()) ?? null
  );

  readonly inWatchlist = computed(() => {
    const t = this.detail()?.ticker;
    return t ? this.market.watchlist().some((w) => w.ticker === t) : false;
  });

  readonly perfStats = computed(() => {
    const d = this.detail();
    if (!d || !d.history.length) return [];
    const h = d.history;
    const latest = h[h.length - 1].close;
    const calc = (back: number) => {
      const idx = Math.max(0, h.length - 1 - back);
      const base = h[idx].close;
      return ((latest - base) / base) * 100;
    };
    return [
      { label: '1 Week', pct: calc(5) },
      { label: '1 Month', pct: calc(21) },
      { label: '3 Months', pct: calc(63) },
      { label: '6 Months', pct: calc(126) },
      { label: '1 Year', pct: calc(h.length - 1) },
    ];
  });

  readonly range52Pct = computed(() => {
    const d = this.detail();
    if (!d) return 50;
    const span = d.week52_high - d.week52_low;
    if (span <= 0) return 50;
    return Math.round(
      Math.min(100, Math.max(0, ((d.price - d.week52_low) / span) * 100))
    );
  });

  readonly enteredPrice = signal<string | number | null>('');
  readonly priceMode = signal<'bought' | 'considering'>('bought');
  readonly priceStance = signal<PriceStance | null>(null);
  readonly priceStanceLoading = signal(false);
  readonly priceStanceError = signal<string | null>(null);
  private priceStanceTimer: ReturnType<typeof setTimeout> | null = null;
  private priceStanceRequest = 0;

  async ngOnInit(): Promise<void> {
    this.route.paramMap.subscribe((params) => {
      const ticker =
        params.get('ticker')?.toUpperCase() || this.market.selectedTicker() || 'AAPL';
      void this.loadStock(ticker);
    });

    const stocksRequest = this.market.loadTickerCatalog().then((list) => {
      this.allStocks.set(list);
    });
    const watchlistRequest = this.market.loadWatchlist();
    await Promise.all([stocksRequest, watchlistRequest]);
  }

  ngOnDestroy(): void {
    this.cancelPriceStanceRequest();
  }

  onPriceChange(value: string | number | null): void {
    this.enteredPrice.set(value);
    this.cancelPriceStanceRequest();
    this.priceStance.set(null);
    this.priceStanceError.set(null);

    const rawPrice = typeof value === 'string' ? value.trim() : value;
    if (rawPrice === '' || rawPrice === null) return;
    const price = Number(rawPrice);
    const ticker = this.detail()?.ticker;
    if (!Number.isFinite(price) || price <= 0 || !ticker) return;

    this.priceStanceLoading.set(true);
    const requestId = this.priceStanceRequest;
    this.priceStanceTimer = setTimeout(() => {
      this.priceStanceTimer = null;
      void this.market.getPriceStance(ticker, price, this.priceMode())
        .then((stance) => {
          if (requestId === this.priceStanceRequest) this.priceStance.set(stance);
        })
        .catch(() => {
          if (requestId === this.priceStanceRequest) {
            this.priceStanceError.set(
              "Your price comparison couldn't be loaded. Please try again."
            );
          }
        })
        .finally(() => {
          if (requestId === this.priceStanceRequest) {
            this.priceStanceLoading.set(false);
          }
        });
    }, 250);
  }

  setPriceMode(mode: 'bought' | 'considering'): void {
    if (this.priceMode() === mode) return;
    this.priceMode.set(mode);
    this.onPriceChange(this.enteredPrice());
  }

  private cancelPriceStanceRequest(): void {
    if (this.priceStanceTimer !== null) {
      clearTimeout(this.priceStanceTimer);
      this.priceStanceTimer = null;
    }
    this.priceStanceRequest += 1;
    this.priceStanceLoading.set(false);
  }

  async loadStock(ticker: string): Promise<void> {
    const normalizedTicker = ticker.trim().toUpperCase();
    this.cancelPriceStanceRequest();
    this.priceStance.set(null);
    this.priceStanceError.set(null);
    if (normalizedTicker !== this.loadingTicker()) {
      this.enteredPrice.set('');
    }
    this.loadingTicker.set(normalizedTicker);
    this.intradayPoints.set(null);
    this.intradayNote.set(null);
    this.detail.set(null);
    this.loading.set(true);
    this.notFoundMsg.set(null);
    try {
      const data = await this.market.getStockDetail(normalizedTicker);
      this.detail.set(data);
      const enteredPrice = this.enteredPrice();
      if (enteredPrice !== '') this.onPriceChange(enteredPrice);
    } catch {
      this.notFoundMsg.set(
        `We couldn't find that ticker - check the symbol and try again.`
      );
    } finally {
      this.loading.set(false);
    }
  }

  selectTicker(ticker: string): void {
    this.searchQuery.set('');
    this.searchFocused.set(false);
    this.router.navigate(['/analysis', ticker]);
  }

  submitSearch(): void {
    const q = this.searchQuery().trim();
    if (!q) return;
    const match = this.searchMatches()[0];
    if (match) {
      this.selectTicker(match.ticker);
    } else if (/^[A-Z]{1,5}(?:\.[A-Z])?$/.test(q.toUpperCase())) {
      this.selectTicker(q.toUpperCase());
    } else {
      this.notFoundMsg.set(
        `We couldn't find that ticker - check the symbol and try again.`
      );
    }
  }

  closeSearchSoon(): void {
    setTimeout(() => this.searchFocused.set(false), 160);
  }

  async toggleWatchlist(ticker: string): Promise<void> {
    if (this.inWatchlist()) {
      await this.market.removeFromWatchlist(ticker);
    } else {
      await this.market.addToWatchlist(ticker);
    }
  }

  openAssistant(ticker: string): void {
    this.router.navigate(['/assistant'], { queryParams: { ticker } });
  }

  toneBadgeClass(tone: 'positive' | 'neutral' | 'negative' | 'caution'): string {
    const map = {
      positive: 'bg-tp-positive-bg text-tp-positive border-tp-positive-border',
      neutral: 'bg-tp-info-bg text-tp-info border-tp-info-border',
      caution: 'bg-tp-warning-bg text-tp-warning border-tp-warning-border',
      negative: 'bg-tp-negative-bg text-tp-negative border-tp-negative-border',
    };
    return `inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${map[tone]}`;
  }

  priceMoveClass(pnlPercent: number): string {
    if (pnlPercent > 0) return 'text-tp-positive';
    if (pnlPercent < 0) return 'text-tp-negative';
    return 'text-tp-text-secondary';
  }

  priceMoveSymbol(pnlPercent: number): string {
    if (pnlPercent > 0) return '▲';
    if (pnlPercent < 0) return '▼';
    return '•';
  }

  riskClass(level: string): string {
    if (level === 'High') {
      return 'bg-tp-negative-bg text-tp-negative border-tp-negative-border';
    }
    if (level === 'Elevated') {
      return 'bg-tp-warning-bg text-tp-warning border-tp-warning-border';
    }
    if (level === 'Moderate') {
      return 'bg-tp-info-bg text-tp-info border-tp-info-border';
    }
    return 'bg-tp-positive-bg text-tp-positive border-tp-positive-border';
  }
}
