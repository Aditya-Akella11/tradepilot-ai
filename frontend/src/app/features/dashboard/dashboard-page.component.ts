import { CommonModule } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import { Router } from '@angular/router';
import { SignalType, StockSummary } from '../../core/models/api.models';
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
  template: `
    @if (loading()) {
      <div class="flex min-h-64 flex-col items-center justify-center gap-3 rounded-2xl border border-slate-800 bg-[#0d1526]" role="status" aria-live="polite">
        <span class="h-10 w-10 animate-spin rounded-full border-4 border-slate-700 border-t-blue-400" aria-hidden="true"></span>
        <span class="sr-only">Loading dashboard data...</span>
      </div>
    } @else if (loadError()) {
      <div class="rounded-2xl border border-rose-500/35 bg-rose-500/10 p-8 text-center text-sm text-rose-200" role="alert">
        {{ loadError() }}
      </div>
    } @else if (overview()) {
      <div class="space-y-6">
        <!-- Welcome Header -->
        <div class="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 class="text-2xl sm:text-3xl font-bold tracking-tight text-white">
              Market Dashboard
            </h1>
            <p class="mt-1 text-sm text-slate-400">
              Major U.S. indexes, plain-English signals, your private watchlist, and portfolio summary.
            </p>
          </div>

          <div class="flex flex-wrap gap-2">
            <button
              type="button"
              (click)="router.navigate(['/analysis'])"
              class="inline-flex items-center gap-2 rounded-xl border border-slate-700/80 bg-[#0f192e] px-3.5 py-2 text-xs font-semibold text-slate-200 hover:border-blue-500/50 transition cursor-pointer"
            >
              <mat-icon class="!text-base !w-4 !h-4 text-blue-400">show_chart</mat-icon>
              Analyze a Stock
            </button>
            <button
              type="button"
              (click)="router.navigate(['/assistant'])"
              class="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white shadow-lg shadow-blue-950/50 hover:bg-blue-500 transition cursor-pointer"
            >
              <mat-icon class="!text-base !w-4 !h-4">smart_toy</mat-icon>
              Open AI Assistant
            </button>
          </div>
        </div>

        <!-- Market Overview: S&P 500, Nasdaq, Dow Jones -->
        <section aria-label="Major market indexes">
          <div class="grid grid-cols-1 gap-4 md:grid-cols-3">
            @for (idx of overview()!.indices; track idx.id) {
              <div class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-4 sm:p-5 hover:border-slate-700 transition">
                <div class="flex items-center justify-between gap-2">
                  <div class="flex items-center gap-2">
                    <span class="text-sm font-semibold text-white">{{ idx.name }}</span>
                    <span class="rounded bg-slate-800/90 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                      {{ idx.symbol }}
                    </span>
                  </div>
                  <span class="rounded bg-blue-500/10 border border-blue-500/25 px-1.5 py-0.5 text-[10px] text-blue-300">
                    ETF proxy
                  </span>
                </div>
                <p class="mt-1 text-xs text-slate-400 leading-relaxed">
                  {{ idx.short_desc }}
                </p>

                <div class="mt-4 flex items-end justify-between gap-4">
                  <div>
                    <div class="text-2xl font-bold tracking-tight text-white tabular-nums">
                      {{ idx.value | number:'1.2-2' }}
                    </div>
                    <div
                      class="mt-1 inline-flex items-center gap-1 text-xs font-semibold tabular-nums"
                      [class]="idx.change >= 0 ? 'text-emerald-400' : 'text-rose-400'"
                    >
                      {{ idx.change >= 0 ? '▲ +' : '▼ ' }}{{ idx.change | number:'1.2-2' }}
                      ({{ idx.change_percent >= 0 ? '▲ +' : '▼ ' }}{{ idx.change_percent | number:'1.2-2' }}%)
                    </div>
                  </div>
                  <div class="w-28 shrink-0">
                    <app-sparkline-svg
                      [data]="idx.sparkline"
                      [positive]="idx.change >= 0"
                    />
                  </div>
                </div>
              </div>
            }
          </div>
        </section>

        <!-- Portfolio Summary + Watchlist Grid -->
        <div class="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <!-- Portfolio Summary -->
          <section class="lg:col-span-5 rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5 flex flex-col justify-between">
            <div>
              <div class="flex items-center justify-between">
                <div class="flex items-center gap-2.5">
                  <div class="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/15 text-blue-400">
                    <mat-icon class="!text-lg !w-5 !h-5">account_balance_wallet</mat-icon>
                  </div>
                  <div>
                    <h2 class="text-base font-semibold text-white">Portfolio Summary</h2>
                    <p class="text-xs text-slate-400">
                      Your holdings ({{ portfolio()?.holdings_count ?? 0 }})
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  (click)="router.navigate(['/portfolio'])"
                  class="text-xs font-medium text-blue-400 hover:text-blue-300 cursor-pointer"
                >
                  Manage →
                </button>
              </div>

              @if (portfolio()) {
                <div class="mt-5 rounded-xl border border-slate-800/80 bg-[#091020] p-4">
                  <div class="text-xs text-slate-400">Portfolio Value</div>
                  <div class="mt-1 flex flex-wrap items-baseline justify-between gap-2">
                    <span class="text-3xl font-bold text-white tabular-nums">
                      \${{ portfolio()!.total_value | number:'1.2-2' }}
                    </span>
                    <span
                      class="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold tabular-nums"
                      [class]="
                        portfolio()!.total_profit_loss >= 0
                          ? 'bg-emerald-500/15 text-emerald-300'
                          : 'bg-rose-500/15 text-rose-300'
                      "
                    >
                      {{ portfolio()!.total_profit_loss >= 0 ? '▲ +' : '▼ -' }}\${{ Math.abs(portfolio()!.total_profit_loss) | number:'1.2-2' }}
                      ({{ portfolio()!.total_profit_loss_percent >= 0 ? '▲ +' : '▼ ' }}{{ portfolio()!.total_profit_loss_percent | number:'1.2-2' }}%)
                    </span>
                  </div>

                  <div class="mt-4 grid grid-cols-2 gap-3 border-t border-slate-800/80 pt-3 text-xs">
                    <div>
                      <span class="text-slate-400 block">Cost Basis</span>
                      <span class="mt-0.5 block font-semibold text-slate-200 tabular-nums">
                        \${{ portfolio()!.total_cost | number:'1.2-2' }}
                      </span>
                    </div>
                    <div>
                      <span class="text-slate-400 block">Latest Session Move</span>
                      <span
                        class="mt-0.5 block font-semibold tabular-nums"
                        [class]="portfolio()!.day_change >= 0 ? 'text-emerald-400' : 'text-rose-400'"
                      >
                        {{ portfolio()!.day_change >= 0 ? '▲ +' : '▼ -' }}\${{ Math.abs(portfolio()!.day_change) | number:'1.2-2' }}
                      </span>
                    </div>
                  </div>
                </div>

                <div class="mt-4 space-y-2">
                  <div class="text-xs font-medium text-slate-400">Tracked Positions</div>
                  @if (portfolio()!.holdings.length === 0) {
                    <div class="rounded-xl border border-dashed border-slate-800 p-4 text-center text-xs text-slate-400">
                      No positions yet. Add your first stock in My Portfolio.
                    </div>
                  } @else {
                    @for (h of portfolio()!.holdings.slice(0, 3); track h.id) {
                      <button
                        type="button"
                        (click)="openAnalysis(h.ticker)"
                        class="w-full flex items-center justify-between rounded-xl border border-slate-800/60 bg-[#091020]/70 px-3.5 py-2.5 text-left hover:border-slate-700 transition cursor-pointer"
                      >
                        <div class="flex items-center gap-2">
                          <span class="font-mono text-xs font-bold text-white">{{ h.ticker }}</span>
                          <span class="text-xs text-slate-400">{{ h.shares }} shares</span>
                        </div>
                        <div class="text-right tabular-nums">
                          <div class="text-xs font-semibold text-slate-100">
                            \${{ h.market_value | number:'1.2-2' }}
                          </div>
                          <div
                            class="text-[11px] font-medium"
                            [class]="h.profit_loss >= 0 ? 'text-emerald-400' : 'text-rose-400'"
                          >
                            {{ h.profit_loss >= 0 ? '▲ +' : '▼ -' }}\${{ Math.abs(h.profit_loss) | number:'1.2-2' }}
                          </div>
                        </div>
                      </button>
                    }
                  }
                </div>
              }
            </div>

            <button
              type="button"
              (click)="router.navigate(['/portfolio'])"
              class="mt-4 w-full rounded-xl border border-blue-500/30 bg-blue-500/10 px-4 py-2.5 text-xs font-semibold text-blue-300 hover:bg-blue-500/20 transition cursor-pointer"
            >
              Add or Edit Holdings in My Portfolio
            </button>
          </section>

          <!-- Watchlist -->
          <section class="lg:col-span-7 rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex items-center gap-2.5">
                <div class="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-400">
                  <mat-icon class="!text-lg !w-5 !h-5">visibility</mat-icon>
                </div>
                <div>
                  <h2 class="text-base font-semibold text-white">Your Watchlist</h2>
                  <p class="text-xs text-slate-400">
                    Stocks you are only watching - no money in, no profit/loss · {{ watchlist().length }} / {{ MAX_WATCHLIST }} · Click to analyze
                  </p>
                </div>
              </div>

              @if (availableToWatch().length > 0) {
                <button
                  type="button"
                  [disabled]="watchlistFull()"
                  (click)="addingWatch.set(!addingWatch())"
                  class="rounded-lg border border-slate-700 bg-[#111c33] px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-blue-500/50 transition cursor-pointer disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {{ addingWatch() ? 'Close Picker' : '+ Add Ticker' }}
                </button>
              }
            </div>

            @if (watchlistFull()) {
              <div class="mt-3 rounded-xl border border-amber-500/35 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
                Watchlist is full - you can watch at most 10 stocks. Remove one to add another.
              </div>
            }
            @if (watchlistError()) {
              <div class="mt-3 rounded-xl border border-rose-500/35 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
                {{ watchlistError() }}
              </div>
            }

            @if (addingWatch() && !watchlistFull() && availableToWatch().length > 0) {
              <div class="mt-3 rounded-xl border border-blue-500/30 bg-[#091020] p-3">
                <div class="text-xs font-medium text-slate-300 mb-2">
                  Pick a stock to add to your watchlist:
                </div>
                <div class="flex flex-wrap gap-1.5">
                  @for (s of availableToWatch(); track s.ticker) {
                    <button
                      type="button"
                      (click)="addWatch(s.ticker)"
                      class="rounded-lg border border-slate-700 bg-slate-800/70 px-2.5 py-1 text-xs text-slate-200 hover:border-emerald-500/50 hover:text-emerald-300 transition cursor-pointer"
                    >
                      + <span class="font-mono font-semibold">{{ s.ticker }}</span>
                    </button>
                  }
                </div>
              </div>
            } @else {
              <div class="rounded-2xl border border-rose-500/35 bg-rose-500/10 p-8 text-center text-sm text-rose-200" role="alert">
                Dashboard data is unavailable. Please refresh and try again.
              </div>
            }

            <div class="mt-4 divide-y divide-slate-800/70">
              @if (watchlistStocks().length === 0) {
                <div class="py-10 text-center text-sm text-slate-400">
                  Your watchlist is empty. Click &ldquo;+ Add Ticker&rdquo; above to track stocks.
                </div>
              } @else {
                @for (stock of watchlistStocks(); track stock.ticker) {
                  <div class="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-1 last:pb-1">
                    <button
                      type="button"
                      (click)="openAnalysis(stock.ticker)"
                      class="flex min-w-[170px] flex-1 items-center gap-3 text-left group cursor-pointer"
                    >
                      <div class="flex h-9 w-12 shrink-0 items-center justify-center rounded-lg border border-slate-800 bg-[#091020] font-mono text-xs font-bold text-blue-300 group-hover:border-blue-500/40">
                        {{ stock.ticker }}
                      </div>
                      <div class="min-w-0">
                        <div class="truncate text-sm font-semibold text-white group-hover:text-blue-300 transition">
                          {{ stock.name }}
                        </div>
                        <div class="truncate text-xs text-slate-400">{{ stock.sector }}</div>
                      </div>
                    </button>

                    <div class="flex items-center gap-3">
                      <div class="hidden sm:block">
                        <app-signal-badge [signal]="stock.signal" />
                      </div>
                      <div class="text-right tabular-nums min-w-[78px]">
                        <div class="text-sm font-semibold text-white">
                          \${{ stock.price | number:'1.2-2' }}
                        </div>
                        <div
                          class="text-xs font-medium"
                          [class]="stock.change >= 0 ? 'text-emerald-400' : 'text-rose-400'"
                        >
                          {{ stock.change_percent >= 0 ? '▲ +' : '▼ ' }}{{ stock.change_percent | number:'1.2-2' }}%
                        </div>
                      </div>
                      <div class="flex items-center gap-1">
                        <button
                          type="button"
                          title="Open AI Assistant"
                          (click)="openAssistant(stock.ticker)"
                          class="rounded-lg border border-slate-800 bg-[#091020] p-1.5 text-slate-400 hover:border-blue-500/40 hover:text-blue-300 transition cursor-pointer"
                        >
                          <mat-icon class="!text-sm !w-4 !h-4">smart_toy</mat-icon>
                        </button>
                        <button
                          type="button"
                          title="Remove from watchlist"
                          (click)="removeWatch(stock.ticker)"
                          class="rounded-lg border border-slate-800 bg-[#091020] p-1.5 text-slate-500 hover:border-rose-500/40 hover:text-rose-400 transition cursor-pointer"
                        >
                          <mat-icon class="!text-sm !w-4 !h-4">close</mat-icon>
                        </button>
                      </div>
                    </div>
                  </div>
                }
              }
            </div>
          </section>
        </div>

        <!-- Daily Market Trends + Signal Summaries -->
        <div class="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <!-- Daily Trends -->
          <section class="lg:col-span-6 rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5 space-y-4">
            <div class="flex items-center justify-between">
              <div>
                <h2 class="text-base font-semibold text-white">Daily Market Trends</h2>
                <p class="text-xs text-slate-400">Recent daily closes for the index proxy ETFs &amp; sector moves from tracked stocks</p>
              </div>
              <span class="rounded-md border border-slate-700 bg-slate-800/60 px-2 py-0.5 text-[11px] text-slate-300">
                Daily bars
              </span>
            </div>

            <div class="rounded-xl border border-slate-800/80 bg-[#091020] p-4 space-y-3">
              <h3 class="text-sm font-semibold text-slate-100">
                {{ overview()!.daily_trends.headline }}
              </h3>
              <p class="text-xs leading-relaxed text-slate-400">
                {{ overview()!.daily_trends.summary }}
              </p>
              <app-intraday-trend-chart [points]="overview()!.daily_trends.intraday_points" />
            </div>

            <div class="rounded-xl border border-slate-800/80 bg-[#091020] p-3.5">
              <div class="flex items-center justify-between text-xs mb-2">
                <span class="font-medium text-slate-300">Market Breadth (tracked stocks)</span>
                <span class="text-slate-400 tabular-nums">
                  {{ overview()!.daily_trends.advancing_count }} Up · {{ overview()!.daily_trends.declining_count }} Down
                </span>
              </div>
              <div class="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div class="bg-emerald-500" [style.width.%]="breadthAdvPct()"></div>
                <div class="bg-slate-600" [style.width.%]="breadthFlatPct()"></div>
                <div class="bg-rose-500" [style.width.%]="breadthDecPct()"></div>
              </div>
            </div>

            <div class="space-y-2">
              @for (sec of overview()!.daily_trends.sectors; track sec.sector) {
                <div class="flex items-center justify-between gap-3 rounded-xl border border-slate-800/60 bg-[#091020]/60 px-3.5 py-2.5">
                  <div class="min-w-0">
                    <div class="text-xs font-semibold text-slate-200">{{ sec.sector }}</div>
                    <div class="truncate text-[11px] text-slate-400">{{ sec.beginner_note }}</div>
                  </div>
                  <div class="text-right shrink-0 tabular-nums">
                    <span
                      class="text-xs font-semibold"
                      [class]="sec.change_percent >= 0 ? 'text-emerald-400' : 'text-rose-400'"
                    >
                      {{ sec.change_percent >= 0 ? '▲ +' : '▼ ' }}{{ sec.change_percent | number:'1.2-2' }}%
                    </span>
                    <div class="text-[10px] text-slate-500">{{ sec.mood }}</div>
                  </div>
                </div>
              }
            </div>
          </section>

          <!-- Signal Summaries -->
          <section class="lg:col-span-6 rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5 space-y-4">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 class="text-base font-semibold text-white">
                  Buy, Sell, Hold &amp; Watch Signals
                </h2>
                <p class="text-xs text-slate-400">
                  Signals based on available market data · Click to filter · Showing up to 6 tickers here — the full list is in Stock Analysis
                  <br />All ratings: medium-to-long-term view (3-6 months, up to 12 months) - no short-term/day-trading recommendations. Ratings are a 7-factor composite over 20-200 days - a single day's move, however large, does not by itself change a rating. Educational only - not financial advice. See a stock's analysis for the full disclaimer.
                </p>
              </div>
              @if (activeSignal() !== 'ALL') {
                <button
                  type="button"
                  (click)="activeSignal.set('ALL')"
                  class="text-xs font-medium text-blue-400 hover:text-blue-300 cursor-pointer"
                >
                  Show All
                </button>
              }
            </div>

            <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              @for (tile of signalTiles; track tile.type) {
                <button
                  type="button"
                  (click)="toggleSignalFilter(tile.type)"
                  class="rounded-xl border p-3 text-left transition cursor-pointer"
                  [class]="tile.color + (activeSignal() === tile.type ? ' ' + tile.ring : ' hover:brightness-110')"
                >
                  <div class="flex items-center justify-between">
                    <span class="text-[11px] font-bold tracking-wider">{{ tile.type }}</span>
                    <span class="text-lg font-bold tabular-nums">{{ countForSignal(tile.type) }}</span>
                  </div>
                  <div class="mt-1 text-[11px] opacity-80">{{ tile.desc }}</div>
                </button>
              }
            </div>

            <div class="space-y-2.5">
              @for (stock of filteredStocks(); track stock.ticker) {
                <div class="rounded-xl border border-slate-800/80 bg-[#091020] p-3.5 hover:border-slate-700 transition">
                  <div class="flex flex-wrap items-center justify-between gap-2">
                    <div class="flex flex-wrap items-center gap-2">
                      <span class="font-mono text-sm font-bold text-white">{{ stock.ticker }}</span>
                      <span class="text-xs text-slate-400">{{ stock.name }}</span>
                      <app-signal-badge [signal]="stock.signal" />
                    </div>
                    <div class="flex items-center gap-2 tabular-nums">
                      <span class="text-sm font-semibold text-white">\${{ stock.price | number:'1.2-2' }}</span>
                      <span
                        class="text-xs font-medium"
                        [class]="stock.change >= 0 ? 'text-emerald-400' : 'text-rose-400'"
                      >
                        {{ stock.change_percent >= 0 ? '▲ +' : '▼ ' }}{{ stock.change_percent | number:'1.2-2' }}%
                      </span>
                    </div>
                  </div>

                  <p class="mt-2 text-xs text-slate-300 leading-relaxed">
                    {{ stock.beginner_one_liner }}
                  </p>

                  <div class="mt-3 flex flex-wrap items-center justify-between gap-2">
                    <div class="flex flex-wrap items-center gap-2">
                      <app-risk-badge [level]="stock.risk_level" />
                    </div>
                    <div class="flex items-center gap-2">
                      <button
                        type="button"
                        (click)="openAnalysis(stock.ticker)"
                        class="rounded-lg border border-slate-700 bg-slate-800/70 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:border-blue-500/50 transition cursor-pointer"
                      >
                        Charts
                      </button>
                      <button
                        type="button"
                        (click)="openAssistant(stock.ticker)"
                        class="rounded-lg border border-blue-500/30 bg-blue-500/10 px-2.5 py-1 text-[11px] font-medium text-blue-300 hover:bg-blue-500/20 transition cursor-pointer"
                      >
                        AI Breakdown
                      </button>
                    </div>
                  </div>
                </div>
              }
            </div>
          </section>
        </div>
      </div>
    }
  `,
})
export class DashboardPageComponent implements OnInit {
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

  readonly watchlistStocks = computed<StockSummary[]>(() => {
    const ov = this.overview();
    if (!ov) return [];
    const map = new Map(ov.stocks.map((s) => [s.ticker, s]));
    return this.watchlist()
      .map((w) => map.get(w.ticker))
      .filter((s): s is StockSummary => Boolean(s));
  });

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

  openAnalysis(ticker: string): void {
    this.market.selectedTicker.set(ticker);
    this.router.navigate(['/analysis', ticker]);
  }

  openAssistant(ticker: string): void {
    this.market.selectedTicker.set(ticker);
    this.router.navigate(['/assistant'], { queryParams: { ticker } });
  }
}
