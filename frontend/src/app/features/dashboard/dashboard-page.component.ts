import { CommonModule } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import { Router } from '@angular/router';
import { SignalType, StockSummary, WatchlistItem } from '../../core/models/api.models';
import { AuthService } from '../../core/services/auth.service';
import { MAX_WATCHLIST, MarketService } from '../../core/services/market.service';
import { IntradayTrendChartComponent, SparklineSvgComponent } from '../../shared/components/lightweight-charts.component';
import {
  RiskBadgeComponent,
  SignalBadgeComponent,
} from '../../shared/components/signal-badge.component';

@Component({
  selector: 'app-dashboard-page',
  standalone: true,
  imports: [
    CommonModule,
    MatIconModule,
    SparklineSvgComponent,
    IntradayTrendChartComponent,
    SignalBadgeComponent,
    RiskBadgeComponent,
  ],
  templateUrl: './dashboard-page.component.html',
})
export class DashboardPageComponent implements OnInit {
  readonly auth = inject(AuthService);
  private readonly market = inject(MarketService);
  readonly router = inject(Router);
  readonly Math = Math;

  readonly loading = signal(true);
  readonly loadError = signal<string | null>(null);
  readonly addingWatch = signal(false);
  readonly activeSignal = signal<SignalType | 'ALL'>('ALL');

  readonly MAX_WATCHLIST = MAX_WATCHLIST;
  readonly watchlistError = this.market.watchlistError;
  readonly overview = this.market.overview;
  readonly portfolio = this.market.portfolio;
  readonly watchlist = this.market.watchlist;
  readonly watchlistFull = computed(() => this.watchlist().length >= MAX_WATCHLIST);

  readonly signalTiles: {
    type: SignalType;
    desc: string;
    color: string;
    ring: string;
  }[] = [
    {
      type: 'BUY',
      desc: 'Steady uptrend',
      color: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
      ring: 'ring-2 ring-emerald-400/60',
    },
    {
      type: 'HOLD',
      desc: 'Calm & sideways',
      color: 'border-blue-500/30 bg-blue-500/10 text-blue-300',
      ring: 'ring-2 ring-blue-400/60',
    },
    {
      type: 'WATCH',
      desc: 'Wait for setup',
      color: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
      ring: 'ring-2 ring-amber-400/60',
    },
    {
      type: 'SELL',
      desc: 'Caution / weak',
      color: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
      ring: 'ring-2 ring-rose-400/60',
    },
  ];

  readonly availableToWatch = computed<StockSummary[]>(() => {
    const ov = this.overview();
    if (!ov) return [];
    const set = new Set(this.watchlist().map((w) => w.ticker));
    return ov.stocks.filter((s) => !set.has(s.ticker));
  });

  readonly filteredStocks = computed<StockSummary[]>(() => {
    const ov = this.overview();
    if (!ov) return [];
    const sig = this.activeSignal();
    // Home screen shows at most 6 tickers, whatever the filter.
    // The full tracked universe lives in Stock Analysis.
    if (sig === 'ALL') return ov.stocks.slice(0, 6);
    return ov.stocks.filter((s) => s.signal === sig).slice(0, 6);
  });

  readonly breadthAdvPct = computed(() => {
    const dt = this.overview()?.daily_trends;
    if (!dt) return 50;
    const tot = dt.advancing_count + dt.declining_count + dt.unchanged_count;
    return Math.round((dt.advancing_count / tot) * 100);
  });

  readonly breadthDecPct = computed(() => {
    const dt = this.overview()?.daily_trends;
    if (!dt) return 40;
    const tot = dt.advancing_count + dt.declining_count + dt.unchanged_count;
    return Math.round((dt.declining_count / tot) * 100);
  });

  readonly breadthFlatPct = computed(() =>
    Math.max(0, 100 - this.breadthAdvPct() - this.breadthDecPct())
  );

  async ngOnInit(): Promise<void> {
    this.loading.set(true);
    try {
      const results = await Promise.allSettled([
        this.market.loadOverview(),
        this.market.loadPortfolio(),
        this.market.loadWatchlist(),
      ]);
      if (results.some((result) => result.status === 'rejected')) {
        this.loadError.set('Unable to load dashboard data. Please refresh and try again.');
      } else {
        this.loadError.set(null);
      }
    } finally {
      this.loading.set(false);
    }
  }

  countForSignal(sig: SignalType): number {
    return (this.overview()?.stocks ?? []).filter((s) => s.signal === sig).length;
  }

  toggleSignalFilter(sig: SignalType): void {
    this.activeSignal.set(this.activeSignal() === sig ? 'ALL' : sig);
  }

  async addWatch(ticker: string): Promise<void> {
    await this.market.addToWatchlist(ticker);
    if (this.availableToWatch().length === 0) {
      this.addingWatch.set(false);
    }
  }

  async removeWatch(ticker: string): Promise<void> {
    await this.market.removeFromWatchlist(ticker);
  }

  readonly editingBuyPriceTicker = signal<string | null>(null);
  readonly buyPriceDraft = signal('');
  readonly savingBuyPriceTicker = signal<string | null>(null);

  editBuyPrice(item: WatchlistItem): void {
    this.watchlistError.set(null);
    this.editingBuyPriceTicker.set(item.ticker);
    this.buyPriceDraft.set(item.buy_price === null ? '' : String(item.buy_price));
  }

  onBuyPriceInput(event: Event): void {
    this.buyPriceDraft.set((event.target as HTMLInputElement).value);
  }

  async saveBuyPrice(ticker: string): Promise<void> {
    const price = Number(this.buyPriceDraft().trim());
    if (!Number.isFinite(price) || price <= 0) {
      this.watchlistError.set('Enter a buy price greater than zero.');
      return;
    }
    this.savingBuyPriceTicker.set(ticker);
    try {
      const saved = await this.market.updateWatchlistBuyPrice(ticker, price);
      if (saved) this.editingBuyPriceTicker.set(null);
    } finally {
      this.savingBuyPriceTicker.set(null);
    }
  }

  async clearBuyPrice(ticker: string): Promise<void> {
    this.savingBuyPriceTicker.set(ticker);
    try {
      const cleared = await this.market.updateWatchlistBuyPrice(ticker, null);
      if (cleared) this.editingBuyPriceTicker.set(null);
    } finally {
      this.savingBuyPriceTicker.set(null);
    }
  }

  yourCallClass(headline: string): string {
    if (headline === 'Sell') {
      return 'border-rose-500/40 bg-rose-500/15 text-rose-300';
    }
    if (headline === 'Watch') {
      return 'border-amber-500/40 bg-amber-500/15 text-amber-300';
    }
    return 'border-blue-500/40 bg-blue-500/15 text-blue-300';
  }

  pnlClass(pnlPercent: number): string {
    if (pnlPercent > 0) return 'text-emerald-300';
    if (pnlPercent < 0) return 'text-rose-300';
    return 'text-slate-300';
  }

  openAnalysis(ticker: string): void {
    this.market.selectedTicker.set(ticker);
    this.router.navigate(['/analysis', ticker]);
  }

  openAssistant(ticker: string): void {
    this.market.selectedTicker.set(ticker);
    this.router.navigate(['/assistant'], { queryParams: { ticker } });
  }
}
