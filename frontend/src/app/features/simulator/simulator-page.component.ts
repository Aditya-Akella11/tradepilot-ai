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
  templateUrl: './simulator-page.component.html',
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
