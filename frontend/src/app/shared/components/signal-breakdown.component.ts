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
      BUY: 'text-tp-positive',
      SELL: 'text-tp-negative',
      WATCH: 'text-tp-warning',
      HOLD: 'text-tp-info',
    };
    return map[signal] ?? 'text-tp-text-secondary';
  }

  stabilityClass(label: string): string {
    if (label.startsWith('Confirmed')) {
      return 'bg-tp-positive-bg text-tp-positive border-tp-positive-border';
    }
    if (
      label.startsWith('Changed') ||
      label.startsWith('Large') ||
      label.startsWith('Shock')
    ) {
      return 'bg-tp-warning-bg text-tp-warning border-tp-warning-border';
    }
    return 'bg-tp-muted text-tp-text-secondary border-tp-border-strong';
  }

  riskClass(level: string): string {
    if (level === 'High') {
      return 'bg-tp-negative-bg text-tp-negative border-tp-negative-border';
    }
    if (level === 'Elevated') {
      return 'bg-tp-warning-bg text-tp-warning border-tp-warning-border';
    }
    if (level === 'Moderate') {
      return 'bg-tp-info-bg text-tp-info border-tp-info-border';
    }
    return 'bg-tp-positive-bg text-tp-positive border-tp-positive-border';
  }

  verdictClass(verdict: 'Bullish' | 'Bearish' | 'Neutral'): string {
    const map = {
      Bullish: 'bg-tp-positive-bg text-tp-positive border-tp-positive-border',
      Bearish: 'bg-tp-negative-bg text-tp-negative border-tp-negative-border',
      Neutral: 'bg-tp-info-bg text-tp-info border-tp-info-border',
    };
    return map[verdict];
  }

  pointsClass(points: number): string {
    if (points > 0) {
      return 'bg-tp-positive-bg text-tp-positive border-tp-positive-border';
    }
    if (points < 0) {
      return 'bg-tp-negative-bg text-tp-negative border-tp-negative-border';
    }
    return 'bg-tp-muted text-tp-text-secondary border-tp-border-strong';
  }
}
