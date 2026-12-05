import { SignalType, TrendBias } from '../../core/models/api.models';
import {
  computePriceStance,
  PriceStanceBreakdown,
} from './price-stance';

const matrix = [
  {
    signal: 'BUY' as SignalType,
    trend_bias: 'Bullish' as TrendBias,
    label: 'BUY',
    copy: {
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
  },
  {
    signal: 'WATCH' as SignalType,
    trend_bias: 'Bullish' as TrendBias,
    label: 'WATCH (Bullish)',
    copy: {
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
  },
  {
    signal: 'HOLD' as SignalType,
    trend_bias: 'Neutral' as TrendBias,
    label: 'HOLD',
    copy: {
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
  },
  {
    signal: 'WATCH' as SignalType,
    trend_bias: 'Bearish' as TrendBias,
    label: 'WATCH (Bearish)',
    copy: {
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
  },
  {
    signal: 'SELL' as SignalType,
    trend_bias: 'Bearish' as TrendBias,
    label: 'SELL',
    copy: {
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
  },
];

const positionCases = [
  { band: 'ahead' as const, enteredPrice: 95 },
  { band: 'even' as const, enteredPrice: 100 },
  { band: 'behind' as const, enteredPrice: 105 },
];

function breakdown(
  signal: SignalType = 'BUY',
  trend_bias: TrendBias = 'Bullish',
  latest_close = 100,
  latest_sma200: number | null = 90
): PriceStanceBreakdown {
  return { signal, trend_bias, latest_close, latest_sma200 };
}

describe('computePriceStance', () => {
  for (const rating of matrix) {
    for (const position of positionCases) {
      it(`returns the ${rating.label} ${position.band} matrix stance`, () => {
        const stance = computePriceStance(
          breakdown(rating.signal, rating.trend_bias),
          position.enteredPrice,
          'bought'
        );

        expect(stance?.positionBand).toBe(position.band);
        expect(stance?.stanceHeadline).toBe(rating.copy[position.band].headline);
        expect(stance?.stanceExplanation).toBe(
          rating.copy[position.band].explanation
        );
      });
    }
  }

  it('uses the neutral HOLD stance for a shock-day WATCH with neutral outlook', () => {
    const stance = computePriceStance(
      breakdown('WATCH', 'Neutral'),
      95,
      'bought'
    );

    expect(stance?.stanceHeadline).toBe('Hold - no new signal');
  });

  it('uses the exact positive and negative 3% band boundaries', () => {
    expect(computePriceStance(breakdown('BUY', 'Bullish', 103), 100, 'bought')?.positionBand)
      .toBe('ahead');
    expect(computePriceStance(breakdown('BUY', 'Bullish', 97), 100, 'bought')?.positionBand)
      .toBe('behind');
    expect(computePriceStance(breakdown('BUY', 'Bullish', 102.9), 100, 'bought')?.positionBand)
      .toBe('even');
  });

  it('compares the entered price with the 200-day average when available', () => {
    expect(computePriceStance(breakdown('BUY', 'Bullish', 100, 95), 100, 'bought')?.trendNote)
      .toBe('Your price is above the 200-day average - in line with the long-term trend.');
    expect(computePriceStance(breakdown('BUY', 'Bullish', 100, 105), 100, 'bought')?.trendNote)
      .toBe('Your price is below the 200-day average - against the long-term trend.');
  });

  it('omits the trend note when the 200-day average is unavailable or equal', () => {
    expect(computePriceStance(breakdown('BUY', 'Bullish', 100, null), 100, 'bought')?.trendNote)
      .toBe('');
    expect(computePriceStance(breakdown('BUY', 'Bullish', 100, 100), 100, 'bought')?.trendNote)
      .toBe('');
  });

  it('uses bought-mode position wording with signed returns', () => {
    expect(computePriceStance(breakdown('BUY', 'Bullish', 103), 100, 'bought')?.positionLine)
      .toBe("You're ahead +3.0% on your price");
    expect(computePriceStance(breakdown('BUY', 'Bullish', 97), 100, 'bought')?.positionLine)
      .toBe("You're behind -3.0% on your price");
    expect(computePriceStance(breakdown(), 100, 'bought')?.positionLine)
      .toBe("You're about even with your price");
  });

  it('uses considering-mode wording relative to the latest close', () => {
    expect(computePriceStance(breakdown('BUY', 'Bullish', 103), 100, 'considering')?.positionLine)
      .toBe('That price is 3.0% below the latest close');
    expect(computePriceStance(breakdown('BUY', 'Bullish', 100), 99, 'considering')?.positionLine)
      .toBe('That price is 1.0% below the latest close');
    expect(computePriceStance(breakdown('BUY', 'Bullish', 97), 100, 'considering')?.positionLine)
      .toBe('That price is 3.0% above the latest close');
    expect(computePriceStance(breakdown('BUY', 'Bullish', 100), 101, 'considering')?.positionLine)
      .toBe('That price is 1.0% above the latest close');
    expect(computePriceStance(breakdown(), 100, 'considering')?.positionLine)
      .toBe('That price is about the latest close');
  });

  it('returns no verdict for empty, non-numeric, non-positive, or NaN input', () => {
    for (const enteredPrice of ['', 'not a price', 0, -1, Number.NaN, null]) {
      expect(computePriceStance(breakdown(), enteredPrice, 'bought')).toBeNull();
    }
  });

  it('does not mutate the supplied model context', () => {
    const modelContext = breakdown('BUY', 'Bullish', 100, 90);
    const original = { ...modelContext };

    computePriceStance(modelContext, 95, 'bought');

    expect(modelContext).toEqual(original);
  });
});
