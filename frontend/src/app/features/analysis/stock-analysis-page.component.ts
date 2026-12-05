import { CommonModule } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatIconModule } from '@angular/material/icon';
import { ActivatedRoute, Router } from '@angular/router';
import { IntradayCandlePoint, StockDetail, StockSummary, Timeframe } from '../../core/models/api.models';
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
import {
  computePriceStance,
  PriceStanceMode,
} from './price-stance';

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
  ],
  template: `
    <div class="space-y-6">
      <!-- Header + Ticker Search -->
      <div class="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h1 class="text-2xl sm:text-3xl font-bold tracking-tight text-white">
            Stock Analysis
          </h1>
          <p class="mt-1 text-sm text-slate-400">
            Search any ticker to explore TradingView price charts, computed indicators, and beginner explanations.
          </p>
        </div>

        <div class="relative w-full lg:w-96">
          <form (ngSubmit)="submitSearch()">
            <div class="relative">
              <mat-icon class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 !text-lg !w-5 !h-5 text-slate-400">
                search
              </mat-icon>
              <input
                type="text"
                [ngModel]="searchQuery()"
                (ngModelChange)="searchQuery.set($event)"
                name="tickerSearch"
                (focus)="searchFocused.set(true)"
                (blur)="closeSearchSoon()"
                placeholder="Search ticker or company (e.g., AAPL, NVDA)..."
                class="w-full rounded-xl border border-slate-700/90 bg-[#0d1526] py-2.5 pl-10 pr-16 text-sm text-white placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
              />
              <button
                type="submit"
                class="absolute right-1.5 top-1/2 -translate-y-1/2 rounded-lg bg-blue-600 px-3 py-1 text-xs font-semibold text-white hover:bg-blue-500 cursor-pointer"
              >
                Go
              </button>
            </div>
          </form>

          @if (searchFocused()) {
            <div class="absolute z-30 mt-2 max-h-72 w-full overflow-y-auto rounded-xl border border-slate-700 bg-[#0d1526] p-1.5 shadow-2xl">
              @if (searchMatches().length === 0) {
                <div class="px-3 py-3 text-center text-xs text-slate-400">
                  No listed match. Press Go to look up an exact ticker symbol.
                </div>
              } @else {
                @for (item of searchMatches(); track item.ticker) {
                  <button
                    type="button"
                    (mousedown)="selectTicker(item.ticker)"
                    class="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-xs hover:bg-slate-800/80 cursor-pointer"
                  >
                    <div class="flex items-center gap-2.5">
                      <span class="font-mono font-bold text-blue-300 w-12">{{ item.ticker }}</span>
                      <div>
                        <div class="font-medium text-slate-100">{{ item.name }}</div>
                        <div class="text-[11px] text-slate-400">{{ item.sector }}</div>
                      </div>
                    </div>
                    <div class="text-right tabular-nums">
                      <div class="font-semibold text-white">\${{ item.price | number:'1.2-2' }}</div>
                      <div [class]="item.change >= 0 ? 'text-emerald-400' : 'text-rose-400'">
                        {{ item.change_percent >= 0 ? '▲ +' : '▼ ' }}{{ item.change_percent | number:'1.2-2' }}%
                      </div>
                    </div>
                  </button>
                }
              }
            </div>
          }
        </div>
      </div>

      @if (notFoundMsg()) {
        <div class="rounded-xl border border-amber-500/35 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
          {{ notFoundMsg() }}
        </div>
      }

      <!-- Quick Ticker Pills -->
      <div class="flex items-center gap-2 overflow-x-auto pb-1">
        <span class="text-xs font-medium text-slate-400 shrink-0">Tickers:</span>
        @for (s of allStocks(); track s.ticker) {
          <button
            type="button"
            (click)="selectTicker(s.ticker)"
            class="shrink-0 rounded-lg border px-2.5 py-1 font-mono text-xs font-semibold transition cursor-pointer"
            [class]="
              s.ticker === detail()?.ticker
                ? 'border-blue-500 bg-blue-600/20 text-blue-200'
                : 'border-slate-800 bg-[#0d1526] text-slate-400 hover:border-slate-700 hover:text-slate-200'
            "
          >
            {{ s.ticker }}
          </button>
        }
      </div>

      @if (loading()) {
        @if (loadingSummary(); as summary) {
          <section class="rounded-2xl border border-slate-800 bg-[#0d1526] p-5" role="status" aria-live="polite">
            <div class="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div class="flex flex-wrap items-center gap-2.5">
                  <span class="rounded-lg border border-blue-500/30 bg-blue-500/10 px-2.5 py-1 font-mono text-sm font-bold text-blue-300">
                    {{ summary.ticker }}
                  </span>
                  <h2 class="text-xl font-bold text-white">{{ summary.name }}</h2>
                  <app-signal-badge [signal]="summary.signal" size="md" />
                  <app-risk-badge [level]="summary.risk_level" />
                </div>
                <p class="mt-1.5 text-xs text-slate-400">
                  {{ summary.sector }} · Latest stored price:
                  \${{ summary.price | number:'1.2-2' }}
                  ({{ summary.change_percent >= 0 ? '▲ +' : '▼ ' }}{{ summary.change_percent | number:'1.2-2' }}%)
                </p>
                <p class="mt-2 text-sm text-slate-300">{{ summary.beginner_one_liner }}</p>
              </div>
              <div class="flex shrink-0 items-center gap-3 text-sm text-slate-400">
                <span class="h-8 w-8 animate-spin rounded-full border-4 border-slate-700 border-t-blue-400" aria-hidden="true"></span>
                <span>Loading full history and indicators...</span>
              </div>
            </div>
          </section>
        } @else {
          <div class="flex min-h-40 items-center justify-center gap-3 rounded-2xl border border-slate-800 bg-[#0d1526] text-sm text-slate-400" role="status" aria-live="polite">
            <span class="h-8 w-8 animate-spin rounded-full border-4 border-slate-700 border-t-blue-400" aria-hidden="true"></span>
            <span>Loading {{ loadingTicker() }} stock details...</span>
          </div>
        }
      } @else if (detail()) {
        <!-- Stock Summary + Price Chart -->
        <section class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5 space-y-5" [ngClass]="detail()!.signal === 'BUY' ? 'border-emerald-500/40' : detail()!.signal === 'SELL' ? 'border-rose-500/40' : detail()!.signal === 'WATCH' ? 'border-amber-500/40' : 'border-blue-500/40'">
          <div class="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
            <div>
              <div class="flex flex-wrap items-center gap-2.5">
                <span class="rounded-lg border border-blue-500/30 bg-blue-500/10 px-2.5 py-1 font-mono text-sm font-bold text-blue-300">
                  {{ detail()!.ticker }}
                </span>
                <h2 class="text-xl sm:text-2xl font-bold text-white">{{ detail()!.name }}</h2>
                <app-signal-badge [signal]="detail()!.signal" size="md" />
                <span class="rounded-full border border-violet-500/30 bg-violet-500/10 px-2.5 py-1 text-[11px] font-semibold text-violet-200" [title]="detail()!.signal_breakdown.horizon_detail">{{ detail()!.signal_breakdown.horizon_label }}</span>
                <app-risk-badge [level]="detail()!.risk_level" />
              </div>
              <p class="mt-1.5 text-xs text-slate-400">
                {{ detail()!.sector }} · Market Cap {{ detail()!.market_cap }} · P/E {{ detail()!.pe_ratio }} · Dividend {{ detail()!.dividend_yield }} · Latest Bar: {{ detail()!.latest_bar_date }}
              </p>
              <p class="mt-2 text-sm text-slate-300">{{ detail()!.beginner_one_liner }}</p>
            </div>

            <div class="flex flex-col items-start md:items-end gap-2">
              <div class="flex items-baseline gap-3 tabular-nums">
                <span class="text-3xl font-bold text-white">
                  \${{ detail()!.price | number:'1.2-2' }}
                </span>
                <span
                  class="text-sm font-semibold"
                  [class]="detail()!.change >= 0 ? 'text-emerald-400' : 'text-rose-400'"
                >
                  {{ detail()!.change >= 0 ? '▲ +' : '▼ -' }}\${{ Math.abs(detail()!.change) | number:'1.2-2' }}
                  ({{ detail()!.change_percent >= 0 ? '▲ +' : '▼ ' }}{{ detail()!.change_percent | number:'1.2-2' }}%)
                </span>
              </div>

              <div class="flex flex-wrap gap-2">
                <button
                  type="button"
                  (click)="toggleWatchlist(detail()!.ticker)"
                  class="rounded-xl border px-3 py-1.5 text-xs font-semibold transition cursor-pointer"
                  [class]="
                    inWatchlist()
                      ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                      : 'border-slate-700 bg-[#091020] text-slate-200 hover:border-blue-500/40'
                  "
                >
                  {{ inWatchlist() ? 'In Watchlist' : '+ Add to Watchlist' }}
                </button>
                <button
                  type="button"
                  (click)="openAssistant(detail()!.ticker)"
                  class="rounded-xl bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500 transition cursor-pointer"
                >
                  Explain in AI Assistant
                </button>
              </div>
            </div>
          </div>

          @if (watchlistError()) {
            <div class="rounded-xl border border-amber-500/35 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
              {{ watchlistError() }}
            </div>
          }

          <!-- Chart Controls -->
          <div class="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800/80 pt-4">
            <div class="flex flex-wrap items-center gap-2">
              <div class="inline-flex rounded-xl border border-slate-800 bg-[#091020] p-1">
                @for (tf of timeframes; track tf) {
                  <button
                    type="button"
                    (click)="setTimeframe(tf)"
                    class="rounded-lg px-3 py-1 text-xs font-semibold transition cursor-pointer"
                    [class]="timeframe() === tf ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-slate-200'"
                  >
                    {{ tf }}
                  </button>
                }
              </div>

              <div class="inline-flex rounded-xl border border-slate-800 bg-[#091020] p-1">
                <button
                  type="button"
                  (click)="chartStyle.set('area')"
                  class="rounded-lg px-2.5 py-1 text-xs font-medium cursor-pointer"
                  [class]="chartStyle() === 'area' ? 'bg-slate-700 text-white' : 'text-slate-400'"
                >
                  Line
                </button>
                <button
                  type="button"
                  (click)="chartStyle.set('candles')"
                  class="rounded-lg px-2.5 py-1 text-xs font-medium cursor-pointer"
                  [class]="chartStyle() === 'candles' ? 'bg-slate-700 text-white' : 'text-slate-400'"
                >
                  Candles
                </button>
              </div>
            </div>

            <div class="flex flex-wrap items-center gap-2">
              <button
                type="button"
                (click)="showSma20.set(!showSma20())"
                class="inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium cursor-pointer"
                [class]="showSma20() ? 'border-blue-500/40 bg-blue-500/15 text-blue-300' : 'border-slate-800 bg-[#091020] text-slate-400'"
              >
                <span class="h-2 w-2 rounded-full bg-blue-400"></span>
                20-Day Avg
              </button>
              <button
                type="button"
                (click)="showSma50.set(!showSma50())"
                class="inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium cursor-pointer"
                [class]="showSma50() ? 'border-amber-500/40 bg-amber-500/15 text-amber-300' : 'border-slate-800 bg-[#091020] text-slate-400'"
              >
                <span class="h-2 w-2 rounded-full bg-amber-400"></span>
                50-Day Avg
              </button>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-2 text-xs">
            <span class="font-medium text-slate-300">
              Range change ({{ timeframe() }}):
              <span [class]="rangeChange() >= 0 ? 'text-emerald-400' : 'text-rose-400'">
                {{ rangeChange() >= 0 ? '▲ +' : '▼ ' }}{{ rangeChange() | number:'1.2-2' }}%
              </span>
            </span>
            <span class="text-slate-500">first vs last close in the selected range · indicator calculations always use the full stored history, but each panel below is only displayed when the selected view has enough days for it to be meaningful</span>
          </div>

          @if (timeframe() === '1D' && intradayNote()) {
            <div class="rounded-xl border border-amber-500/35 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
              {{ intradayNote() }}
            </div>
          }

          <app-price-lightweight-chart
            [history]="detail()!.history"
            [series]="detail()!.indicators.series"
            [timeframe]="timeframe()"
            [intradayPoints]="intradayPoints()"
            [chartStyle]="chartStyle()"
            [showSma20]="showSma20()"
            [showSma50]="showSma50()"
          />

          <!-- Historical Performance + 52-Week Range -->
          <div class="grid grid-cols-1 gap-4 border-t border-slate-800/80 pt-4 lg:grid-cols-12">
            <div class="lg:col-span-7">
              <div class="text-xs font-semibold text-slate-300 mb-2.5">
                Historical Price Performance
              </div>
              <div class="grid grid-cols-2 sm:grid-cols-5 gap-2">
                @for (stat of perfStats(); track stat.label) {
                  <div class="rounded-xl border border-slate-800/80 bg-[#091020] p-2.5 text-center">
                    <div class="text-[11px] text-slate-400">{{ stat.label }}</div>
                    <div
                      class="mt-1 text-sm font-bold tabular-nums"
                      [class]="stat.pct >= 0 ? 'text-emerald-400' : 'text-rose-400'"
                    >
                      {{ stat.pct >= 0 ? '▲ +' : '▼ ' }}{{ stat.pct | number:'1.2-2' }}%
                    </div>
                  </div>
                }
              </div>
            </div>

            <div class="lg:col-span-5 rounded-xl border border-slate-800/80 bg-[#091020] p-3.5 flex flex-col justify-center">
              <div class="flex items-center justify-between text-xs mb-2">
                <span class="font-semibold text-slate-300">52-Week Range</span>
                <span class="text-[11px] text-slate-400">Position: {{ range52Pct() }}%</span>
              </div>
              <div class="relative h-2.5 w-full rounded-full bg-slate-800">
                <div class="h-full w-full rounded-full bg-gradient-to-r from-rose-500 via-blue-500 to-emerald-500 opacity-70"></div>
                <div
                  class="absolute top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-blue-500 shadow"
                  [style.left.%]="range52Pct()"
                ></div>
              </div>
              <div class="mt-2 flex justify-between text-xs tabular-nums text-slate-400">
                <span>Low: \${{ detail()!.week52_low | number:'1.2-2' }}</span>
                <span>High: \${{ detail()!.week52_high | number:'1.2-2' }}</span>
              </div>
            </div>
          </div>
        </section>

        <!-- Why this rating? (transparent signal scoring) -->
        @if (timeframe() === '1D' || timeframe() === '5D') {
          <div class="rounded-2xl border border-blue-500/30 bg-blue-500/10 px-4 py-3 text-xs leading-relaxed text-blue-100">
            <span class="font-semibold">Short view selected:</span>
            {{ detail()!.signal_breakdown.short_term_note }}
            The rating shown on this page is the 3-6 month rating - there is no short-term rating for this view.
          </div>
        }
        <app-signal-breakdown [breakdown]="detail()!.signal_breakdown" />

        <section
          class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5 space-y-4"
          aria-labelledby="your-price-heading"
        >
          <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h2 id="your-price-heading" class="text-lg font-bold text-white">Your price</h2>
              <p class="mt-1 text-xs text-slate-400">
                See how the current model rating applies to a price you bought at or are considering.
              </p>
            </div>
            <div class="flex flex-wrap items-center gap-2">
              <app-signal-badge [signal]="detail()!.signal_breakdown.signal" />
              <span
                class="inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium"
                [class]="riskClass(detail()!.signal_breakdown.risk_level)"
              >
                Risk: {{ detail()!.signal_breakdown.risk_level }}
              </span>
            </div>
          </div>

          <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <span class="mb-1.5 block text-xs font-medium text-slate-300">Price context</span>
              <div
                role="group"
                aria-label="Price context"
                class="inline-flex w-full rounded-xl border border-slate-800 bg-[#091020] p-1"
              >
                <button
                  type="button"
                  (click)="priceMode.set('bought')"
                  [attr.aria-pressed]="priceMode() === 'bought'"
                  class="flex-1 rounded-lg px-3 py-2 text-xs font-semibold transition cursor-pointer"
                  [class]="priceMode() === 'bought' ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-slate-200'"
                >
                  I bought at
                </button>
                <button
                  type="button"
                  (click)="priceMode.set('considering')"
                  [attr.aria-pressed]="priceMode() === 'considering'"
                  class="flex-1 rounded-lg px-3 py-2 text-xs font-semibold transition cursor-pointer"
                  [class]="priceMode() === 'considering' ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-slate-200'"
                >
                  I'm considering
                </button>
              </div>
            </div>

            <label class="block">
              <span class="mb-1.5 block text-xs font-medium text-slate-300">Price (USD)</span>
              <input
                type="number"
                inputmode="decimal"
                min="0.01"
                step="any"
                name="yourPrice"
                placeholder="Enter a price"
                [ngModel]="enteredPrice()"
                (ngModelChange)="enteredPrice.set($event)"
                class="w-full rounded-xl border border-slate-700 bg-[#091020] px-4 py-2.5 text-sm text-white placeholder:text-slate-500 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
            </label>
          </div>

          @if (priceStance(); as stance) {
            <div class="rounded-xl border border-slate-800/80 bg-[#091020] p-4 space-y-3" aria-live="polite">
              <div class="flex flex-wrap items-center gap-2 text-sm font-semibold" [class]="priceMoveClass(stance.pnlPercent)">
                <span aria-hidden="true">{{ priceMoveSymbol(stance.pnlPercent) }}</span>
                @if (priceMode() === 'considering' || stance.positionBand === 'even') {
                  <span class="rounded-md border border-current/20 px-2 py-0.5 font-mono text-xs">
                    {{ stance.pnlPercent > 0 ? '+' : '' }}{{ stance.pnlPercent | number:'1.1-1' }}%
                  </span>
                }
                <span>{{ stance.positionLine }}</span>
              </div>
              @if (stance.trendNote) {
                <p class="text-xs leading-relaxed text-slate-300">{{ stance.trendNote }}</p>
              }
              <div class="border-t border-slate-800/80 pt-3">
                <h3 class="text-sm font-bold text-white">{{ stance.stanceHeadline }}</h3>
                <p class="mt-1 text-xs leading-relaxed text-slate-300">{{ stance.stanceExplanation }}</p>
              </div>
            </div>
          } @else {
            <p class="rounded-xl border border-slate-800/80 bg-[#091020] px-4 py-3 text-xs text-slate-400" role="status">
              Enter a price to see how the rating applies at that price
            </p>
          }

          <p class="text-xs leading-relaxed text-slate-400">
            This interpretation uses the model's 3-6 month horizon.
          </p>
          <p class="border-t border-slate-800/70 pt-3 text-[11px] leading-relaxed text-slate-500">
            {{ detail()!.signal_breakdown.disclaimer }}
          </p>
        </section>

        <!-- Technical Indicators with Simple Beginner Explanations -->
        <section>
          <div class="mb-3">
            <h2 class="text-lg font-bold text-white">Indicators Made Simple</h2>
            <p class="text-xs text-slate-400">
              All RSI, MACD, Moving Average, and Volume values are computed in the Python backend from stored historical bars.
              Indicators appear only when the selected period has enough data for them to mean something - on short views like 1D or 5D they are hidden instead of showing misleading numbers.
            </p>
          </div>

          <div class="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <!-- RSI -->
            <div class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5 space-y-4" [class.opacity-60]="!showRsi()">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <h3 class="text-base font-semibold text-white">
                  RSI (14-Day Momentum)@if (showRsi()) { · {{ detail()!.indicators.latest_rsi14 | number:'1.1-1' }} }
                </h3>
                @if (showRsi()) {
                  <span [class]="toneBadgeClass(detail()!.indicators.rsi_explanation.tone)">
                    {{ detail()!.indicators.rsi_explanation.status_label }}
                  </span>
                } @else {
                  <span class="inline-flex items-center rounded-full border border-slate-600/60 bg-slate-700/30 px-2.5 py-0.5 text-[11px] font-semibold text-slate-300">Not shown on {{ timeframe() }} view</span>
                }
              </div>
              @if (showRsi()) {

              <app-indicator-lightweight-chart
                [series]="detail()!.indicators.series"
                [timeframe]="timeframe()"
                mode="rsi"
              />

              <div class="rounded-xl border border-slate-800/80 bg-[#091020] p-3.5 space-y-2 text-xs">
                <p class="text-slate-200 leading-relaxed">
                  <strong class="text-blue-300">What this means now: </strong>
                  {{ detail()!.indicators.rsi_explanation.simple_meaning }}
                </p>
                <p class="text-slate-400 leading-relaxed">
                  {{ detail()!.indicators.rsi_explanation.what_it_is }}
                </p>
              </div>
              } @else {
              <div class="rounded-xl border border-dashed border-slate-700/80 bg-[#091020] p-4 text-center space-y-2.5">
                <div class="text-xs font-semibold uppercase tracking-wide text-slate-400">Not shown on {{ timeframe() }} view</div>
                <p class="text-xs leading-relaxed text-slate-400">RSI needs at least 30 trading days in view to be meaningful - a 14-day momentum reading on a handful of days is mostly noise.</p>
                <button type="button" (click)="setTimeframe('3M')" class="rounded-lg border border-blue-500/40 bg-blue-500/10 px-3 py-1.5 text-xs font-semibold text-blue-300 hover:bg-blue-500/20 cursor-pointer">Switch to 3M view</button>
              </div>
              }
            </div>

            <!-- MACD -->
            <div class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5 space-y-4" [class.opacity-60]="!showMacd()">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <h3 class="text-base font-semibold text-white">
                  MACD (Trend Direction)@if (showMacd()) { · {{ detail()!.indicators.latest_macd | number:'1.2-2' }} }
                </h3>
                @if (showMacd()) {
                  <span [class]="toneBadgeClass(detail()!.indicators.macd_explanation.tone)">
                    {{ detail()!.indicators.macd_explanation.status_label }}
                  </span>
                } @else {
                  <span class="inline-flex items-center rounded-full border border-slate-600/60 bg-slate-700/30 px-2.5 py-0.5 text-[11px] font-semibold text-slate-300">Not shown on {{ timeframe() }} view</span>
                }
              </div>
              @if (showMacd()) {

              <app-indicator-lightweight-chart
                [series]="detail()!.indicators.series"
                [timeframe]="timeframe()"
                mode="macd"
              />

              <div class="rounded-xl border border-slate-800/80 bg-[#091020] p-3.5 space-y-2 text-xs">
                <p class="text-slate-200 leading-relaxed">
                  <strong class="text-blue-300">What this means now: </strong>
                  {{ detail()!.indicators.macd_explanation.simple_meaning }}
                </p>
                <p class="text-slate-400 leading-relaxed">
                  {{ detail()!.indicators.macd_explanation.what_it_is }}
                </p>
              </div>
              } @else {
              <div class="rounded-xl border border-dashed border-slate-700/80 bg-[#091020] p-4 text-center space-y-2.5">
                <div class="text-xs font-semibold uppercase tracking-wide text-slate-400">Not shown on {{ timeframe() }} view</div>
                <p class="text-xs leading-relaxed text-slate-400">MACD needs at least 60 trading days in view - its 26-day average plus signal line cannot settle on a short window.</p>
                <button type="button" (click)="setTimeframe('3M')" class="rounded-lg border border-blue-500/40 bg-blue-500/10 px-3 py-1.5 text-xs font-semibold text-blue-300 hover:bg-blue-500/20 cursor-pointer">Switch to 3M view</button>
              </div>
              }
            </div>

            <!-- Moving Averages -->
            <div class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5 space-y-4" [class.opacity-60]="!showMa()">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <h3 class="text-base font-semibold text-white">
                  Moving Averages (20D, 50D &amp; 200D)
                </h3>
                @if (showMa()) {
                  <span [class]="toneBadgeClass(detail()!.indicators.moving_averages_explanation.tone)">
                    {{ detail()!.indicators.moving_averages_explanation.status_label }}
                  </span>
                } @else {
                  <span class="inline-flex items-center rounded-full border border-slate-600/60 bg-slate-700/30 px-2.5 py-0.5 text-[11px] font-semibold text-slate-300">Not shown on {{ timeframe() }} view</span>
                }
              </div>
              @if (showMa()) {

              <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div class="rounded-xl border border-slate-800 bg-[#091020] p-3">
                  <div class="text-[11px] text-slate-400">Current Price</div>
                  <div class="mt-1 text-base font-bold text-white tabular-nums">
                    \${{ detail()!.price | number:'1.2-2' }}
                  </div>
                </div>
                <div class="rounded-xl border border-blue-500/25 bg-[#091020] p-3">
                  <div class="text-[11px] text-blue-300">20-Day Avg</div>
                  <div class="mt-1 text-base font-bold text-white tabular-nums">
                    \${{ detail()!.indicators.latest_sma20 | number:'1.2-2' }}
                  </div>
                </div>
                <div class="rounded-xl border border-amber-500/25 bg-[#091020] p-3" [class.opacity-50]="!sma50Available()">
                  <div class="text-[11px] text-amber-300">50-Day Avg</div>
                  @if (sma50Available()) {
                    <div class="mt-1 text-base font-bold text-white tabular-nums">
                      \${{ detail()!.indicators.latest_sma50 | number:'1.2-2' }}
                    </div>
                  } @else {
                    <div class="mt-1 text-[11px] leading-snug text-slate-400">Needs 50 trading days in view - switch to 3M</div>
                  }
                </div>
                <div class="rounded-xl border border-violet-500/25 bg-[#091020] p-3" [class.opacity-50]="!sma200Available()">
                  <div class="text-[11px] text-violet-300">200-Day Avg (long-term)</div>
                  @if (sma200Available()) {
                    <div class="mt-1 text-base font-bold text-white tabular-nums">
                      \${{ detail()!.indicators.latest_sma200 | number:'1.2-2' }}
                    </div>
                  } @else {
                    <div class="mt-1 text-[11px] leading-snug text-slate-400">Needs 200 days of stored history ({{ totalBars() }} stored so far)</div>
                  }
                </div>
              </div>

              <div class="rounded-xl border border-slate-800/80 bg-[#091020] p-3.5 space-y-2 text-xs">
                <p class="text-slate-200 leading-relaxed">
                  <strong class="text-blue-300">What this means now: </strong>
                  {{ detail()!.indicators.moving_averages_explanation.simple_meaning }}
                </p>
                <p class="text-slate-400 leading-relaxed">
                  {{ detail()!.indicators.moving_averages_explanation.what_it_is }}
                </p>
              </div>
              } @else {
              <div class="rounded-xl border border-dashed border-slate-700/80 bg-[#091020] p-4 text-center space-y-2.5">
                <div class="text-xs font-semibold uppercase tracking-wide text-slate-400">Not shown on {{ timeframe() }} view</div>
                <p class="text-xs leading-relaxed text-slate-400">Moving averages need at least 20 trading days in view - a 20-day average cannot be drawn from a shorter window.</p>
                <button type="button" (click)="setTimeframe('1M')" class="rounded-lg border border-blue-500/40 bg-blue-500/10 px-3 py-1.5 text-xs font-semibold text-blue-300 hover:bg-blue-500/20 cursor-pointer">Switch to 1M view</button>
              </div>
              }
            </div>

            <!-- Volume -->
            <div class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5 space-y-4" [class.opacity-60]="!showVolume()">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <h3 class="text-base font-semibold text-white">
                  Trading Volume
                </h3>
                @if (showVolume()) {
                  <span [class]="toneBadgeClass(detail()!.indicators.volume_explanation.tone)">
                    {{ detail()!.indicators.volume_explanation.status_label }}
                  </span>
                } @else {
                  <span class="inline-flex items-center rounded-full border border-slate-600/60 bg-slate-700/30 px-2.5 py-0.5 text-[11px] font-semibold text-slate-300">Not shown on {{ timeframe() }} view</span>
                }
              </div>
              @if (showVolume()) {

              <app-indicator-lightweight-chart
                [series]="detail()!.indicators.series"
                [timeframe]="timeframe()"
                mode="volume"
                [avgVolume20]="detail()!.indicators.avg_volume20"
              />

              <div class="rounded-xl border border-slate-800/80 bg-[#091020] p-3.5 space-y-2 text-xs">
                <p class="text-slate-200 leading-relaxed">
                  <strong class="text-blue-300">What this means now: </strong>
                  {{ detail()!.indicators.volume_explanation.simple_meaning }}
                </p>
                <p class="text-slate-400 leading-relaxed">
                  {{ detail()!.indicators.volume_explanation.what_it_is }}
                </p>
              </div>
              } @else {
              <div class="rounded-xl border border-dashed border-slate-700/80 bg-[#091020] p-4 text-center space-y-2.5">
                <div class="text-xs font-semibold uppercase tracking-wide text-slate-400">Not shown on {{ timeframe() }} view</div>
                <p class="text-xs leading-relaxed text-slate-400">The volume comparison needs at least 20 trading days in view - today's volume is only meaningful against a 20-day average.</p>
                <button type="button" (click)="setTimeframe('1M')" class="rounded-lg border border-blue-500/40 bg-blue-500/10 px-3 py-1.5 text-xs font-semibold text-blue-300 hover:bg-blue-500/20 cursor-pointer">Switch to 1M view</button>
              </div>
              }
            </div>
          </div>
        </section>
      }
    </div>
  `,
})
export class StockAnalysisPageComponent implements OnInit {
  private readonly market = inject(MarketService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  readonly Math = Math;

  readonly timeframes: Timeframe[] = ['1D', '5D', '1M', '3M', '6M', 'YTD', '1Y', '5Y', 'ALL'];
  readonly allStocks = signal<StockSummary[]>([]);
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
  readonly priceMode = signal<PriceStanceMode>('bought');
  readonly priceStance = computed(() => {
    const stock = this.detail();
    if (!stock) return null;
    return computePriceStance(
      {
        signal: stock.signal_breakdown.signal,
        trend_bias: stock.signal_breakdown.trend_bias,
        latest_close: stock.price,
        latest_sma200: this.sma200Available()
          ? stock.indicators.latest_sma200
          : null,
      },
      this.enteredPrice(),
      this.priceMode()
    );
  });

  async ngOnInit(): Promise<void> {
    this.route.paramMap.subscribe((params) => {
      const ticker =
        params.get('ticker')?.toUpperCase() || this.market.selectedTicker() || 'AAPL';
      void this.loadStock(ticker);
    });

    const stocksRequest = this.market.searchStocks('').then((list) => {
      this.allStocks.set(list);
    });
    const watchlistRequest = this.market.loadWatchlist();
    await Promise.all([stocksRequest, watchlistRequest]);
  }

  async loadStock(ticker: string): Promise<void> {
    const normalizedTicker = ticker.trim().toUpperCase();
    if (normalizedTicker !== this.loadingTicker()) this.enteredPrice.set('');
    this.loadingTicker.set(normalizedTicker);
    this.intradayPoints.set(null);
    this.intradayNote.set(null);
    this.detail.set(null);
    this.loading.set(true);
    this.notFoundMsg.set(null);
    try {
      const data = await this.market.getStockDetail(normalizedTicker);
      this.detail.set(data);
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
      positive: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
      neutral: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
      caution: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
      negative: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    };
    return `inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${map[tone]}`;
  }

  priceMoveClass(pnlPercent: number): string {
    if (pnlPercent > 0) return 'text-emerald-300';
    if (pnlPercent < 0) return 'text-rose-300';
    return 'text-slate-300';
  }

  priceMoveSymbol(pnlPercent: number): string {
    if (pnlPercent > 0) return '▲';
    if (pnlPercent < 0) return '▼';
    return '•';
  }

  riskClass(level: string): string {
    if (level === 'High') return 'bg-rose-500/15 text-rose-300 border-rose-500/40';
    if (level === 'Elevated') return 'bg-amber-500/15 text-amber-300 border-amber-500/40';
    if (level === 'Moderate') return 'bg-blue-500/15 text-blue-300 border-blue-500/40';
    return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40';
  }
}
