import { CommonModule } from '@angular/common';
import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatIconModule } from '@angular/material/icon';
import { ForwardOutcome, SimulatorResult } from '../../core/models/api.models';
import { MarketService } from '../../core/services/market.service';
import { SignalBadgeComponent } from '../../shared/components/signal-badge.component';
import { SignalBreakdownComponent } from '../../shared/components/signal-breakdown.component';

/**
 * Admin Historical Signal Simulator (point-in-time backtest).
 * Visible only to users whose /auth/me says can_use_simulator; the
 * backend 403 is the real enforcement.
 */
@Component({
  selector: 'app-simulator-page',
  standalone: true,
  imports: [CommonModule, FormsModule, MatIconModule, SignalBadgeComponent, SignalBreakdownComponent],
  template: `
    <div class="space-y-6">
      <div>
        <h1 class="text-2xl sm:text-3xl font-bold tracking-tight text-white">Historical Signal Simulator</h1>
        <p class="mt-1 max-w-3xl text-sm text-slate-400">
          Pick a stock and a past date to see the rating the app would have produced on that day -
          computed only from data available on that date - and what actually happened to the price afterwards.
        </p>
      </div>

      <div class="rounded-xl border border-blue-500/25 bg-blue-500/5 px-4 py-3 text-xs leading-relaxed text-slate-300">
        Point-in-time simulation: this rating is computed only from data available on that date - no future
        data is used, and simulations are not recorded in the signal history.
      </div>

      <section class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5">
        <form (ngSubmit)="run()" class="flex flex-wrap items-end gap-3">
          <label class="block">
            <span class="mb-1 block text-xs font-medium text-slate-400">Ticker</span>
            <input
              type="text"
              [(ngModel)]="ticker"
              name="ticker"
              required
              placeholder="INOD"
              class="w-36 rounded-xl border border-slate-700 bg-[#091020] px-3 py-2 text-sm uppercase text-white placeholder:normal-case placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </label>
          <label class="block">
            <span class="mb-1 block text-xs font-medium text-slate-400">Date</span>
            <input
              type="date"
              [(ngModel)]="date"
              name="date"
              required
              class="rounded-xl border border-slate-700 bg-[#091020] px-3 py-2 text-sm text-white [color-scheme:dark] focus:border-blue-500 focus:outline-none"
            />
          </label>
          <button
            type="submit"
            [disabled]="loading()"
            class="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-60 cursor-pointer"
          >
            <mat-icon class="!text-base !w-4 !h-4">history</mat-icon>
            {{ loading() ? 'Simulating...' : 'Simulate' }}
          </button>
        </form>
        <p class="mt-2 text-[11px] text-slate-500">
          A weekend or holiday resolves to the most recent trading day before it. The stock needs at least
          200 stored daily bars before the chosen date (the 200-day average factor requires them).
        </p>
      </section>

      @if (errorMsg()) {
        <div class="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">{{ errorMsg() }}</div>
      }

      @if (result(); as r) {
        <section class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div class="text-xs text-slate-400">{{ r.company_name }}</div>
              <h2 class="text-xl font-bold text-white">
                {{ r.ticker }} on {{ r.as_of_date }}
                @if (r.requested_date !== r.as_of_date) {
                  <span class="ml-1 align-middle text-xs font-medium text-slate-400">(requested {{ r.requested_date }} - resolved to the prior trading day)</span>
                }
              </h2>
            </div>
            <app-signal-badge [signal]="r.signal_breakdown.signal" size="md" />
          </div>
          <div class="mt-3 flex flex-wrap items-baseline gap-x-6 gap-y-1">
            <div>
              <span class="text-xs text-slate-400">Closed at </span>
              <span class="text-2xl font-bold tabular-nums text-white">\${{ r.close_price | number: '1.2-2' }}</span>
              <span class="ml-2 font-semibold tabular-nums" [class]="r.day_change_percent >= 0 ? 'text-emerald-400' : 'text-rose-400'">
                {{ r.day_change_percent >= 0 ? '▲ +' : '▼ ' }}{{ r.day_change_percent | number: '1.2-2' }}% that day
              </span>
            </div>
            <div class="text-xs tabular-nums text-slate-400">
              RSI {{ r.indicators.latest_rsi14 | number: '1.1-1' }} ·
              MACD {{ r.indicators.latest_macd | number: '1.2-2' }} ·
              20-day avg \${{ r.indicators.latest_sma20 | number: '1.2-2' }} ·
              50-day avg \${{ r.indicators.latest_sma50 | number: '1.2-2' }} ·
              200-day avg \${{ r.indicators.latest_sma200 | number: '1.2-2' }}
            </div>
          </div>
        </section>

        <app-signal-breakdown [breakdown]="r.signal_breakdown" />

        <section class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5">
          <h2 class="text-base font-semibold text-white">What happened after this rating</h2>
          <p class="mt-0.5 text-xs text-slate-400">
            Actual stored prices after {{ r.as_of_date }}. The 3-month and 6-month columns are the horizons
            this rating is meant to be judged on; SPY is shown as the market benchmark.
          </p>
          @if (r.forward_outcomes.length === 0) {
            <div class="mt-4 rounded-xl border border-dashed border-slate-800 p-6 text-center text-sm text-slate-400">
              No forward data is stored yet after this date - even the 1-month horizon runs past the stored history.
            </div>
          } @else {
            <div class="mt-3 overflow-x-auto">
              <table class="w-full min-w-[640px] text-left text-sm">
                <thead>
                  <tr class="border-b border-slate-800 text-xs text-slate-400">
                    <th class="py-2 pr-3">Horizon</th>
                    <th class="py-2 pr-3">Future date</th>
                    <th class="py-2 pr-3">{{ r.ticker }} price</th>
                    <th class="py-2 pr-3">{{ r.ticker }} return</th>
                    <th class="py-2">SPY return (benchmark)</th>
                  </tr>
                </thead>
                <tbody>
                  @for (o of r.forward_outcomes; track o.trading_days) {
                    <tr class="border-b border-slate-800/60">
                      <td class="py-2.5 pr-3 font-medium text-slate-200">{{ o.horizon_label }} <span class="text-xs text-slate-500">(+{{ o.trading_days }} trading days)</span></td>
                      <td class="py-2.5 pr-3 tabular-nums text-slate-300">{{ o.future_date }}</td>
                      <td class="py-2.5 pr-3 tabular-nums text-slate-200">\${{ o.future_price | number: '1.2-2' }}</td>
                      <td class="py-2.5 pr-3 font-semibold tabular-nums" [class]="o.return_percent >= 0 ? 'text-emerald-400' : 'text-rose-400'">
                        {{ o.return_percent >= 0 ? '▲ +' : '▼ ' }}{{ o.return_percent | number: '1.2-2' }}%
                      </td>
                      <td class="py-2.5 tabular-nums">
                        @if (spyReturn(o.trading_days); as s) {
                          <span [class]="s >= 0 ? 'text-emerald-400' : 'text-rose-400'">{{ s >= 0 ? '▲ +' : '▼ ' }}{{ s | number: '1.2-2' }}%</span>
                        } @else {
                          <span class="text-slate-500">not stored</span>
                        }
                      </td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          }
        </section>
      }
    </div>
  `,
})
export class SimulatorPageComponent {
  private readonly market = inject(MarketService);

  ticker = '';
  date = '';
  readonly loading = signal(false);
  readonly errorMsg = signal<string | null>(null);
  readonly result = signal<SimulatorResult | null>(null);

  async run(): Promise<void> {
    this.errorMsg.set(null);
    this.result.set(null);
    if (!this.ticker.trim() || !this.date) {
      this.errorMsg.set('Enter a ticker and pick a date first.');
      return;
    }
    this.loading.set(true);
    try {
      this.result.set(await this.market.simulate(this.ticker, this.date));
    } catch (err: unknown) {
      const detail = (err as { error?: { detail?: string } })?.error?.detail;
      this.errorMsg.set(detail ?? 'The simulation could not be run. Please try again.');
    } finally {
      this.loading.set(false);
    }
  }

  spyReturn(tradingDays: number): number | null {
    const r = this.result();
    if (!r) return null;
    const match: ForwardOutcome | undefined = r.spy_forward.find((o) => o.trading_days === tradingDays);
    return match ? match.return_percent : null;
  }
}
