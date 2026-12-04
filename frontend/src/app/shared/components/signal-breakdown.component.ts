import { CommonModule } from '@angular/common';
import { Component, input } from '@angular/core';
import { SignalBreakdown } from '../../core/models/api.models';
import { SignalBadgeComponent } from './signal-badge.component';

/**
 * "Why this rating?" - the transparent score behind a Buy/Sell/Hold/Watch
 * signal: every indicator check, its reading, verdict and points.
 */
@Component({
  selector: 'app-signal-breakdown',
  standalone: true,
  imports: [CommonModule, SignalBadgeComponent],
  template: `
    @if (breakdown(); as b) {
      <section
        class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5 space-y-4"
        [ngClass]="b.signal === 'BUY' ? 'border-emerald-500/40' : b.signal === 'SELL' ? 'border-rose-500/40' : b.signal === 'WATCH' ? 'border-amber-500/40' : 'border-blue-500/40'"
      >
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 class="text-lg font-bold text-white">Why this rating?</h2>
            <p class="text-xs text-slate-400">
              The rating is a simple score added up from the indicator checks below - nothing is hidden.
            </p>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <app-signal-badge [signal]="b.signal" size="md" />
            <span class="rounded-full border border-blue-500/30 bg-blue-500/10 px-3 py-1 text-xs font-bold tabular-nums text-blue-200">
              Score: {{ signed(b.total_score) }} of {{ signed(b.max_score) }}
            </span>
            <span class="rounded-full border border-slate-700 bg-[#091020] px-3 py-1 text-xs font-semibold tabular-nums text-slate-300">
              Confidence: {{ b.confidence_score }}%
            </span>
            <span class="rounded-full border border-violet-500/30 bg-violet-500/10 px-3 py-1 text-xs font-semibold text-violet-200" [title]="b.horizon_detail">
              {{ b.horizon_label }}
            </span>
            <span
              class="rounded-full border px-3 py-1 text-xs font-semibold"
              [class]="stabilityClass(b.stability_label)"
            >
              {{ b.stability_label }}
            </span>
            <span
              class="rounded-full border px-3 py-1 text-xs font-bold"
              [class]="riskClass(b.risk_level)"
              [title]="b.risk_note"
            >
              Risk: {{ b.risk_level }}@if (b.avg_daily_move_percent !== null) { · {{ b.avg_daily_move_percent }}%/day}
            </span>
          </div>
        </div>

        @if (b.risk_note) {
          <p class="text-xs leading-relaxed text-slate-400">{{ b.risk_note }}</p>
        }

        <p class="text-xs leading-relaxed text-slate-400">{{ b.horizon_detail }}</p>

        @if (b.is_shock_day && b.shock_note) {
          <div class="rounded-xl border-2 border-amber-500/60 bg-amber-500/15 px-4 py-3.5 space-y-1.5">
            <div class="text-sm font-bold text-amber-200">Shock day - rating held at {{ b.signal }}</div>
            <p class="text-xs leading-relaxed text-amber-100/90">{{ b.shock_note }}</p>
            @if (b.raw_signal && b.raw_signal !== b.signal) {
              <p class="text-xs font-semibold text-amber-200">
                Provisional new rating: {{ b.raw_signal }} (score {{ signed(b.total_score) }}) - not yet in effect.
              </p>
            }
          </div>
        }

        @if (b.previous_score !== null) {
          <div class="rounded-xl border border-slate-800/80 bg-[#091020] p-3.5 space-y-2">
            <div class="text-xs font-semibold text-slate-200">
              Since last trading day ({{ b.previous_date }}):
              {{ b.previous_signal }} ({{ signed(b.previous_score) }})
              <span aria-hidden="true">-&gt;</span>
              {{ b.signal }} ({{ signed(b.total_score) }})
              @if (b.score_change !== null) {
                <span [class]="b.score_change >= 0 ? 'text-emerald-400' : 'text-rose-400'">
                  ({{ signed(b.score_change) }} points)
                </span>
              }
            </div>
            @if (b.flipped_factors.length) {
              <ul class="space-y-1 text-xs leading-relaxed text-slate-400">
                @for (f of b.flipped_factors; track f.indicator) {
                  <li>
                    <span class="font-medium text-slate-200">{{ f.indicator }}:</span>
                    {{ signed(f.previous_points) }} <span aria-hidden="true">-&gt;</span> {{ signed(f.current_points) }}
                    - {{ f.explanation }}
                  </li>
                }
              </ul>
            }
          </div>
        }

        @if (b.stability_warning) {
          <div class="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-xs leading-relaxed text-amber-200">
            {{ b.stability_warning }}
          </div>
        }

        @if (b.score_trend && b.score_trend.length >= 2) {
          <div class="rounded-xl border border-slate-800/80 bg-[#091020] px-3.5 py-2.5 text-xs leading-relaxed">
            <span class="font-semibold text-slate-300">Rating path:</span>
            @for (p of b.score_trend; track p.date; let last = $last) {
              <span class="whitespace-nowrap">
                <span class="text-slate-400">{{ p.date | date: 'MMM d' }}:</span>
                <span class="font-bold" [class]="signalTextClass(p.signal)">{{ p.signal }}</span>
                <span class="tabular-nums text-slate-300">{{ signed(p.score) }}</span>@if (!last) {
                <span class="text-slate-500" aria-hidden="true"> -&gt; </span>}
              </span>
            }
          </div>
        }

        <p class="rounded-xl border border-slate-800/80 bg-[#091020] p-3.5 text-xs leading-relaxed text-slate-300">
          {{ b.method }}
        </p>

        @if (b.single_factor_note) {
          <p class="rounded-xl border border-blue-500/25 bg-blue-500/5 p-3.5 text-xs leading-relaxed text-slate-300">
            {{ b.single_factor_note }}
          </p>
        }

        @if (b.decline_note) {
          <div class="rounded-xl border-2 border-rose-500/50 bg-rose-500/10 px-4 py-3.5 space-y-1.5">
            <div class="text-sm font-bold text-rose-200">
              Sharp decline in progress
              @if (b.five_day_return_percent !== null) {
                <span class="tabular-nums">{{ signed(b.five_day_return_percent) }}% in 5 trading days</span>
              }
              @if (b.drawdown_from_20d_high_percent !== null) {
                <span class="tabular-nums text-rose-300">({{ signed(b.drawdown_from_20d_high_percent) }}% from the 20-day high)</span>
              }
            </div>
            <p class="text-xs leading-relaxed text-rose-100/90">{{ b.decline_note }}</p>
          </div>
        }

        <div class="divide-y divide-slate-800/70">
          @for (f of b.factors; track f.indicator) {
            <div class="flex flex-col gap-1.5 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-start sm:gap-3">
              <div class="sm:w-56 shrink-0">
                <div class="text-sm font-semibold text-slate-100">{{ f.indicator }}</div>
                <div class="mt-0.5 text-xs tabular-nums text-slate-400">{{ f.reading }}</div>
              </div>
              <div class="flex items-center gap-2 shrink-0">
                <span
                  class="inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold"
                  [class]="verdictClass(f.verdict)"
                >
                  {{ f.verdict }}
                </span>
                <span
                  class="inline-flex w-9 items-center justify-center rounded-full border px-2 py-0.5 text-[11px] font-bold tabular-nums"
                  [class]="pointsClass(f.points)"
                >
                  {{ signed(f.points) }}
                </span>
              </div>
              <p class="text-xs leading-relaxed text-slate-400">{{ f.explanation }}</p>
            </div>
          }
        </div>

        <p class="border-t border-slate-800/70 pt-3 text-[11px] leading-relaxed text-slate-500">
          {{ b.disclaimer }}
        </p>
      </section>
    }
  `,
})
export class SignalBreakdownComponent {
  readonly breakdown = input.required<SignalBreakdown>();

  signed(n: number): string {
    return n > 0 ? `+${n}` : `${n}`;
  }

  signalTextClass(signal: string): string {
    const map: Record<string, string> = {
      BUY: 'text-emerald-400',
      SELL: 'text-rose-400',
      WATCH: 'text-amber-300',
      HOLD: 'text-blue-300',
    };
    return map[signal] ?? 'text-slate-200';
  }

  stabilityClass(label: string): string {
    if (label.startsWith('Confirmed')) return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
    if (label.startsWith('Changed') || label.startsWith('Large') || label.startsWith('Shock')) return 'bg-amber-500/15 text-amber-300 border-amber-500/30';
    return 'bg-slate-700/30 text-slate-300 border-slate-600/50';
  }

  riskClass(level: string): string {
    if (level === 'High') return 'bg-rose-500/15 text-rose-300 border-rose-500/40';
    if (level === 'Elevated') return 'bg-amber-500/15 text-amber-300 border-amber-500/40';
    if (level === 'Moderate') return 'bg-blue-500/15 text-blue-300 border-blue-500/40';
    return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40';
  }

  verdictClass(verdict: 'Bullish' | 'Bearish' | 'Neutral'): string {
    const map = {
      Bullish: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
      Bearish: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
      Neutral: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
    };
    return map[verdict];
  }

  pointsClass(points: number): string {
    if (points > 0) return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
    if (points < 0) return 'bg-rose-500/15 text-rose-300 border-rose-500/30';
    return 'bg-slate-700/40 text-slate-300 border-slate-600/50';
  }
}
