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
  templateUrl: './signal-breakdown.component.html',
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
