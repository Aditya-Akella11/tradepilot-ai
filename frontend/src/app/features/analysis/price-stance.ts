import { SignalType, TrendBias } from '../../core/models/api.models';

export type PriceStanceMode = 'bought' | 'considering';
export type PositionBand = 'ahead' | 'behind' | 'even';

export interface PriceStanceBreakdown {
  signal: SignalType;
  trend_bias: TrendBias;
  latest_close: number;
  latest_sma200: number | null;
}

export interface PriceStance {
  pnlPercent: number;
  positionBand: PositionBand;
  positionLine: string;
  trendNote: string;
  stanceHeadline: string;
  stanceExplanation: string;
}

type MatrixRating =
  | 'BUY'
  | 'WATCH_BULLISH'
  | 'HOLD'
  | 'WATCH_BEARISH'
  | 'SELL';

const STANCE_MATRIX: Record<
  MatrixRating,
  Record<PositionBand, { headline: string; explanation: string }>
> = {
  BUY: {
    ahead: {
      headline: "Hold - the model is positive and you're ahead",
      explanation:
        'The model rates this a buy and your price is already in profit. The model would hold and let the position run.',
    },
    even: {
      headline: 'Hold - the model is positive at your price',
      explanation:
        "The model rates this a buy and you're about even. The model would hold here; whether to add is a personal decision.",
    },
    behind: {
      headline: 'Hold - the model is positive, your entry is now cheaper',
      explanation:
        "You're behind on your price, but the model rates this a buy. The model would hold rather than sell into weakness.",
    },
  },
  WATCH_BULLISH: {
    ahead: {
      headline: "Hold, but don't chase",
      explanation:
        "The model is mildly positive and you're ahead. The model would hold, but wouldn't add at higher prices without stronger confirmation.",
    },
    even: {
      headline: 'Watch - waiting for confirmation',
      explanation:
        'The model is mildly positive at your price. The model would watch for the trend to confirm before acting.',
    },
    behind: {
      headline: 'Hold and watch',
      explanation:
        "You're behind, and the model is only mildly positive. The model would hold and watch for confirmation rather than add now.",
    },
  },
  HOLD: {
    ahead: {
      headline: 'Hold - no new signal',
      explanation:
        "You're ahead and the model is neutral. The model would simply hold; nothing is signalled either way.",
    },
    even: {
      headline: 'Hold - model is neutral',
      explanation:
        'At your price the model is neutral. The model would hold and wait for a clearer signal.',
    },
    behind: {
      headline: 'Hold - but no reason to add',
      explanation:
        "You're behind and the model is neutral. The model would hold, but there is no positive signal to add more.",
    },
  },
  WATCH_BEARISH: {
    ahead: {
      headline: 'Protect the gain',
      explanation:
        "You're ahead, but the model is turning negative. The model would protect the gain and watch closely rather than hold blindly.",
    },
    even: {
      headline: 'Lean towards reducing',
      explanation:
        'The model is mildly negative at your price. The model would lean towards reducing, and would not add.',
    },
    behind: {
      headline: 'Watch closely - model is negative',
      explanation:
        "You're behind and the model is mildly negative. The model would watch for further weakness rather than add.",
    },
  },
  SELL: {
    ahead: {
      headline: 'The model would take the profit',
      explanation:
        "You're ahead, but the model rates this a sell. The model would exit with the gain rather than risk giving it back.",
    },
    even: {
      headline: 'The model would exit here',
      explanation:
        'At your price the model rates this a sell. The model would exit rather than wait.',
    },
    behind: {
      headline: 'The model would exit despite the loss',
      explanation:
        "You're behind and the model rates this a sell. The model would exit rather than wait for a recovery that is not being signalled.",
    },
  },
};

function matrixRating(breakdown: PriceStanceBreakdown): MatrixRating {
  if (breakdown.signal !== 'WATCH') return breakdown.signal;
  if (breakdown.trend_bias === 'Bullish') return 'WATCH_BULLISH';
  if (breakdown.trend_bias === 'Bearish') return 'WATCH_BEARISH';
  return 'HOLD';
}

function positionLine(
  pnlPercent: number,
  positionBand: PositionBand,
  mode: PriceStanceMode,
  enteredPrice: number,
  latestClose: number
): string {
  if (mode === 'bought') {
    if (positionBand === 'ahead') {
      return `You're ahead +${pnlPercent.toFixed(1)}% on your price`;
    }
    if (positionBand === 'behind') {
      return `You're behind ${pnlPercent.toFixed(1)}% on your price`;
    }
    return "You're about even with your price";
  }

  if (enteredPrice < latestClose) {
    return `That price is ${Math.abs(pnlPercent).toFixed(1)}% below the latest close`;
  }
  if (enteredPrice > latestClose) {
    return `That price is ${Math.abs(pnlPercent).toFixed(1)}% above the latest close`;
  }
  return 'That price is about the latest close';
}

export function computePriceStance(
  breakdown: PriceStanceBreakdown,
  enteredPrice: number | string | null | undefined,
  mode: PriceStanceMode
): PriceStance | null {
  const price =
    typeof enteredPrice === 'string' && enteredPrice.trim() === ''
      ? Number.NaN
      : Number(enteredPrice);
  if (
    !Number.isFinite(price) ||
    price <= 0 ||
    !Number.isFinite(breakdown.latest_close) ||
    breakdown.latest_close <= 0
  ) {
    return null;
  }

  const pnlPercent = ((breakdown.latest_close - price) / price) * 100;
  if (!Number.isFinite(pnlPercent)) return null;

  const positionBand: PositionBand =
    pnlPercent >= 3 ? 'ahead' : pnlPercent <= -3 ? 'behind' : 'even';
  const average = breakdown.latest_sma200;
  const trendNote =
    average === null || !Number.isFinite(average) || average <= 0
      ? ''
      : price > average
        ? 'Your price is above the 200-day average - in line with the long-term trend.'
        : price < average
          ? 'Your price is below the 200-day average - against the long-term trend.'
          : '';
  const stance = STANCE_MATRIX[matrixRating(breakdown)][positionBand];

  return {
    pnlPercent,
    positionBand,
    positionLine: positionLine(
      pnlPercent,
      positionBand,
      mode,
      price,
      breakdown.latest_close
    ),
    trendNote,
    stanceHeadline: stance.headline,
    stanceExplanation: stance.explanation,
  };
}
