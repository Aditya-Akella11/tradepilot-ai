import { CommonModule } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { MarketService } from '../../core/services/market.service';
import { FundamentalsDetail } from '../../core/models/api.models';

@Component({
  selector: 'app-fundamentals-detail-page',
  standalone: true,
  imports: [CommonModule, RouterLink],
  templateUrl: './fundamentals-detail-page.component.html',
  styleUrl: './fundamentals-detail-page.component.css',
})
export class FundamentalsDetailPageComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly market = inject(MarketService);
  readonly detail = signal<FundamentalsDetail | null>(null);
  readonly loading = signal(true);
  readonly errorMessage = signal<string | null>(null);

  ngOnInit(): void {
    const ticker = this.route.snapshot.paramMap.get('ticker');
    if (!ticker) { this.errorMessage.set('Ticker is missing.'); this.loading.set(false); return; }
    void this.load(ticker);
  }

  async load(ticker: string): Promise<void> {
    try {
      this.detail.set(await this.market.loadFundamentalsDetail(ticker));
    } catch {
      this.errorMessage.set('Fundamentals could not be loaded for this ticker.');
    } finally {
      this.loading.set(false);
    }
  }

  formatValue(value: number | null | undefined, kind: 'score'|'percent'|'multiple'|'currency' = 'multiple'): string {
    if (value === null || value === undefined) return '—';
    if (kind === 'score') return String(Math.round(value));
    if (kind === 'percent') return `${value.toFixed(2)}%`;
    if (kind === 'currency') return `$${value.toFixed(2)}`;
    return `${value.toFixed(2)}x`;
  }
}
