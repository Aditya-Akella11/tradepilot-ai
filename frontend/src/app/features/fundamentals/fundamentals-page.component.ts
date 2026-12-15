import { CommonModule } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { MarketService } from '../../core/services/market.service';
import { FundamentalsListResponse } from '../../core/models/api.models';
import { buildFundamentalsQueryParams, FundamentalsFilters } from './fundamentals-query';

@Component({
  selector: 'app-fundamentals-page',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './fundamentals-page.component.html',
  styleUrl: './fundamentals-page.component.css',
})
export class FundamentalsPageComponent implements OnInit {
  private readonly market = inject(MarketService);
  private readonly router = inject(Router);
  readonly result = signal<FundamentalsListResponse | null>(null);
  readonly loading = signal(true);
  readonly errorMessage = signal<string | null>(null);
  readonly filters = signal<FundamentalsFilters>({
    search: '', industry: '', quality: '', valuation: '',
    technicalSignal: '', sort: 'ticker', direction: 'asc', page: 1, pageSize: 25,
  });
  ngOnInit(): void { void this.load(); }

  async load(): Promise<void> {
    this.loading.set(true);
    this.errorMessage.set(null);
    try {
      this.result.set(await this.market.loadFundamentals(buildFundamentalsQueryParams(this.filters())));
    } catch {
      this.errorMessage.set('Fundamentals could not be loaded right now. Please try again.');
    } finally {
      this.loading.set(false);
    }
  }

  update(patch: Partial<FundamentalsFilters>): void {
    this.filters.update((current) => ({ ...current, ...patch, page: 1 }));
    void this.load();
  }
  onInput(event: Event, field: 'search' | 'industry' | 'quality' | 'valuation'): void {
    const target = event.target as HTMLInputElement | HTMLSelectElement;
    this.update({ [field]: target.value } as Partial<FundamentalsFilters>);
  }
  toggleSignal(signal: 'BUY' | 'WATCH' | 'HOLD' | 'SELL'): void {
    const current = this.filters();
    this.update({ technicalSignal: current.technicalSignal === signal ? '' : signal });
  }
  openTicker(ticker: string): void { void this.router.navigate(['/fundamentals', ticker]); }
  formatValue(value: number | null, type: 'score' | 'percent' | 'multiple' | 'currency' = 'score'): string {
    if (value === null || value === undefined) return '—';
    if (type === 'score') return String(Math.round(value));
    if (type === 'percent') return `${value.toFixed(2)}%`;
    if (type === 'multiple') return `${value.toFixed(1)}x`;
    return `$${value.toFixed(2)}`;
  }
}
