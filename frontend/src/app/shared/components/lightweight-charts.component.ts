import { CommonModule } from '@angular/common';
import {
  AfterViewInit,
  Component,
  ElementRef,
  Input,
  OnChanges,
  OnDestroy,
  SimpleChanges,
  ViewChild,
  effect,
  inject,
  signal,
} from '@angular/core';
import {
  ColorType,
  CrosshairMode,
  IChartApi,
  IPriceLine,
  ISeriesApi,
  LineStyle,
  Time,
  createChart,
} from 'lightweight-charts';
import {
  CandleBar,
  IndicatorSeriesPoint,
  IntradayCandlePoint,
  IntradayPoint,
  Timeframe,
} from '../../core/models/api.models';
import { ResolvedTheme, ThemeService } from '../../core/services/theme.service';

export interface ChartThemePalette {
  background: string;
  text: string;
  grid: string;
  border: string;
  crosshair: string;
  zeroLine: string;
  up: string;
  upTop: string;
  upBottom: string;
  down: string;
  downTop: string;
  downBottom: string;
  sma20: string;
  sma50: string;
  rsi: string;
  rsiOverbought: string;
  rsiOversold: string;
  macd: string;
  macdSignal: string;
  volAvg: string;
}

export function getChartPalette(theme: ResolvedTheme): ChartThemePalette {
  if (theme === 'light') {
    return {
      background: '#ffffff',
      text: '#475569',
      grid: 'rgba(148, 163, 184, 0.26)',
      border: '#cbd5e1',
      crosshair: '#64748b',
      zeroLine: '#94a3b8',
      up: '#059669',
      upTop: 'rgba(5, 150, 105, 0.22)',
      upBottom: 'rgba(5, 150, 105, 0.01)',
      down: '#e11d48',
      downTop: 'rgba(225, 29, 72, 0.20)',
      downBottom: 'rgba(225, 29, 72, 0.01)',
      sma20: '#2563eb',
      sma50: '#d97706',
      rsi: '#2563eb',
      rsiOverbought: 'rgba(225, 29, 72, 0.75)',
      rsiOversold: 'rgba(5, 150, 105, 0.75)',
      macd: '#2563eb',
      macdSignal: '#d97706',
      volAvg: '#2563eb',
    };
  }

  return {
    background: '#091020',
    text: '#94a3b8',
    grid: 'rgba(30, 41, 59, 0.55)',
    border: '#1e293b',
    crosshair: '#64748b',
    zeroLine: '#334155',
    up: '#10b981',
    upTop: 'rgba(16, 185, 129, 0.28)',
    upBottom: 'rgba(16, 185, 129, 0.01)',
    down: '#f43f5e',
    downTop: 'rgba(244, 63, 94, 0.28)',
    downBottom: 'rgba(244, 63, 94, 0.01)',
    sma20: '#60a5fa',
    sma50: '#fbbf24',
    rsi: '#60a5fa',
    rsiOverbought: 'rgba(244, 63, 94, 0.7)',
    rsiOversold: 'rgba(16, 185, 129, 0.7)',
    macd: '#60a5fa',
    macdSignal: '#fbbf24',
    volAvg: '#60a5fa',
  };
}

/**
 * Filter stored daily bars to a chart range. Indicator *calculations* are
 * always done on the full history in the backend; this only changes what
 * the chart displays. '1D' returns the last two daily bars (previous close
 * + last close) as the daily fallback when intraday candles are
 * unavailable; when intraday points exist the price chart uses those.
 */
export function sliceByTimeframe<T extends { date?: string }>(
  arr: T[],
  tf: Timeframe
): T[] {
  if (!arr.length) return arr;
  if (tf === 'ALL') return arr;
  if (tf === 'YTD') {
    const lastDate = arr[arr.length - 1].date;
    if (lastDate) {
      const jan1 = `${lastDate.slice(0, 4)}-01-01`;
      const ytd = arr.filter((x) => (x.date ?? '') >= jan1);
      if (ytd.length) return ytd;
    }
    return arr;
  }
  const counts: Record<Exclude<Timeframe, 'ALL' | 'YTD'>, number> = {
    '1D': 2,
    '5D': 5,
    '1M': 22,
    '3M': 66,
    '6M': 126,
    '1Y': 252,
    '5Y': 1260,
  };
  return arr.slice(-Math.min(counts[tf], arr.length));
}

/** Percent change of a range: first close vs last close. */
export function rangeChangePercent(bars: { close: number }[]): number {
  if (bars.length < 2) return 0;
  const first = bars[0].close;
  const last = bars[bars.length - 1].close;
  return first ? ((last - first) / first) * 100 : 0;
}

function baseChartOptions(height: number, palette: ChartThemePalette) {
  return {
    height,
    layout: {
      background: { type: ColorType.Solid, color: palette.background },
      textColor: palette.text,
      fontFamily: '"Inter", system-ui, sans-serif',
    },
    grid: {
      vertLines: { color: palette.grid },
      horzLines: { color: palette.grid },
    },
    crosshair: {
      mode: CrosshairMode.Normal,
      vertLine: { color: palette.crosshair, style: LineStyle.Dashed },
      horzLine: { color: palette.crosshair, style: LineStyle.Dashed },
    },
    rightPriceScale: {
      borderColor: palette.border,
    },
    timeScale: {
      borderColor: palette.border,
      timeVisible: false,
    },
  };
}

function applyThemeOptionsToChart(
  chart: IChartApi,
  palette: ChartThemePalette
): void {
  chart.applyOptions({
    layout: {
      background: { type: ColorType.Solid, color: palette.background },
      textColor: palette.text,
    },
    grid: {
      vertLines: { color: palette.grid },
      horzLines: { color: palette.grid },
    },
    crosshair: {
      vertLine: { color: palette.crosshair },
      horzLine: { color: palette.crosshair },
    },
    rightPriceScale: {
      borderColor: palette.border,
    },
    timeScale: {
      borderColor: palette.border,
    },
  });
}

@Component({
  selector: 'app-sparkline-svg',
  standalone: true,
  templateUrl: './sparkline-svg.component.html',
})
export class SparklineSvgComponent {
  private readonly themeService = inject(ThemeService);

  @Input({ required: true }) data: number[] = [];
  @Input() positive = true;
  @Input() height = 42;

  get strokeColor(): string {
    const palette = getChartPalette(this.themeService.resolvedTheme());
    return this.positive ? palette.up : palette.down;
  }

  get fillColor(): string {
    const isLight = this.themeService.resolvedTheme() === 'light';
    if (this.positive) {
      return isLight ? 'rgba(5, 150, 105, 0.16)' : 'rgba(16, 185, 129, 0.14)';
    }
    return isLight ? 'rgba(225, 29, 72, 0.15)' : 'rgba(244, 63, 94, 0.14)';
  }

  get linePoints(): string {
    if (this.data.length < 2) return '';
    const min = Math.min(...this.data);
    const max = Math.max(...this.data);
    const range = max - min || 1;
    const pad = 4;
    return this.data
      .map((v, i) => {
        const x = (i / (this.data.length - 1)) * 120;
        const y = pad + ((max - v) / range) * (this.height - pad * 2);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
  }

  get areaPoints(): string {
    if (!this.linePoints) return '';
    return `0,${this.height} ${this.linePoints} 120,${this.height}`;
  }
}

@Component({
  selector: 'app-price-lightweight-chart',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './price-lightweight-chart.component.html',
})
export class PriceLightweightChartComponent
  implements AfterViewInit, OnChanges, OnDestroy
{
  private readonly themeService = inject(ThemeService);

  @ViewChild('chartContainer', { static: true })
  containerRef!: ElementRef<HTMLDivElement>;

  @Input({ required: true }) history: CandleBar[] = [];
  @Input({ required: true }) series: IndicatorSeriesPoint[] = [];
  @Input() timeframe: Timeframe = '6M';
  @Input() intradayPoints: IntradayCandlePoint[] | null = null;
  @Input() chartStyle: 'area' | 'candles' = 'area';
  @Input() showSma20 = true;
  @Input() showSma50 = true;

  private chart: IChartApi | null = null;
  private resizeObs: ResizeObserver | null = null;
  private areaSeriesRef: { api: ISeriesApi<'Area'>; isUp: boolean } | null = null;
  private candleSeriesRef: ISeriesApi<'Candlestick'> | null = null;
  private sma20SeriesRef: ISeriesApi<'Line'> | null = null;
  private sma50SeriesRef: ISeriesApi<'Line'> | null = null;

  readonly hoverInfo = signal<{
    date: string;
    close: number;
    sma20: number | null;
    sma50: number | null;
  }>({ date: '--', close: 0, sma20: null, sma50: null });

  constructor() {
    effect(() => {
      const resolved = this.themeService.resolvedTheme();
      if (!this.chart) return;
      const palette = getChartPalette(resolved);
      applyThemeOptionsToChart(this.chart, palette);

      if (this.areaSeriesRef) {
        const { api, isUp } = this.areaSeriesRef;
        api.applyOptions({
          lineColor: isUp ? palette.up : palette.down,
          topColor: isUp ? palette.upTop : palette.downTop,
          bottomColor: isUp ? palette.upBottom : palette.downBottom,
        });
      }
      if (this.candleSeriesRef) {
        this.candleSeriesRef.applyOptions({
          upColor: palette.up,
          downColor: palette.down,
          wickUpColor: palette.up,
          wickDownColor: palette.down,
        });
      }
      if (this.sma20SeriesRef) {
        this.sma20SeriesRef.applyOptions({ color: palette.sma20 });
      }
      if (this.sma50SeriesRef) {
        this.sma50SeriesRef.applyOptions({ color: palette.sma50 });
      }
    });
  }

  ngAfterViewInit(): void {
    this.renderChart();
    this.resizeObs = new ResizeObserver((entries) => {
      if (this.chart && entries[0]) {
        this.chart.applyOptions({
          width: Math.max(240, Math.floor(entries[0].contentRect.width)),
        });
      }
    });
    this.resizeObs.observe(this.containerRef.nativeElement);
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (this.containerRef && !changes['history']?.firstChange) {
      this.renderChart();
    }
  }

  ngOnDestroy(): void {
    this.resizeObs?.disconnect();
    this.clearSeriesRefs();
    this.chart?.remove();
    this.chart = null;
  }

  private clearSeriesRefs(): void {
    this.areaSeriesRef = null;
    this.candleSeriesRef = null;
    this.sma20SeriesRef = null;
    this.sma50SeriesRef = null;
  }

  private renderChart(): void {
    this.clearSeriesRefs();
    this.chart?.remove();
    this.chart = null;

    const el = this.containerRef.nativeElement;
    if (!this.history.length || !this.series.length) return;

    const palette = getChartPalette(this.themeService.resolvedTheme());
    const candles = sliceByTimeframe(this.history, this.timeframe);
    const indSlice = sliceByTimeframe(this.series, this.timeframe);

    const lastPt = indSlice[indSlice.length - 1];
    if (lastPt) {
      this.hoverInfo.set({
        date: lastPt.date,
        close: lastPt.close,
        sma20: lastPt.sma20,
        sma50: lastPt.sma50,
      });
    }

    // 1D with real intraday candles: render those instead of daily bars.
    if (
      this.timeframe === '1D' &&
      this.intradayPoints &&
      this.intradayPoints.length > 1
    ) {
      const opts = baseChartOptions(285, palette) as ReturnType<
        typeof baseChartOptions
      > & {
        timeScale: Record<string, unknown>;
      };
      const chart = createChart(el, {
        ...opts,
        timeScale: { ...opts.timeScale, timeVisible: true, secondsVisible: false },
        width: el.clientWidth || 640,
      });
      this.chart = chart;
      const pts = this.intradayPoints;
      const isUpPts = pts[pts.length - 1].close >= pts[0].close;
      const area = chart.addAreaSeries({
        lineColor: isUpPts ? palette.up : palette.down,
        topColor: isUpPts ? palette.upTop : palette.downTop,
        bottomColor: isUpPts ? palette.upBottom : palette.downBottom,
        lineWidth: 2,
      });
      this.areaSeriesRef = { api: area, isUp: isUpPts };
      area.setData(
        pts.map((pt) => ({
          time: (Math.floor(new Date(pt.time).getTime() / 1000) as unknown) as Time,
          value: pt.close,
        }))
      );
      const last = pts[pts.length - 1];
      this.hoverInfo.set({
        date: last.time,
        close: last.close,
        sma20: null,
        sma50: null,
      });
      chart.timeScale().fitContent();
      return;
    }

    const chart = createChart(el, {
      ...baseChartOptions(285, palette),
      width: el.clientWidth || 640,
    });
    this.chart = chart;

    const isUp =
      (candles[candles.length - 1]?.close ?? 0) >= (candles[0]?.close ?? 0);

    if (this.chartStyle === 'candles') {
      const candleSeries = chart.addCandlestickSeries({
        upColor: palette.up,
        downColor: palette.down,
        borderVisible: false,
        wickUpColor: palette.up,
        wickDownColor: palette.down,
      });
      this.candleSeriesRef = candleSeries;
      candleSeries.setData(
        candles.map((c) => ({
          time: c.date as Time,
          open: c.open,
          high: c.high,
          low: c.low,
          close: c.close,
        }))
      );
    } else {
      const areaSeries = chart.addAreaSeries({
        lineColor: isUp ? palette.up : palette.down,
        topColor: isUp ? palette.upTop : palette.downTop,
        bottomColor: isUp ? palette.upBottom : palette.downBottom,
        lineWidth: 2,
      });
      this.areaSeriesRef = { api: areaSeries, isUp };
      areaSeries.setData(
        candles.map((c) => ({
          time: c.date as Time,
          value: c.close,
        }))
      );
    }

    if (this.showSma20) {
      const sma20Series = chart.addLineSeries({
        color: palette.sma20,
        lineWidth: 2,
        lineStyle: LineStyle.Dashed,
        priceLineVisible: false,
      });
      this.sma20SeriesRef = sma20Series;
      sma20Series.setData(
        indSlice
          .filter((p) => p.sma20 !== null)
          .map((p) => ({ time: p.date as Time, value: p.sma20 as number }))
      );
    }

    if (this.showSma50) {
      const sma50Series = chart.addLineSeries({
        color: palette.sma50,
        lineWidth: 2,
        priceLineVisible: false,
      });
      this.sma50SeriesRef = sma50Series;
      sma50Series.setData(
        indSlice
          .filter((p) => p.sma50 !== null)
          .map((p) => ({ time: p.date as Time, value: p.sma50 as number }))
      );
    }

    const byDate = new Map(indSlice.map((p) => [p.date, p]));
    chart.subscribeCrosshairMove((param) => {
      const t = param.time as string | undefined;
      if (!t) {
        if (lastPt) {
          this.hoverInfo.set({
            date: lastPt.date,
            close: lastPt.close,
            sma20: lastPt.sma20,
            sma50: lastPt.sma50,
          });
        }
        return;
      }
      const match = byDate.get(t);
      if (match) {
        this.hoverInfo.set({
          date: match.date,
          close: match.close,
          sma20: match.sma20,
          sma50: match.sma50,
        });
      }
    });

    chart.timeScale().fitContent();
  }
}

@Component({
  selector: 'app-indicator-lightweight-chart',
  standalone: true,
  templateUrl: './indicator-lightweight-chart.component.html',
})
export class IndicatorLightweightChartComponent
  implements AfterViewInit, OnChanges, OnDestroy
{
  private readonly themeService = inject(ThemeService);

  @ViewChild('chartContainer', { static: true })
  containerRef!: ElementRef<HTMLDivElement>;

  @Input({ required: true }) series: IndicatorSeriesPoint[] = [];
  @Input() timeframe: Timeframe = 'ALL';
  @Input({ required: true }) mode!: 'rsi' | 'macd' | 'volume';
  @Input() avgVolume20 = 0;

  private chart: IChartApi | null = null;
  private resizeObs: ResizeObserver | null = null;
  private rsiLineRef: ISeriesApi<'Line'> | null = null;
  private rsiOverboughtLine: IPriceLine | null = null;
  private rsiOversoldLine: IPriceLine | null = null;
  private macdLineRef: ISeriesApi<'Line'> | null = null;
  private macdSignalRef: ISeriesApi<'Line'> | null = null;
  private avgVolPriceLine: IPriceLine | null = null;

  constructor() {
    effect(() => {
      const resolved = this.themeService.resolvedTheme();
      if (!this.chart) return;
      const palette = getChartPalette(resolved);
      applyThemeOptionsToChart(this.chart, palette);

      this.rsiLineRef?.applyOptions({ color: palette.rsi });
      this.rsiOverboughtLine?.applyOptions({ color: palette.rsiOverbought });
      this.rsiOversoldLine?.applyOptions({ color: palette.rsiOversold });
      this.macdLineRef?.applyOptions({ color: palette.macd });
      this.macdSignalRef?.applyOptions({ color: palette.macdSignal });
      this.avgVolPriceLine?.applyOptions({ color: palette.volAvg });
    });
  }

  ngAfterViewInit(): void {
    this.renderChart();
    this.resizeObs = new ResizeObserver((entries) => {
      if (this.chart && entries[0]) {
        this.chart.applyOptions({
          width: Math.max(220, Math.floor(entries[0].contentRect.width)),
        });
      }
    });
    this.resizeObs.observe(this.containerRef.nativeElement);
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (this.containerRef && !changes['series']?.firstChange) {
      this.renderChart();
    }
  }

  ngOnDestroy(): void {
    this.resizeObs?.disconnect();
    this.clearSeriesRefs();
    this.chart?.remove();
    this.chart = null;
  }

  private clearSeriesRefs(): void {
    this.rsiLineRef = null;
    this.rsiOverboughtLine = null;
    this.rsiOversoldLine = null;
    this.macdLineRef = null;
    this.macdSignalRef = null;
    this.avgVolPriceLine = null;
  }

  private renderChart(): void {
    this.clearSeriesRefs();
    this.chart?.remove();
    this.chart = null;
    if (!this.series.length) return;

    const palette = getChartPalette(this.themeService.resolvedTheme());
    const el = this.containerRef.nativeElement;
    const slice = sliceByTimeframe(this.series, this.timeframe);

    const chart = createChart(el, {
      ...baseChartOptions(145, palette),
      width: el.clientWidth || 480,
    });
    this.chart = chart;

    if (this.mode === 'rsi') {
      const rsiLine = chart.addLineSeries({
        color: palette.rsi,
        lineWidth: 2,
      });
      this.rsiLineRef = rsiLine;
      rsiLine.setData(
        slice
          .filter((p) => p.rsi14 !== null)
          .map((p) => ({ time: p.date as Time, value: p.rsi14 as number }))
      );
      this.rsiOverboughtLine = rsiLine.createPriceLine({
        price: 70,
        color: palette.rsiOverbought,
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: '70',
      });
      this.rsiOversoldLine = rsiLine.createPriceLine({
        price: 30,
        color: palette.rsiOversold,
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: '30',
      });
    } else if (this.mode === 'macd') {
      const hist = chart.addHistogramSeries({
        priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
      });
      hist.setData(
        slice
          .filter((p) => p.macd_histogram !== null)
          .map((p) => ({
            time: p.date as Time,
            value: p.macd_histogram as number,
            color:
              (p.macd_histogram ?? 0) >= 0
                ? 'rgba(16, 185, 129, 0.55)'
                : 'rgba(244, 63, 94, 0.55)',
          }))
      );
      const macdLine = chart.addLineSeries({
        color: palette.macd,
        lineWidth: 2,
        priceLineVisible: false,
      });
      this.macdLineRef = macdLine;
      macdLine.setData(
        slice
          .filter((p) => p.macd !== null)
          .map((p) => ({ time: p.date as Time, value: p.macd as number }))
      );
      const sigLine = chart.addLineSeries({
        color: palette.macdSignal,
        lineWidth: 2,
        priceLineVisible: false,
      });
      this.macdSignalRef = sigLine;
      sigLine.setData(
        slice
          .filter((p) => p.macd_signal !== null)
          .map((p) => ({
            time: p.date as Time,
            value: p.macd_signal as number,
          }))
      );
    } else {
      const volSeries = chart.addHistogramSeries({
        priceFormat: { type: 'volume' },
      });
      volSeries.setData(
        slice.map((p, i) => {
          const prev = slice[i - 1]?.close ?? p.close;
          const up = p.close >= prev;
          return {
            time: p.date as Time,
            value: p.volume,
            color: up
              ? 'rgba(16, 185, 129, 0.65)'
              : 'rgba(244, 63, 94, 0.65)',
          };
        })
      );
      if (this.avgVolume20 > 0) {
        this.avgVolPriceLine = volSeries.createPriceLine({
          price: this.avgVolume20,
          color: palette.volAvg,
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: '20D Avg',
        });
      }
    }

    chart.timeScale().fitContent();
  }
}

@Component({
  selector: 'app-intraday-trend-chart',
  standalone: true,
  templateUrl: './intraday-trend-chart.component.html',
})
export class IntradayTrendChartComponent
  implements AfterViewInit, OnChanges, OnDestroy
{
  private readonly themeService = inject(ThemeService);

  @ViewChild('chartContainer', { static: true })
  containerRef!: ElementRef<HTMLDivElement>;

  @Input({ required: true }) points: IntradayPoint[] = [];

  private chart: IChartApi | null = null;
  private resizeObs: ResizeObserver | null = null;
  private spSeries: ISeriesApi<'Line'> | null = null;
  private nqSeries: ISeriesApi<'Line'> | null = null;
  private djSeries: ISeriesApi<'Line'> | null = null;
  private zeroPriceLine: IPriceLine | null = null;

  constructor() {
    effect(() => {
      const resolved = this.themeService.resolvedTheme();
      if (!this.chart) return;
      const palette = getChartPalette(resolved);
      applyThemeOptionsToChart(this.chart, palette);

      this.spSeries?.applyOptions({ color: palette.sma20 });
      this.nqSeries?.applyOptions({ color: palette.up });
      this.djSeries?.applyOptions({ color: palette.sma50 });
      this.zeroPriceLine?.applyOptions({ color: palette.zeroLine });
    });
  }

  ngAfterViewInit(): void {
    this.renderChart();
    this.resizeObs = new ResizeObserver((entries) => {
      if (this.chart && entries[0]) {
        this.chart.applyOptions({
          width: Math.max(220, Math.floor(entries[0].contentRect.width)),
        });
      }
    });
    this.resizeObs.observe(this.containerRef.nativeElement);
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (this.containerRef && !changes['points']?.firstChange) {
      this.renderChart();
    }
  }

  ngOnDestroy(): void {
    this.resizeObs?.disconnect();
    this.clearSeriesRefs();
    this.chart?.remove();
    this.chart = null;
  }

  private clearSeriesRefs(): void {
    this.spSeries = null;
    this.nqSeries = null;
    this.djSeries = null;
    this.zeroPriceLine = null;
  }

  private renderChart(): void {
    this.clearSeriesRefs();
    this.chart?.remove();
    this.chart = null;
    if (!this.points.length) return;

    const palette = getChartPalette(this.themeService.resolvedTheme());
    const el = this.containerRef.nativeElement;
    const chart = createChart(el, {
      ...baseChartOptions(165, palette),
      width: el.clientWidth || 480,
      timeScale: {
        borderColor: palette.border,
        timeVisible: true,
        secondsVisible: false,
      },
    });
    this.chart = chart;

    // Map "9:30", "10:30", etc. to UNIX timestamps on 2026-12-01
    const toTs = (hhmm: string): Time => {
      const [hh, mm] = hhmm.split(':').map(Number);
      const d = Date.UTC(2026, 11, 1, hh, mm, 0);
      return Math.floor(d / 1000) as Time;
    };

    const sp = chart.addLineSeries({
      color: palette.sma20,
      lineWidth: 2,
      priceLineVisible: false,
    });
    sp.setData(this.points.map((p) => ({ time: toTs(p.time), value: p.sp500 })));
    this.spSeries = sp;

    const nq = chart.addLineSeries({
      color: palette.up,
      lineWidth: 2,
      priceLineVisible: false,
    });
    nq.setData(
      this.points.map((p) => ({ time: toTs(p.time), value: p.nasdaq }))
    );
    this.nqSeries = nq;

    const dj = chart.addLineSeries({
      color: palette.sma50,
      lineWidth: 2,
      priceLineVisible: false,
    });
    dj.setData(this.points.map((p) => ({ time: toTs(p.time), value: p.dow })));
    this.djSeries = dj;

    this.zeroPriceLine = sp.createPriceLine({
      price: 0,
      color: palette.zeroLine,
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: false,
    });

    chart.timeScale().fitContent();
  }
}
