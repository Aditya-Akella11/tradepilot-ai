import { CommonModule } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import { MarketNewsBundle } from '../../core/models/api.models';
import { MarketService } from '../../core/services/market.service';

@Component({
  selector: 'app-news-page',
  standalone: true,
  imports: [CommonModule, MatIconModule],
  templateUrl: './news-page.component.html',
})
export class NewsPageComponent implements OnInit {
  /** Semantic colors: High = rose, Medium = blue, Low = neutral. */
  importanceClass(importance: string): string {
    const v = importance.toLowerCase();
    if (v.includes('high')) return 'bg-tp-negative-bg border-tp-negative-border text-tp-negative';
    if (v.includes('medium')) return 'bg-tp-info-bg border-tp-info-border text-tp-info';
    return 'bg-tp-muted border-tp-border-strong text-tp-text-secondary';
  }

  private readonly market = inject(MarketService);
  readonly bundle = signal<MarketNewsBundle | null>(null);
  readonly loading = signal(true);
  readonly errorMsg = signal<string | null>(null);

  async ngOnInit(): Promise<void> {
    try {
      this.bundle.set(await this.market.loadNews());
    } catch {
      this.errorMsg.set('Market news could not be loaded right now. Please try again later.');
    } finally {
      this.loading.set(false);
    }
  }
}
