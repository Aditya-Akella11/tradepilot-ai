import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  ApiFetchLog,
  AssistantAskResponse,
  IntradayResponse,
  DomainAvailability,
  MarketNewsBundle,
  MarketOverview,
  PortfolioSummary,
  SimulatorResult,
  StockDetail,
  StockSummary,
  WatchlistItem,
} from '../models/api.models';

export const MAX_WATCHLIST = 10;
export const WATCHLIST_FULL_MESSAGE =
  'Watchlist is full - you can watch at most 10 stocks. Remove one to add another.';

@Injectable({ providedIn: 'root' })
export class MarketService {
  private readonly http = inject(HttpClient);

  readonly overview = signal<MarketOverview | null>(null);
  readonly portfolio = signal<PortfolioSummary | null>(null);
  readonly watchlist = signal<WatchlistItem[]>([]);
  readonly watchlistError = signal<string | null>(null);
  readonly selectedTicker = signal<string>('AAPL');

  async loadOverview(): Promise<MarketOverview> {
    const data = await firstValueFrom(
      this.http.get<MarketOverview>(`${environment.apiUrl}/api/market/overview`)
    );
    this.overview.set(data);
    return data;
  }

  async searchStocks(query = ''): Promise<StockSummary[]> {
    return firstValueFrom(
      this.http.get<StockSummary[]>(`${environment.apiUrl}/api/market/stocks`, {
        params: query ? { q: query } : {},
      })
    );
  }

  async getStockDetail(ticker: string): Promise<StockDetail> {
    const clean = ticker.trim().toUpperCase();
    const detail = await firstValueFrom(
      this.http.get<StockDetail>(`${environment.apiUrl}/api/market/stocks/${encodeURIComponent(clean)}`)
    );
    this.selectedTicker.set(detail.ticker);
    return detail;
  }

  async askAssistant(ticker: string, question: string): Promise<AssistantAskResponse> {
    return firstValueFrom(
      this.http.post<AssistantAskResponse>(
        `${environment.apiUrl}/api/market/stocks/${encodeURIComponent(ticker.toUpperCase())}/assistant-ask`,
        { question }
      )
    );
  }

  async getIntraday(ticker: string): Promise<IntradayResponse> {
    return firstValueFrom(
      this.http.get<IntradayResponse>(
        `${environment.apiUrl}/api/market/stocks/${encodeURIComponent(ticker.toUpperCase())}/intraday`
      )
    );
  }

  async loadNews(): Promise<MarketNewsBundle> {
    return firstValueFrom(
      this.http.get<MarketNewsBundle>(`${environment.apiUrl}/api/market/news`)
    );
  }

  // ---------- Watchlist (strictly per authenticated user) ----------

  async loadWatchlist(): Promise<WatchlistItem[]> {
    const items = await firstValueFrom(
      this.http.get<WatchlistItem[]>(`${environment.apiUrl}/api/watchlist`)
    );
    this.watchlist.set(items);
    return items;
  }

  async addToWatchlist(ticker: string): Promise<void> {
    this.watchlistError.set(null);
    if (
      this.watchlist().length >= MAX_WATCHLIST &&
      !this.watchlist().some((w) => w.ticker === ticker.toUpperCase())
    ) {
      this.watchlistError.set(WATCHLIST_FULL_MESSAGE);
      return;
    }
    try {
      await firstValueFrom(
        this.http.post<WatchlistItem>(`${environment.apiUrl}/api/watchlist`, {
          ticker: ticker.toUpperCase(),
        })
      );
    } catch (err: unknown) {
      const detail = (err as { error?: { detail?: string } })?.error?.detail;
      this.watchlistError.set(detail ?? 'Could not add that ticker to your watchlist.');
      return;
    }
    await this.loadWatchlist();
  }

  async removeFromWatchlist(ticker: string): Promise<void> {
    this.watchlistError.set(null);
    await firstValueFrom(
      this.http.delete(`${environment.apiUrl}/api/watchlist/${encodeURIComponent(ticker.toUpperCase())}`)
    );
    await this.loadWatchlist();
  }

  // ---------- Portfolio (strictly per authenticated user) ----------

  async loadPortfolio(): Promise<PortfolioSummary> {
    const summary = await firstValueFrom(
      this.http.get<PortfolioSummary>(`${environment.apiUrl}/api/portfolio`)
    );
    this.portfolio.set(summary);
    return summary;
  }

  async addHolding(payload: {
    ticker: string;
    company_name?: string;
    shares: number;
    purchase_price: number;
    notes?: string;
  }): Promise<PortfolioSummary> {
    const summary = await firstValueFrom(
      this.http.post<PortfolioSummary>(`${environment.apiUrl}/api/portfolio`, payload)
    );
    this.portfolio.set(summary);
    return summary;
  }

  async updateHolding(
    id: number,
    payload: { shares: number; purchase_price: number; notes?: string }
  ): Promise<PortfolioSummary> {
    const summary = await firstValueFrom(
      this.http.patch<PortfolioSummary>(`${environment.apiUrl}/api/portfolio/${id}`, payload)
    );
    this.portfolio.set(summary);
    return summary;
  }

  async deleteHolding(id: number): Promise<PortfolioSummary> {
    const summary = await firstValueFrom(
      this.http.delete<PortfolioSummary>(`${environment.apiUrl}/api/portfolio/${id}`)
    );
    this.portfolio.set(summary);
    return summary;
  }

  // ---------- Admin Historical Signal Simulator (admin domain only) ----------

  async simulate(ticker: string, date: string): Promise<SimulatorResult> {
    return firstValueFrom(
      this.http.get<SimulatorResult>(`${environment.apiUrl}/api/simulator/stock`, {
        params: { ticker: ticker.trim().toUpperCase(), date },
      })
    );
  }

  // ---------- Admin / Settings ----------

  async adminGetDomains(): Promise<DomainAvailability[]> {
    return firstValueFrom(
      this.http.get<DomainAvailability[]>(`${environment.apiUrl}/api/admin/domains`)
    );
  }

  async adminGetFetchLogs(): Promise<ApiFetchLog[]> {
    return firstValueFrom(
      this.http.get<ApiFetchLog[]>(`${environment.apiUrl}/api/admin/fetch-logs`)
    );
  }
}
