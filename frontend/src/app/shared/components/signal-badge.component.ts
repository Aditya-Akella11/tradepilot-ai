import { CommonModule } from '@angular/common';
import { Component, Input } from '@angular/core';
import {
  RiskLevel,
  SignalType,
  TrendBias,
} from '../../core/models/api.models';

@Component({
  selector: 'app-signal-badge',
  standalone: true,
  imports: [CommonModule],
  template: `
    <span [class]="classes">
      <span [class]="dotClass"></span>
      {{ signal }}
    </span>
  `,
})
export class SignalBadgeComponent {
  @Input({ required: true }) signal!: SignalType;
  @Input() size: 'sm' | 'md' = 'sm';

  get classes(): string {
    const map: Record<SignalType, string> = {
      BUY: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
      HOLD: 'bg-blue-500/15 text-blue-300 border-blue-500/35',
      WATCH: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
      SELL: 'bg-rose-500/15 text-rose-300 border-rose-500/35',
    };
    const pad =
      this.size === 'md'
        ? 'px-3 py-1 text-xs font-semibold tracking-wide'
        : 'px-2.5 py-0.5 text-[11px] font-semibold tracking-wide';
    return `inline-flex items-center gap-1.5 rounded-full border ${map[this.signal]} ${pad}`;
  }

  get dotClass(): string {
    const dots: Record<SignalType, string> = {
      BUY: 'bg-emerald-400',
      HOLD: 'bg-blue-400',
      WATCH: 'bg-amber-400',
      SELL: 'bg-rose-400',
    };
    return `h-1.5 w-1.5 rounded-full ${dots[this.signal]}`;
  }
}

@Component({
  selector: 'app-trend-bias-badge',
  standalone: true,
  template: `
    <span [class]="classes">
      {{ bias }} Signal
    </span>
  `,
})
export class TrendBiasBadgeComponent {
  @Input({ required: true }) bias!: TrendBias;

  get classes(): string {
    const map: Record<TrendBias, string> = {
      Bullish: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
      Neutral: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
      Bearish: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    };
    return `inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${map[this.bias]}`;
  }
}

@Component({
  selector: 'app-risk-badge',
  standalone: true,
  template: `
    <span [class]="classes">
      {{ level }} Risk
    </span>
  `,
})
export class RiskBadgeComponent {
  @Input({ required: true }) level!: RiskLevel;

  get classes(): string {
    const map: Record<RiskLevel, string> = {
      Low: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
      Moderate: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
      Elevated: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
      High: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    };
    return `inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${map[this.level]}`;
  }
}

