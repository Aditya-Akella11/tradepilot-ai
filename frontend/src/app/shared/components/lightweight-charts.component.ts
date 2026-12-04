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
  signal,
} from '@angular/core';
import {
  ColorType,
  CrosshairMode,
  IChartApi,
  LineStyle,
  Time,
  createChart,
} from 'lightweight-charts';
import {
  CandleBar,
  IndicatorSeriesPoint,
  IntradayPoint,
  IntradayCandlePoint,
  Timeframe,
} from '../../core/models/api.models';

/**
 * Filter stored daily bars to a chart range. Indicator *calculations* are
 * always done on the full history in the backend; this only changes what
 * the chart displays. '1D' returns the last two daily bars (previous close
 * + last close) as the daily fallback when intraday candles are
 * unavailable; when intraday points exist the price chart uses those.
 */
export function sliceByTimeframe<T extends { date?: string }>(arr: T[], tf: Timeframe): T[] {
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

function baseChartOptions(height: number) {
  return {
    height,
    layout: {
      background: { type: ColorType.Solid, color: '#091020' },
      textColor: '#94a3b8',
      fontFamily: '"Inter", system-ui, sans-serif',
    },
    grid: {
      vertLines: { color: 'rgba(30, 41, 59, 0.55)' },
      horzLines: { color: 'rgba(30, 41, 59, 0.55)' },
    },
    crosshair: {
      mode: CrosshairMode.Normal,
      vertLine: { color: '#64748b', style: LineStyle.Dashed },
      horzLine: { color: '#64748b', style: LineStyle.Dashed },
    },
    rightPriceScale: {
      borderColor: '#1e293b',
    },
    timeScale: {
      borderColor: '#1e293b',
      timeVisible: false,
    },
  };
}

@Component({
  selector: 'app-sparkline-svg',
  standalone: true,
  template: `
    <svg
      [attr.viewBox]="'0 0 120 ' + height"
      class="w-full overflow-visible"
      [style.height.px]="height"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <polygon [attr.points]="areaPoints" [attr.fill]="fillColor" />
      <polyline
        fill="none"
        [attr.stroke]="strokeColor"
        stroke-width="2"
        vector-effect="non-scaling-stroke"
        stroke-linecap="round"
        stroke-linejoin="round"
        [attr.points]="linePoints"
      />
    </svg>
  `,
})
export class SparklineSvgComponent {
  @Input({ required: true }) data: number[] = [];
  @Input() positive = true;
  @Input() height = 42;

  get strokeColor(): string {
    return this.positive ? '#10b981' : '#f43f5e';
  }

  get fillColor(): string {
    return this.positive
      ? 'rgba(16, 185, 129, 0.14)'
      : 'rgba(244, 63, 94, 0.14)';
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
  template: `
    <div class="space-y-2.5">
      <div class="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800/80 bg-[#091020] px-3 py-2 text-xs tabular-nums">
        <div class="flex flex-wrap items-center gap-x-4 gap-y-1">
          <span class="font-medium text-slate-300">{{ hoverInfo().date }}</span>
          <span class="text-slate-400">
            Close: <strong class="text-white">\${{ hoverInfo().close.toFixed(2) }}</strong>
          </span>
          @if (showSma20 && hoverInfo().sma20 !== null) {
            <span class="text-blue-400">
              20D Avg: <strong>\${{ hoverInfo().sma20!.toFixed(2) }}</strong>
            </span>
          }
          @if (showSma50 && hoverInfo().sma50 !== null) {
            <span class="text-amber-400">
              50D Avg: <strong>\${{ hoverInfo().sma50!.toFixed(2) }}</strong>
            </span>
          }
        </div>
        <span class="text-[11px] text-slate-400">TradingView Lightweight Charts</span>
      </div>

      <div
        #chartContainer
        class="w-full overflow-hidden rounded-xl border border-slate-800/80 bg-[#091020]"
      ></div>
    </div>
  `,
})
export class PriceLightweightChartComponent
  implements AfterViewInit, OnChanges, OnDestroy
{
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

  readonly hoverInfo = signal<{
    date: string;
    close: number;
    sma20: number | null;
    sma50: number | null;
  }>({ date: '--', close: 0, sma20: null, sma50: null });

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
    this.chart?.remove();
    this.chart = null;
  }

  private renderChart(): void {
    this.chart?.remove();
    this.chart = null;

    const el = this.containerRef.nativeElement;
    if (!this.history.length || !this.series.length) return;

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
    if (this.timeframe === '1D' && this.intradayPoints && this.intradayPoints.length > 1) {
      const opts = baseChartOptions(285) as ReturnType<typeof baseChartOptions> & {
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
        lineColor: isUpPts ? '#10b981' : '#f43f5e',
        topColor: isUpPts ? 'rgba(16, 185, 129, 0.28)' : 'rgba(244, 63, 94, 0.28)',
        bottomColor: 'rgba(16, 185, 129, 0.01)',
        lineWidth: 2,
      });
      area.setData(
        pts.map((pt) => ({
          time: (Math.floor(new Date(pt.time).getTime() / 1000) as unknown) as Time,
          value: pt.close,
        }))
      );
      const last = pts[pts.length - 1];
      this.hoverInfo.set({ date: last.time, close: last.close, sma20: null, sma50: null });
      chart.timeScale().fitContent();
      return;
    }

    const chart = createChart(el, {
      ...baseChartOptions(285),
      width: el.clientWidth || 640,
    });
    this.chart = chart;

    const isUp =
      (candles[candles.length - 1]?.close ?? 0) >= (candles[0]?.close ?? 0);

    if (this.chartStyle === 'candles') {
      const candleSeries = chart.addCandlestickSeries({
        upColor: '#10b981',
        downColor: '#f43f5e',
        borderVisible: false,
        wickUpColor: '#10b981',
        wickDownColor: '#f43f5e',
      });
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
        lineColor: isUp ? '#10b981' : '#f43f5e',
        topColor: isUp
          ? 'rgba(16, 185, 129, 0.28)'
          : 'rgba(244, 63, 94, 0.28)',
        bottomColor: isUp
          ? 'rgba(16, 185, 129, 0.01)'
          : 'rgba(244, 63, 94, 0.01)',
        lineWidth: 2,
      });
      areaSeries.setData(
        candles.map((c) => ({
          time: c.date as Time,
          value: c.close,
        }))
      );
    }

    if (this.showSma20) {
      const sma20Series = chart.addLineSeries({
        color: '#60a5fa',
        lineWidth: 2,
        lineStyle: LineStyle.Dashed,
        priceLineVisible: false,
      });
      sma20Series.setData(
        indSlice
          .filter((p) => p.sma20 !== null)
          .map((p) => ({ time: p.date as Time, value: p.sma20 as number }))
      );
    }

    if (this.showSma50) {
      const sma50Series = chart.addLineSeries({
        color: '#fbbf24',
        lineWidth: 2,
        priceLineVisible: false,
      });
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
  template: `
    <div
      #chartContainer
      class="w-full overflow-hidden rounded-xl border border-slate-800/80 bg-[#091020]"
    ></div>
  `,
})
export class IndicatorLightweightChartComponent
  implements AfterViewInit, OnChanges, OnDestroy
{
  @ViewChild('chartContainer', { static: true })
  containerRef!: ElementRef<HTMLDivElement>;

  @Input({ required: true }) series: IndicatorSeriesPoint[] = [];
  @Input() timeframe: Timeframe = 'ALL';
  @Input({ required: true }) mode!: 'rsi' | 'macd' | 'volume';
  @Input() avgVolume20 = 0;

  private chart: IChartApi | null = null;
  private resizeObs: ResizeObserver | null = null;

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
    this.chart?.remove();
    this.chart = null;
  }

  private renderChart(): void {
    this.chart?.remove();
    this.chart = null;
    if (!this.series.length) return;

    const el = this.containerRef.nativeElement;
    const slice = sliceByTimeframe(this.series, this.timeframe);

    const chart = createChart(el, {
      ...baseChartOptions(145),
      width: el.clientWidth || 480,
    });
    this.chart = chart;

    if (this.mode === 'rsi') {
      const rsiLine = chart.addLineSeries({
        color: '#60a5fa',
        lineWidth: 2,
      });
      rsiLine.setData(
        slice
          .filter((p) => p.rsi14 !== null)
          .map((p) => ({ time: p.date as Time, value: p.rsi14 as number }))
      );
      rsiLine.createPriceLine({
        price: 70,
        color: 'rgba(244, 63, 94, 0.7)',
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: '70',
      });
      rsiLine.createPriceLine({
        price: 30,
        color: 'rgba(16, 185, 129, 0.7)',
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
        color: '#60a5fa',
        lineWidth: 2,
        priceLineVisible: false,
      });
      macdLine.setData(
        slice
          .filter((p) => p.macd !== null)
          .map((p) => ({ time: p.date as Time, value: p.macd as number }))
      );
      const sigLine = chart.addLineSeries({
        color: '#fbbf24',
        lineWidth: 2,
        priceLineVisible: false,
      });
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
        volSeries.createPriceLine({
          price: this.avgVolume20,
          color: '#60a5fa',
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
  template: `
    <div class="space-y-2.5">
      <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div class="flex flex-wrap items-center gap-4">
          <span class="inline-flex items-center gap-1.5 text-slate-300">
            <span class="h-2 w-2 rounded-full bg-blue-400"></span>
            S&amp;P 500
          </span>
          <span class="inline-flex items-center gap-1.5 text-slate-300">
            <span class="h-2 w-2 rounded-full bg-emerald-400"></span>
            Nasdaq
          </span>
          <span class="inline-flex items-center gap-1.5 text-slate-300">
            <span class="h-2 w-2 rounded-full bg-amber-400"></span>
            Dow
          </span>
        </div>
        <span class="text-[11px] text-slate-400">Index Proxy ETFs - Recent Daily Closes (%)</span>
      </div>
      <div
        #chartContainer
        class="w-full overflow-hidden rounded-xl border border-slate-800/80 bg-[#091020]"
      ></div>
    </div>
  `,
})
export class IntradayTrendChartComponent
  implements AfterViewInit, OnChanges, OnDestroy
{
  @ViewChild('chartContainer', { static: true })
  containerRef!: ElementRef<HTMLDivElement>;

  @Input({ required: true }) points: IntradayPoint[] = [];

  private chart: IChartApi | null = null;
  private resizeObs: ResizeObserver | null = null;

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
    this.chart?.remove();
    this.chart = null;
  }

  private renderChart(): void {
    this.chart?.remove();
    this.chart = null;
    if (!this.points.length) return;

    const el = this.containerRef.nativeElement;
    const chart = createChart(el, {
      ...baseChartOptions(165),
      width: el.clientWidth || 480,
      timeScale: { borderColor: '#1e293b', timeVisible: true, secondsVisible: false },
    });
    this.chart = chart;

    // Map "9:30", "10:30", etc. to UNIX timestamps on 2026-12-01
    const toTs = (hhmm: string): Time => {
      const [hh, mm] = hhmm.split(':').map(Number);
      const d = Date.UTC(2026, 11, 1, hh, mm, 0);
      return Math.floor(d / 1000) as Time;
    };

    const sp = chart.addLineSeries({ color: '#60a5fa', lineWidth: 2, priceLineVisible: false });
    sp.setData(this.points.map((p) => ({ time: toTs(p.time), value: p.sp500 })));

    const nq = chart.addLineSeries({ color: '#10b981', lineWidth: 2, priceLineVisible: false });
    nq.setData(this.points.map((p) => ({ time: toTs(p.time), value: p.nasdaq })));

    const dj = chart.addLineSeries({ color: '#fbbf24', lineWidth: 2, priceLineVisible: false });
    dj.setData(this.points.map((p) => ({ time: toTs(p.time), value: p.dow })));

    sp.createPriceLine({
      price: 0,
      color: '#334155',
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: false,
    });

    chart.timeScale().fitContent();
  }
}
