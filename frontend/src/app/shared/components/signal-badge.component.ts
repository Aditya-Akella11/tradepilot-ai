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
  templateUrl: './signal-badge.component.html',
})
export class SignalBadgeComponent {
  @Input({ required: true }) signal!: SignalType;
  @Input() size: 'sm' | 'md' = 'sm';

  get classes(): string {
    const map: Record<SignalType, string> = {
      BUY: 'bg-tp-positive-bg text-tp-positive border-tp-positive-border',
      HOLD: 'bg-tp-info-bg text-tp-info border-tp-info-border',
      WATCH: 'bg-tp-warning-bg text-tp-warning border-tp-warning-border',
      SELL: 'bg-tp-negative-bg text-tp-negative border-tp-negative-border',
    };
    const pad =
      this.size === 'md'
        ? 'px-3 py-1 text-xs font-semibold tracking-wide'
        : 'px-2.5 py-0.5 text-[11px] font-semibold tracking-wide';
    return `inline-flex items-center gap-1.5 rounded-full border ${map[this.signal]} ${pad}`;
  }

  get dotClass(): string {
    const dots: Record<SignalType, string> = {
      BUY: 'bg-tp-positive-solid',
      HOLD: 'bg-tp-info-solid',
      WATCH: 'bg-tp-warning-solid',
      SELL: 'bg-tp-negative-solid',
    };
    return `h-1.5 w-1.5 rounded-full ${dots[this.signal]}`;
  }
}

@Component({
  selector: 'app-trend-bias-badge',
  standalone: true,
  templateUrl: './trend-bias-badge.component.html',
})
export class TrendBiasBadgeComponent {
  @Input({ required: true }) bias!: TrendBias;

  get classes(): string {
    const map: Record<TrendBias, string> = {
      Bullish: 'bg-tp-positive-bg text-tp-positive border-tp-positive-border',
      Neutral: 'bg-tp-info-bg text-tp-info border-tp-info-border',
      Bearish: 'bg-tp-negative-bg text-tp-negative border-tp-negative-border',
    };
    return `inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${map[this.bias]}`;
  }
}

@Component({
  selector: 'app-risk-badge',
  standalone: true,
  templateUrl: './risk-badge.component.html',
})
export class RiskBadgeComponent {
  @Input({ required: true }) level!: RiskLevel;

  get classes(): string {
    const map: Record<RiskLevel, string> = {
      Low: 'bg-tp-positive-bg text-tp-positive border-tp-positive-border',
      Moderate: 'bg-tp-info-bg text-tp-info border-tp-info-border',
      Elevated: 'bg-tp-warning-bg text-tp-warning border-tp-warning-border',
      High: 'bg-tp-negative-bg text-tp-negative border-tp-negative-border',
    };
    return `inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${map[this.level]}`;
  }
}
