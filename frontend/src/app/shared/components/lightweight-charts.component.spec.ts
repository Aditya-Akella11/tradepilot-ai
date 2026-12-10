import { TestBed } from '@angular/core/testing';
import { CandleBar, IndicatorSeriesPoint } from '../../core/models/api.models';
import { THEME_STORAGE_KEY, ThemeService } from '../../core/services/theme.service';
import {
  PriceLightweightChartComponent,
  getChartPalette,
} from './lightweight-charts.component';

function makeBars(): CandleBar[] {
  return [
    { date: '2026-10-01', open: 100, high: 104, low: 99, close: 103, volume: 1000 },
    { date: '2026-10-02', open: 103, high: 106, low: 102, close: 105, volume: 1200 },
    { date: '2026-10-05', open: 105, high: 108, low: 104, close: 107, volume: 1100 },
    { date: '2026-10-06', open: 107, high: 110, low: 106, close: 109, volume: 1300 },
  ];
}

function makeSeries(): IndicatorSeriesPoint[] {
  return [
    { date: '2026-10-01', close: 103, sma20: 101, sma50: 99, rsi14: 55, macd: 0.5, macd_signal: 0.4, macd_histogram: 0.1, volume: 1000 },
    { date: '2026-10-02', close: 105, sma20: 102, sma50: 99.5, rsi14: 58, macd: 0.6, macd_signal: 0.45, macd_histogram: 0.15, volume: 1200 },
    { date: '2026-10-05', close: 107, sma20: 103, sma50: 100, rsi14: 60, macd: 0.7, macd_signal: 0.5, macd_histogram: 0.2, volume: 1100 },
    { date: '2026-10-06', close: 109, sma20: 104, sma50: 100.5, rsi14: 62, macd: 0.8, macd_signal: 0.55, macd_histogram: 0.25, volume: 1300 },
  ];
}

describe('PriceLightweightChartComponent', () => {
  beforeEach(async () => {
    localStorage.clear();
    await TestBed.configureTestingModule({
      imports: [PriceLightweightChartComponent],
    }).compileComponents();
  });

  afterEach(() => {
    localStorage.removeItem(THEME_STORAGE_KEY);
  });

  it('updates chart theme options without recreating chart or resetting visible range', () => {
    const themeService = TestBed.inject(ThemeService);
    themeService.setPreference('dark');

    const fixture = TestBed.createComponent(PriceLightweightChartComponent);
    const component = fixture.componentInstance;
    component.history = makeBars();
    component.series = makeSeries();
    fixture.detectChanges();

    const chart = (component as unknown as { chart: NonNullable<unknown> & { options: () => { layout: { background: { color?: string }; textColor: string } }; applyOptions: (o: unknown) => void; timeScale: () => { setVisibleLogicalRange: (r: { from: number; to: number }) => void; getVisibleLogicalRange: () => { from: number; to: number } | null } } }).chart;
    expect(chart).toBeTruthy();

    // Zoom into a custom range and verify it survives theme change
    chart.timeScale().setVisibleLogicalRange({ from: 1, to: 2.5 });
    const rangeBefore = chart.timeScale().getVisibleLogicalRange();
    const applySpy = spyOn(chart, 'applyOptions').and.callThrough();

    themeService.setPreference('light');
    fixture.detectChanges();

    const lightPalette = getChartPalette('light');
    expect(applySpy).toHaveBeenCalled();
    expect(chart.options().layout.background.color).toBe(lightPalette.background);
    expect(chart.options().layout.textColor).toBe(lightPalette.text);
    // Same chart instance & same visible logical range preserved
    expect((component as unknown as { chart: unknown }).chart).toBe(chart);
    expect(chart.timeScale().getVisibleLogicalRange()).toEqual(rangeBefore);
  });
});
