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
  /** Semantic colors: High = rose, Medium = blue, Low = slate. */
  importanceClass(importance: string): string {
    const v = importance.toLowerCase();
    if (v.includes('high')) return 'bg-rose-500/10 border-rose-500/30 text-rose-300';
    if (v.includes('medium')) return 'bg-blue-500/10 border-blue-500/25 text-blue-300';
    return 'bg-slate-700/30 border-slate-600/40 text-slate-300';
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
