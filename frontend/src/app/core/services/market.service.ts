import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  ApiFetchLog,
  AdminUser,
  AssistantAskResponse,
  IntradayResponse,
  DomainAvailability,
  MarketNewsBundle,
  MarketOverview,
  PortfolioSummary,
  PriceStance,
  ScreenerResponse,
  SimulatorResult,
  StockCatalogEntry,
  StockDetail,
  StockSummary,
  WatchlistItem,
  FundamentalsListResponse,
  FundamentalsDetail,
} from '../models/api.models';

export const MAX_WATCHLIST = 10;
export const WATCHLIST_FULL_MESSAGE =
  'Watchlist is full - you can watch at most 10 stocks. Remove one to add another.';
const STOCK_RESPONSE_CACHE_TTL_MS = 3 * 60 * 1000;

@Injectable({ providedIn: 'root' })
export class MarketService {
  private readonly http = inject(HttpClient);

  private stockCatalogCache: {
    data: StockSummary[];
    expiresAt: number;
  } | null = null;
  private stockCatalogRequest: Promise<StockSummary[]> | null = null;
  private tickerCatalogCache: {
    data: StockCatalogEntry[];
    expiresAt: number;
  } | null = null;
  private tickerCatalogRequest: Promise<StockCatalogEntry[]> | null = null;
  private readonly stockDetailCache = new Map<
    string,
    { data: StockDetail; expiresAt: number }
  >();
  private readonly stockDetailRequests = new Map<string, Promise<StockDetail>>();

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

  async loadTickerCatalog(): Promise<StockCatalogEntry[]> {
    if (this.tickerCatalogCache && this.tickerCatalogCache.expiresAt > Date.now()) {
      return this.tickerCatalogCache.data;
    }
    if (this.tickerCatalogRequest) return this.tickerCatalogRequest;
    const request = firstValueFrom(
      this.http.get<StockCatalogEntry[]>(`${environment.apiUrl}/api/market/tickers`)
    )
      .then((data) => {
        this.tickerCatalogCache = {
          data,
          expiresAt: Date.now() + STOCK_RESPONSE_CACHE_TTL_MS,
        };
        return data;
      })
      .finally(() => {
        this.tickerCatalogRequest = null;
      });
    this.tickerCatalogRequest = request;
    return request;
  }

  async searchStocks(query = ''): Promise<StockSummary[]> {
    const normalizedQuery = query.trim();
    if (!normalizedQuery) {
      if (this.stockCatalogCache && this.stockCatalogCache.expiresAt > Date.now()) {
        return this.stockCatalogCache.data;
      }
      if (this.stockCatalogRequest) {
        return this.stockCatalogRequest;
      }
      const request = firstValueFrom(
        this.http.get<StockSummary[]>(`${environment.apiUrl}/api/market/stocks`)
      )
        .then((data) => {
          this.stockCatalogCache = {
            data,
            expiresAt: Date.now() + STOCK_RESPONSE_CACHE_TTL_MS,
          };
          return data;
        })
        .finally(() => {
          this.stockCatalogRequest = null;
        });
      this.stockCatalogRequest = request;
      return request;
    }

    return firstValueFrom(
      this.http.get<StockSummary[]>(`${environment.apiUrl}/api/market/stocks`, {
        params: { q: normalizedQuery },
      })
    );
  }

  async loadScreener(params: Record<string, string>): Promise<ScreenerResponse> {
    return firstValueFrom(
      this.http.get<ScreenerResponse>(`${environment.apiUrl}/api/market/screener`, {
        params,
      })
    );
  }

  async loadFundamentals(params: Record<string, string>): Promise<FundamentalsListResponse> {
    return firstValueFrom(
      this.http.get<FundamentalsListResponse>(
        `${environment.apiUrl}/api/market/fundamentals`,
        { params },
      ),
    );
  }

  async loadFundamentalsDetail(ticker: string): Promise<FundamentalsDetail> {
    return firstValueFrom(
      this.http.get<FundamentalsDetail>(
        `${environment.apiUrl}/api/market/fundamentals/${encodeURIComponent(ticker.toUpperCase())}`,
      ),
    );
  }

  async getStockDetail(ticker: string): Promise<StockDetail> {
    const clean = ticker.trim().toUpperCase();
    const cached = this.stockDetailCache.get(clean);
    if (cached && cached.expiresAt > Date.now()) {
      this.selectedTicker.set(cached.data.ticker);
      return cached.data;
    }
    if (cached) {
      this.stockDetailCache.delete(clean);
    }
    const inFlight = this.stockDetailRequests.get(clean);
    if (inFlight) {
      return inFlight;
    }

    const request = firstValueFrom(
      this.http.get<StockDetail>(`${environment.apiUrl}/api/market/stocks/${encodeURIComponent(clean)}`)
    )
      .then((detail) => {
        this.selectedTicker.set(detail.ticker);
        this.stockDetailCache.set(clean, {
          data: detail,
          expiresAt: Date.now() + STOCK_RESPONSE_CACHE_TTL_MS,
        });
        if (this.stockCatalogCache) {
          const index = this.stockCatalogCache.data.findIndex(
            (stock) => stock.ticker === clean
          );
          const data = [...this.stockCatalogCache.data];
          if (index >= 0) {
            data[index] = detail;
          } else {
            data.push(detail);
          }
          this.stockCatalogCache = {
            data,
            expiresAt: Date.now() + STOCK_RESPONSE_CACHE_TTL_MS,
          };
        }
        return detail;
      })
      .finally(() => {
        this.stockDetailRequests.delete(clean);
      });
    this.stockDetailRequests.set(clean, request);
    return request;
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

  async getPriceStance(
    ticker: string,
    price: number,
    mode: 'bought' | 'considering' = 'bought',
  ): Promise<PriceStance> {
    return firstValueFrom(
      this.http.get<PriceStance>(`${environment.apiUrl}/api/market/price-stance`, {
        params: {
          ticker: ticker.trim().toUpperCase(),
          price: String(price),
          mode,
        },
      })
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

  async addToWatchlist(ticker: string, buyPrice?: number): Promise<void> {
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
          ...(buyPrice === undefined ? {} : { buy_price: buyPrice }),
        })
      );
    } catch (err: unknown) {
      const detail = (err as { error?: { detail?: string } })?.error?.detail;
      this.watchlistError.set(detail ?? 'Could not add that ticker to your watchlist.');
      return;
    }
    await this.loadWatchlist();
  }

  async updateWatchlistBuyPrice(
    ticker: string,
    buyPrice: number | null
  ): Promise<boolean> {
    this.watchlistError.set(null);
    try {
      const updated = await firstValueFrom(
        this.http.patch<WatchlistItem>(
          `${environment.apiUrl}/api/watchlist/${encodeURIComponent(ticker.toUpperCase())}`,
          { buy_price: buyPrice }
        )
      );
      this.watchlist.update((items) =>
        items.map((item) => item.ticker === updated.ticker ? updated : item)
      );
      return true;
    } catch (err: unknown) {
      const detail = (err as { error?: { detail?: string } })?.error?.detail;
      this.watchlistError.set(detail ?? 'Could not update that buy price.');
      return false;
    }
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

  async adminGetUsers(): Promise<AdminUser[]> {
    return firstValueFrom(
      this.http.get<AdminUser[]>(`${environment.apiUrl}/api/admin/users`)
    );
  }

  async adminGetFetchLogs(): Promise<ApiFetchLog[]> {
    return firstValueFrom(
      this.http.get<ApiFetchLog[]>(`${environment.apiUrl}/api/admin/fetch-logs`)
    );
  }
}
