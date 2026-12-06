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
  TrendBiasBadgeComponent,
} from '../../shared/components/signal-badge.component';

@Component({
  selector: 'app-assistant-page',
  standalone: true,
  imports: [
    CommonModule, FormsModule, MatIconModule,
    SignalBadgeComponent, RiskBadgeComponent, TrendBiasBadgeComponent,
    SignalBreakdownComponent,
  ],
  templateUrl: './assistant-page.component.html',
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
