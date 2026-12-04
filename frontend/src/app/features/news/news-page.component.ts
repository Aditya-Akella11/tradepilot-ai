import { CommonModule } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import { MarketNewsBundle } from '../../core/models/api.models';
import { MarketService } from '../../core/services/market.service';

@Component({
  selector: 'app-news-page',
  standalone: true,
  imports: [CommonModule, MatIconModule],
  template: `
    <div class="space-y-6">
      <div>
        <h1 class="text-2xl sm:text-3xl font-bold tracking-tight text-white">Market News</h1>
        <p class="mt-1 text-sm text-slate-400">General market news and the economic calendar, loaded live from Finnhub when you open this page.</p>
      </div>

      @if (loading()) {
        <div class="rounded-2xl border border-slate-800 bg-[#0d1526] p-12 text-center text-sm text-slate-400">Loading market news...</div>
      } @else if (errorMsg()) {
        <div class="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">{{ errorMsg() }}</div>
      } @else if (bundle()) {
        <div class="rounded-xl border border-slate-800 bg-[#0d1526] px-4 py-3 text-xs text-slate-400">
          Provider: <span class="font-medium text-slate-200">{{ bundle()!.provider_label }}</span> · Status: {{ bundle()!.status_label }}
        </div>

        <div class="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <section class="lg:col-span-7 space-y-3">
            <h2 class="text-base font-semibold text-white">Latest News</h2>
            @if (bundle()!.news.length === 0) {
              <div class="rounded-xl border border-dashed border-slate-800 p-8 text-center text-sm text-slate-400">
                No news items were returned by the provider right now. This can happen on the free plan or outside market hours - check back later.
              </div>
            } @else {
              @for (item of bundle()!.news; track item.id) {
                <article class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-4">
                  <div class="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                    <span class="rounded bg-slate-800 px-1.5 py-0.5 font-medium text-slate-300">{{ item.source_label }}</span>
                    <span>{{ item.published_label }}</span>
                    <span class="rounded bg-blue-500/10 border border-blue-500/25 px-1.5 py-0.5 text-blue-300">{{ item.category }}</span>
                    @for (t of item.related_tickers; track t) {
                      <span class="font-mono text-blue-300">{{ t }}</span>
                    }
                  </div>
                  <h3 class="mt-2 text-sm font-semibold leading-snug text-white">{{ item.title }}</h3>
                  @if (item.summary) { <p class="mt-1 text-xs leading-relaxed text-slate-400">{{ item.summary }}</p> }
                  @if (item.url) {
                    <a [href]="item.url" target="_blank" rel="noopener noreferrer" class="mt-2 inline-block text-xs font-medium text-blue-400 hover:text-blue-300">Read the full story</a>
                  }
                </article>
              }
            }
          </section>

          <section class="lg:col-span-5 space-y-3">
            <h2 class="text-base font-semibold text-white">Economic Events</h2>
            @if (bundle()!.economic_events.length === 0) {
              <div class="rounded-xl border border-dashed border-slate-800 p-8 text-center text-sm text-slate-400">
                No economic events were returned for the coming weeks. The economic calendar may not be included in the current provider plan.
              </div>
            } @else {
              @for (ev of bundle()!.economic_events; track ev.id) {
                <div class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-4">
                  <div class="flex items-center justify-between gap-2">
                    <span class="text-sm font-semibold text-white">{{ ev.title }}</span>
                    @if (ev.importance) { <span class="rounded border px-1.5 py-0.5 text-[11px] font-semibold" [class]="importanceClass(ev.importance)">{{ ev.importance }} importance</span> }
                  </div>
                  <div class="mt-1 text-xs text-slate-400">{{ ev.date_label }} {{ ev.time_label }} @if (ev.country) { · {{ ev.country }} }</div>
                  <div class="mt-2 grid grid-cols-2 gap-2 text-xs">
                    <div class="rounded-lg bg-[#091020] px-2.5 py-2"><span class="block text-slate-500">Forecast</span><span class="font-medium text-slate-200">{{ ev.forecast_label }}</span></div>
                    <div class="rounded-lg bg-[#091020] px-2.5 py-2"><span class="block text-slate-500">Previous</span><span class="font-medium text-slate-200">{{ ev.previous_label }}</span></div>
                  </div>
                </div>
              }
            }
            <div class="rounded-xl border border-slate-800 bg-[#091020] p-4 text-xs leading-relaxed text-slate-400">
              Why beginners watch these: reports on jobs, inflation, and interest-rate decisions often move the whole market on the day they are released, not just one company.
            </div>
          </section>
        </div>
      }
    </div>
  `,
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
