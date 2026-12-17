export type SignalType = 'BUY' | 'HOLD' | 'WATCH' | 'SELL';
export type TrendBias = 'Bullish' | 'Neutral' | 'Bearish';
export type RiskLevel = 'Low' | 'Moderate' | 'Elevated' | 'High';
export type Timeframe = '1D' | '5D' | '1M' | '3M' | '6M' | 'YTD' | '1Y' | '5Y' | 'ALL';
export type DataSourceBadge = 'from_database' | 'fetched_live_and_saved';

export interface User {
  id: number;
  email: string;
  domain: string;
  is_admin: boolean;
  created_at: string;
  can_use_simulator: boolean;
  last_opened_at: string | null;
  previous_last_opened_at: string | null;
  rating_changes_since_last_visit: number;
}

export interface AdminUser {
  email: string;
  is_admin: boolean;
  created_at: string;
  last_opened_at: string | null;
}

export interface DomainAvailability {
  domain: string;
  max_accounts: number;
  used_accounts: number;
  remaining_spots: number;
}

export interface MarketIndex {
  id: string;
  symbol: string;
  name: string;
  short_desc: string;
  value: number;
  change: number;
  change_percent: number;
  sparkline: number[];
  provider_label: string;
}

export interface SectorTrend {
  sector: string;
  change_percent: number;
  mood: string;
  beginner_note: string;
}

export interface IntradayPoint {
  time: string;
  sp500: number;
  nasdaq: number;
  dow: number;
}

export interface DailyMarketTrend {
  headline: string;
  summary: string;
  advancing_count: number;
  declining_count: number;
  unchanged_count: number;
  intraday_points: IntradayPoint[];
  sectors: SectorTrend[];
}

export interface CandleBar {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface IndicatorSeriesPoint {
  date: string;
  close: number;
  sma20: number | null;
  sma50: number | null;
  rsi14: number | null;
  macd: number | null;
  macd_signal: number | null;
  macd_histogram: number | null;
  volume: number;
}

export interface IndicatorExplanation {
  status_label: string;
  tone: 'positive' | 'neutral' | 'negative' | 'caution';
  simple_meaning: string;
  what_it_is: string;
}

export interface TechnicalIndicators {
  latest_rsi14: number;
  latest_macd: number;
  latest_macd_signal: number;
  latest_macd_histogram: number;
  latest_sma20: number;
  latest_sma50: number;
  latest_sma200: number;
  latest_volume: number;
  avg_volume20: number;
  rsi_explanation: IndicatorExplanation;
  macd_explanation: IndicatorExplanation;
  moving_averages_explanation: IndicatorExplanation;
  volume_explanation: IndicatorExplanation;
  series: IndicatorSeriesPoint[];
}

export interface OpportunityScenario {
  type: string;
  title: string;
  description: string;
  trigger_price_range: string;
}

export interface StockSummary {
  ticker: string;
  name: string;
  sector: string;
  price: number;
  change: number;
  change_percent: number;
  five_day_change_percent: number | null;
  market_cap: string;
  pe_ratio: string;
  dividend_yield: string;
  week52_high: number;
  week52_low: number;
  signal: SignalType;
  trend_bias: TrendBias;
  confidence_score: number;
  risk_level: RiskLevel;
  beginner_one_liner: string;
  data_source: DataSourceBadge;
  data_source_label: string;
  latest_bar_date: string;
}

export interface StockCatalogEntry {
  ticker: string;
  name: string;
  sector: string;
}

export interface ScreenerStock extends StockSummary {
  score: number;
  rsi: number;
  price_vs_sma200_percent: number | null;
}

export interface ScreenerResponse {
  total: number;
  page: number;
  page_size: number;
  items: ScreenerStock[];
  sectors: string[];
}

export interface SignalFactor {
  indicator: string;
  reading: string;
  verdict: 'Bullish' | 'Bearish' | 'Neutral';
  points: number;
  explanation: string;
}

export interface FlippedFactor {
  indicator: string;
  previous_points: number;
  current_points: number;
  explanation: string;
}

export interface ScoreTrendPoint {
  date: string;
  score: number;
  signal: SignalType;
}

export interface SignalBreakdown {
  total_score: number;
  min_score: number;
  max_score: number;
  signal: SignalType;
  trend_bias: TrendBias;
  confidence_score: number;
  method: string;
  horizon_label: string;
  horizon_detail: string;
  disclaimer: string;
  short_term_note: string;
  single_factor_note: string;
  raw_signal: string;
  is_shock_day: boolean;
  shock_note: string | null;
  previous_date: string | null;
  previous_score: number | null;
  previous_signal: string | null;
  score_change: number | null;
  flipped_factors: FlippedFactor[];
  stability_label: string;
  stability_warning: string | null;
  five_day_return_percent: number | null;
  drawdown_from_20d_high_percent: number | null;
  decline_note: string | null;
  risk_level: string;
  avg_daily_move_percent: number | null;
  risk_note: string;
  score_trend: ScoreTrendPoint[];
  factors: SignalFactor[];
}

export interface StockDetail extends StockSummary {
  ai_summary: string;
  key_bullish_points: string[];
  risk_warnings: string[];
  opportunities: OpportunityScenario[];
  history: CandleBar[];
  indicators: TechnicalIndicators;
  signal_breakdown: SignalBreakdown;
  fundamentals_summary: FundamentalsSummary | null;
}

export interface FundamentalsSummary {
  ticker: string;
  company: string;
  industry: string;
  market_cap: string;
  market_cap_billions: number | null;
  latest_close: number | null;
  latest_close_date: string | null;
  technical_signal: SignalType | null;
  technical_signal_date: string | null;
  quality_score: number | null;
  quality_label: string;
  valuation_score: number | null;
  valuation_label: string;
  category_scores: Record<string, number | null>;
  key_metrics: Record<string, number | null>;
  fcf_yield: number | null;
  data_coverage: { available: number; total: number; percent: number };
  fetched_at: string | null;
  combined_title: string;
  source: string | null;
}

export interface FundamentalsListResponse {
  total: number;
  page: number;
  page_size: number;
  industries: string[];
  coverage_counts: { profiles: number; fundamentals_present: number; missing: number };
  latest_fetched_at: string | null;
  items: FundamentalsSummary[];
}

export interface FundamentalsMetricRow {
  name: string;
  value: number | null;
  peer_median: number | null;
  percentile: number | null;
  comparison_basis: string;
  meaning: string;
}

export interface FundamentalsDetail {
  summary: FundamentalsSummary;
  category_breakdown: Record<string, number | null>;
  grouped_metrics: Record<string, FundamentalsMetricRow[]>;
  peer_median: Record<string, number | null>;
  warnings: string[];
  disclaimer: string;
  combined_interpretation: string;
}

export interface MarketOverview {
  reference_today: string;
  historical_cutoff: string;
  provider_label: string;
  indices: MarketIndex[];
  daily_trends: DailyMarketTrend;
  stocks: StockSummary[];
}

export interface WatchlistItem {
  id: number;
  ticker: string;
  created_at: string;
  name: string | null;
  sector: string | null;
  price: number | null;
  change: number | null;
  change_percent: number | null;
  five_day_change_percent: number | null;
  signal: SignalType | null;
  trend_bias: TrendBias | null;
  confidence_score: number | null;
  risk_level: RiskLevel | null;
  buy_price: number | null;
  pnl_percent: number | null;
  position_band: 'ahead' | 'even' | 'behind' | null;
  your_call: PriceStance | null;
}

export interface PriceStance {
  position_band: 'ahead' | 'even' | 'behind';
  pnl_percent: number;
  stance_headline: 'Hold' | 'Watch' | 'Sell';
  stance_explanation: string;
  reasons: string[];
  position_line: string;
  trend_note: string;
}

export interface PortfolioHolding {
  id: number;
  ticker: string;
  company_name: string;
  shares: number;
  purchase_price: number;
  current_price: number;
  market_value: number;
  cost_basis: number;
  profit_loss: number;
  profit_loss_percent: number;
  day_change_value: number;
  five_day_change_percent: number | null;
  notes: string | null;
  has_market_quote: boolean;
  created_at: string;
}

export interface PortfolioSummary {
  total_value: number;
  total_cost: number;
  total_profit_loss: number;
  total_profit_loss_percent: number;
  day_change: number;
  holdings_count: number;
  holdings: PortfolioHolding[];
}

export interface MarketNewsItem {
  id: string;
  title: string;
  summary: string;
  category: string;
  published_label: string;
  related_tickers: string[];
  source_label: string;
  url: string;
}

export interface EconomicEvent {
  id: string;
  title: string;
  date_label: string;
  time_label: string;
  importance: string;
  forecast_label: string;
  previous_label: string;
  country: string;
}

export interface MarketNewsBundle {
  news: MarketNewsItem[];
  economic_events: EconomicEvent[];
  provider_label: string;
  status_label: string;
}

export interface IntradayCandlePoint {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface IntradayResponse {
  ticker: string;
  day: string;
  available: boolean;
  provider_label: string;
  points: IntradayCandlePoint[];
}

export interface AssistantAskResponse {
  ticker: string;
  question: string;
  answer: string;
}

export interface ForwardOutcome {
  horizon_label: string;
  trading_days: number;
  future_date: string;
  future_price: number;
  return_percent: number;
}

export interface SimulatorResult {
  ticker: string;
  company_name: string;
  requested_date: string;
  as_of_date: string;
  close_price: number;
  day_change_percent: number;
  indicators: TechnicalIndicators;
  signal_breakdown: SignalBreakdown;
  forward_outcomes: ForwardOutcome[];
  spy_forward: ForwardOutcome[];
}

export interface ApiFetchLog {
  id: number;
  ticker: string;
  fetch_type: string;
  adapter_name: string;
  date_from: string | null;
  date_to: string | null;
  bars_saved: number;
  status: string;
  detail: string;
  fetched_at: string;
}
