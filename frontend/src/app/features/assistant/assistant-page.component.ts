import { CommonModule } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatIconModule } from '@angular/material/icon';
import { ActivatedRoute, Router } from '@angular/router';
import { StockDetail } from '../../core/models/api.models';
import { SignalBreakdownComponent } from '../../shared/components/signal-breakdown.component';
import { MarketService } from '../../core/services/market.service';
import {
  RiskBadgeComponent,
  SignalBadgeComponent,
  SourceBadgeComponent,
  TrendBiasBadgeComponent,
} from '../../shared/components/signal-badge.component';

@Component({
  selector: 'app-assistant-page',
  standalone: true,
  imports: [
    CommonModule, FormsModule, MatIconModule,
    SignalBadgeComponent, RiskBadgeComponent, SourceBadgeComponent, TrendBiasBadgeComponent,
    SignalBreakdownComponent,
  ],
  template: `
    <div class="space-y-6">
      <div>
        <h1 class="text-2xl sm:text-3xl font-bold tracking-tight text-white">AI Trading Assistant</h1>
        <p class="mt-1 text-sm text-slate-400">
          Plain-English explanations generated from the indicators actually computed for each detail()!.
          Educational analysis only - not financial advice, and this app never places trades.
        </p>
      </div>

      <div class="flex flex-col gap-3 sm:flex-row">
        <form (ngSubmit)="loadTicker()" class="flex gap-2">
          <input
            type="text" [(ngModel)]="tickerInput" name="tickerInput"
            placeholder="Ticker, e.g. AAPL"
            class="w-44 rounded-xl border border-slate-700 bg-[#0d1526] px-3.5 py-2 text-sm uppercase text-white placeholder:normal-case placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
          />
          <button type="submit" class="rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 cursor-pointer">
            Analyze
          </button>
        </form>
        <button type="button" (click)="router.navigate(['/analysis', ticker()])"
          class="rounded-xl border border-slate-700 bg-[#0f192e] px-4 py-2 text-sm font-medium text-slate-200 hover:border-blue-500/50 cursor-pointer">
          Open full charts for {{ ticker() }}
        </button>
      </div>

      @if (loading()) {
        <div class="rounded-2xl border border-slate-800 bg-[#0d1526] p-12 text-center text-sm text-slate-400">
          Loading {{ ticker() }} and computing its indicators...
          <div class="mt-1 text-xs text-slate-500">A ticker opened for the first time may take longer - its real history is being fetched and stored.</div>
        </div>
      } @else if (errorMsg()) {
        <div class="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">{{ errorMsg() }}</div>
      } @else if (detail()) {
        <section class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5 space-y-4" [ngClass]="detail()!.signal === 'BUY' ? 'border-emerald-500/40' : detail()!.signal === 'SELL' ? 'border-rose-500/40' : detail()!.signal === 'WATCH' ? 'border-amber-500/40' : 'border-blue-500/40'">
          <div class="flex flex-wrap items-center gap-2.5">
            <span class="rounded-lg border border-blue-500/30 bg-blue-500/10 px-2.5 py-1 font-mono text-sm font-bold text-blue-300">{{ detail()!.ticker }}</span>
            <h2 class="text-xl font-bold text-white">{{ detail()!.name }}</h2>
            <app-signal-badge [signal]="detail()!.signal" size="md" />
                <span class="rounded-full border border-violet-500/30 bg-violet-500/10 px-2.5 py-1 text-[11px] font-semibold text-violet-200" [title]="detail()!.signal_breakdown.horizon_detail">{{ detail()!.signal_breakdown.horizon_label }}</span>
            <app-trend-bias-badge [bias]="detail()!.trend_bias" />
            <app-risk-badge [level]="detail()!.risk_level" />
            <app-source-badge [source]="detail()!.data_source" />
          </div>
          <div class="text-2xl font-bold text-white tabular-nums">
            \${{ detail()!.price | number:'1.2-2' }}
            <span class="text-sm font-semibold" [class]="detail()!.change >= 0 ? 'text-emerald-400' : 'text-rose-400'">
              {{ detail()!.change_percent >= 0 ? '▲ +' : '▼ ' }}{{ detail()!.change_percent | number:'1.2-2' }}% latest session
            </span>
          </div>
          <p class="text-sm leading-relaxed text-slate-300">{{ detail()!.ai_summary }}</p>

          <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div class="rounded-xl border border-emerald-500/25 bg-[#091020] p-4">
              <h3 class="text-sm font-semibold text-emerald-300">What looks positive (from the numbers)</h3>
              @if (detail()!.key_bullish_points.length === 0) {
                <p class="mt-2 text-xs text-slate-400">No positive indicator conditions are currently met for this detail()!.</p>
              } @else {
                <ul class="mt-2 list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-slate-300">
                  @for (pt of detail()!.key_bullish_points; track pt) { <li>{{ pt }}</li> }
                </ul>
              }
            </div>
            <div class="rounded-xl border border-amber-500/25 bg-[#091020] p-4">
              <h3 class="text-sm font-semibold text-amber-300">Risks &amp; warnings (from the numbers)</h3>
              <ul class="mt-2 list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-slate-300">
                @for (w of detail()!.risk_warnings; track w) { <li>{{ w }}</li> }
              </ul>
            </div>
          </div>

          @if (detail()!.opportunities.length) {
            <div>
              <h3 class="text-sm font-semibold text-white">Opportunities to watch</h3>
              <div class="mt-2 grid grid-cols-1 gap-3 md:grid-cols-2">
                @for (opp of detail()!.opportunities; track opp.title) {
                  <div class="rounded-xl border border-slate-800 bg-[#091020] p-4">
                    <div class="text-[11px] font-semibold uppercase tracking-wide text-blue-300">{{ opp.type }}</div>
                    <div class="mt-1 text-sm font-semibold text-slate-100">{{ opp.title }}</div>
                    <p class="mt-1 text-xs leading-relaxed text-slate-400">{{ opp.description }}</p>
                    <div class="mt-2 text-xs font-medium text-slate-300">Level: {{ opp.trigger_price_range }}</div>
                  </div>
                }
              </div>
            </div>
          }

          <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div class="rounded-xl border border-slate-800 bg-[#091020] p-3"><div class="text-[11px] text-slate-400">RSI (14)</div><div class="mt-1 text-base font-bold text-white tabular-nums">{{ detail()!.indicators.latest_rsi14 | number:'1.1-1' }}</div></div>
            <div class="rounded-xl border border-slate-800 bg-[#091020] p-3"><div class="text-[11px] text-slate-400">MACD</div><div class="mt-1 text-base font-bold text-white tabular-nums">{{ detail()!.indicators.latest_macd | number:'1.2-2' }}</div></div>
            <div class="rounded-xl border border-slate-800 bg-[#091020] p-3"><div class="text-[11px] text-slate-400">20-Day Avg</div><div class="mt-1 text-base font-bold text-white tabular-nums">\${{ detail()!.indicators.latest_sma20 | number:'1.2-2' }}</div></div>
            <div class="rounded-xl border border-slate-800 bg-[#091020] p-3"><div class="text-[11px] text-slate-400">50-Day Avg</div><div class="mt-1 text-base font-bold text-white tabular-nums">\${{ detail()!.indicators.latest_sma50 | number:'1.2-2' }}</div></div>
          </div>
        </section>

        <p class="text-[11px] leading-relaxed text-slate-500">{{ detail()!.signal_breakdown.short_term_note }}</p>
        <app-signal-breakdown [breakdown]="detail()!.signal_breakdown" />

        <section class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5 space-y-4">
          <h3 class="text-base font-semibold text-white">Ask about {{ detail()!.ticker }}</h3>
          <div class="flex flex-wrap gap-2">
            @for (q of presetQuestions; track q) {
              <button type="button" (click)="ask(q)" class="rounded-lg border border-slate-700 bg-[#091020] px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-blue-500/50 cursor-pointer">{{ q }}</button>
            }
          </div>
          <form (ngSubmit)="ask(customQuestion)" class="flex gap-2">
            <input type="text" [(ngModel)]="customQuestion" name="customQuestion" placeholder="Ask your own question..."
              class="flex-1 rounded-xl border border-slate-700 bg-[#091020] px-3.5 py-2 text-sm text-white placeholder:text-slate-500 focus:border-blue-500 focus:outline-none" />
            <button type="submit" class="rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 cursor-pointer">Ask</button>
          </form>
          @if (asking()) {
            <div class="text-sm text-slate-400">Thinking from the computed indicators...</div>
          } @else if (answer()) {
            <div class="rounded-xl border border-blue-500/25 bg-blue-500/5 px-4 py-3 text-sm leading-relaxed text-slate-200">{{ answer() }}</div>
          }
        </section>
      }
    </div>
  `,
})
export class AssistantPageComponent implements OnInit {
  private readonly market = inject(MarketService);
  private readonly route = inject(ActivatedRoute);
  readonly router = inject(Router);

  readonly ticker = signal('AAPL');
  readonly detail = signal<StockDetail | null>(null);
  readonly loading = signal(true);
  readonly errorMsg = signal<string | null>(null);
  readonly answer = signal<string | null>(null);
  readonly asking = signal(false);

  tickerInput = 'AAPL';
  customQuestion = '';
  readonly presetQuestions = [
    'Should I buy this stock right now?',
    'What are the risks and warnings?',
    'Explain this chart in a 30 second summary',
    'How would this fit in a beginner portfolio?',
  ];

  async ngOnInit(): Promise<void> {
    const t = this.route.snapshot.queryParamMap.get('ticker')?.toUpperCase()
      || this.market.selectedTicker() || 'AAPL';
    this.tickerInput = t;
    await this.load(t);
  }

  async loadTicker(): Promise<void> {
    const t = this.tickerInput.trim().toUpperCase();
    if (t) await this.load(t);
  }

  async load(t: string): Promise<void> {
    this.ticker.set(t);
    this.loading.set(true);
    this.errorMsg.set(null);
    this.answer.set(null);
    try {
      this.detail.set(await this.market.getStockDetail(t));
    } catch {
      this.detail.set(null);
      this.errorMsg.set(`We couldn't find that ticker - check the symbol and try again.`);
    } finally {
      this.loading.set(false);
    }
  }

  async ask(question: string): Promise<void> {
    const q = question.trim();
    if (!q) return;
    this.asking.set(true);
    try {
      const res = await this.market.askAssistant(this.ticker(), q);
      this.answer.set(res.answer);
    } catch {
      this.answer.set('The assistant could not answer right now. Please try again.');
    } finally {
      this.asking.set(false);
    }
  }
}
