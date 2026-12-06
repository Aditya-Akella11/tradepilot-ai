import { CommonModule } from '@angular/common';
import {
  Component,
  OnDestroy,
  OnInit,
  computed,
  inject,
  signal,
} from '@angular/core';
import { Router } from '@angular/router';
import { RiskLevel, ScreenerResponse, ScreenerStock, SignalType } from '../../core/models/api.models';
import { MarketService } from '../../core/services/market.service';
import {
  buildScreenerQueryParams,
  MarketCapBucket,
  ScreenerFilters,
  ScreenerSort,
  ScreenerTrendPosition,
} from './screener-query';

const DEFAULT_FILTERS: ScreenerFilters = {
  signals: [],
  trendBias: null,
  riskLevels: [],
  sector: '',
  marketCapBucket: 'all',
  rsiMin: null,
  rsiMax: null,
  trendPosition: '',
  search: '',
  sort: 'score',
  direction: 'desc',
  page: 1,
  pageSize: 25,
};

const SIGNAL_OPTIONS: SignalType[] = ['BUY', 'WATCH', 'HOLD', 'SELL'];
const RISK_OPTIONS: RiskLevel[] = ['Low', 'Moderate', 'Elevated', 'High'];

@Component({
  selector: 'app-screener-page',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './screener-page.component.html',
})
export class ScreenerPageComponent implements OnInit, OnDestroy {
  private readonly market = inject(MarketService);
  private readonly router = inject(Router);
  private requestVersion = 0;
  private searchTimer: ReturnType<typeof setTimeout> | null = null;

  readonly signalOptions = SIGNAL_OPTIONS;
  readonly riskOptions = RISK_OPTIONS;
  readonly filters = signal<ScreenerFilters>({ ...DEFAULT_FILTERS });
  readonly result = signal<ScreenerResponse | null>(null);
  readonly loading = signal(true);
  readonly errorMessage = signal<string | null>(null);
  readonly latestBarDate = computed(() => {
    const dates = (this.result()?.items ?? [])
      .map((item) => item.latest_bar_date)
      .sort();
    return dates.length ? dates[dates.length - 1] : null;
  });
  readonly pageCount = computed(() =>
    Math.max(
      1,
      Math.ceil((this.result()?.total ?? 0) / this.filters().pageSize)
    )
  );

  ngOnInit(): void {
    void this.load();
  }

  ngOnDestroy(): void {
    this.clearSearchTimer();
  }

  async load(): Promise<void> {
    const requestVersion = ++this.requestVersion;
    this.loading.set(true);
    this.errorMessage.set(null);
    try {
      const result = await this.market.loadScreener(
        buildScreenerQueryParams(this.filters())
      );
      if (requestVersion === this.requestVersion) this.result.set(result);
    } catch {
      if (requestVersion === this.requestVersion) {
        this.errorMessage.set(
          'The stock screener could not be loaded right now. Please try again.'
        );
      }
    } finally {
      if (requestVersion === this.requestVersion) this.loading.set(false);
    }
  }

  toggleSignal(signalType: SignalType): void {
    const selected = this.filters().signals;
    const signals = selected.includes(signalType)
      ? selected.filter((item) => item !== signalType)
      : [...selected, signalType];
    this.updateFilters({ signals });
  }

  isSignalSelected(signalType: SignalType): boolean {
    return this.filters().signals.includes(signalType);
  }

  toggleRisk(level: RiskLevel): void {
    const selected = this.filters().riskLevels;
    const riskLevels = selected.includes(level)
      ? selected.filter((item) => item !== level)
      : [...selected, level];
    this.updateFilters({ riskLevels });
  }

  isRiskSelected(level: RiskLevel): boolean {
    return this.filters().riskLevels.includes(level);
  }

  onSectorChange(event: Event): void {
    const value = this.inputValue(event);
    if (value !== null) this.updateFilters({ sector: value });
  }

  onMarketCapChange(event: Event): void {
    const value = this.inputValue(event);
    const buckets: MarketCapBucket[] = ['all', '100+', '10-100', '2-10', 'under-2'];
    if (value && buckets.includes(value as MarketCapBucket)) {
      this.updateFilters({ marketCapBucket: value as MarketCapBucket });
    }
  }

  onTrendPositionChange(event: Event): void {
    const value = this.inputValue(event);
    const positions: ScreenerTrendPosition[] = ['', 'above_sma200', 'below_sma200'];
    if (value !== null && positions.includes(value as ScreenerTrendPosition)) {
      this.updateFilters({ trendPosition: value as ScreenerTrendPosition });
    }
  }

  onRsiChange(event: Event, field: 'rsiMin' | 'rsiMax'): void {
    const value = this.inputValue(event);
    const parsed = value === null || value.trim() === '' ? null : Number(value);
    this.updateFilters({
      [field]: parsed !== null && Number.isFinite(parsed) ? parsed : null,
    });
  }

  onSearchChange(event: Event): void {
    const value = this.inputValue(event);
    if (value === null) return;
    this.filters.update((current) => ({
      ...current,
      search: value,
      page: 1,
    }));
    this.loading.set(true);
    this.errorMessage.set(null);
    this.clearSearchTimer();
    this.searchTimer = setTimeout(() => {
      this.searchTimer = null;
      void this.load();
    }, 250);
  }

  applyPreset(preset: 'strong-buys' | 'oversold-watch' | 'above-trend'): void {
    this.clearSearchTimer();
    const next: ScreenerFilters = { ...DEFAULT_FILTERS };
    if (preset === 'strong-buys') {
      next.signals = ['BUY'];
      next.riskLevels = ['Low', 'Moderate'];
    } else if (preset === 'oversold-watch') {
      next.signals = ['WATCH', 'BUY'];
      next.rsiMax = 35;
    } else {
      next.signals = ['BUY', 'WATCH'];
      next.trendPosition = 'above_sma200';
    }
    this.filters.set(next);
    void this.load();
  }

  sortBy(sort: ScreenerSort): void {
    const current = this.filters();
    const direction =
      current.sort === sort && current.direction === 'desc' ? 'asc' : 'desc';
    this.updateFilters({ sort, direction });
  }

  sortIndicator(sort: ScreenerSort): string {
    if (this.filters().sort !== sort) return '';
    return this.filters().direction === 'asc' ? '↑' : '↓';
  }

  goToPage(page: number): void {
    const total = this.result()?.total ?? 0;
    const pageCount = Math.max(1, Math.ceil(total / this.filters().pageSize));
    if (page < 1 || page > pageCount) return;
    this.filters.update((current) => ({ ...current, page }));
    void this.load();
  }

  openStock(stock: ScreenerStock): void {
    void this.router.navigate(['/analysis', stock.ticker]);
  }

  private updateFilters(patch: Partial<ScreenerFilters>): void {
    this.clearSearchTimer();
    this.filters.update((current) => ({ ...current, ...patch, page: 1 }));
    void this.load();
  }

  private clearSearchTimer(): void {
    if (this.searchTimer !== null) {
      clearTimeout(this.searchTimer);
      this.searchTimer = null;
    }
  }

  private inputValue(event: Event): string | null {
    return event.target instanceof HTMLInputElement ||
      event.target instanceof HTMLSelectElement
      ? event.target.value
      : null;
  }
}
