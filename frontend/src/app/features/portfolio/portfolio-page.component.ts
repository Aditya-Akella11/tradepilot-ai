import { CommonModule } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatIconModule } from '@angular/material/icon';
import { Router } from '@angular/router';
import { PortfolioHolding } from '../../core/models/api.models';
import { MarketService } from '../../core/services/market.service';

@Component({
  selector: 'app-portfolio-page',
  standalone: true,
  imports: [CommonModule, FormsModule, MatIconModule],
  template: `
    <div class="space-y-6">
      <div>
        <h1 class="text-2xl sm:text-3xl font-bold tracking-tight text-white">My Portfolio</h1>
        <p class="mt-1 text-sm text-slate-400">
          Your holdings are private to your account. Current prices use the latest available daily data.
        </p>
      </div>

      @if (errorMsg()) {
        <div class="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">{{ errorMsg() }}</div>
      }

      @if (loading()) {
        <div class="rounded-2xl border border-slate-800 bg-[#0d1526] p-12 text-center text-sm text-slate-400">Loading your portfolio...</div>
      } @else if (portfolio()) {
        <div class="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <div class="rounded-2xl border border-slate-800 bg-[#0d1526] p-4"><div class="text-xs text-slate-400">Portfolio Value</div><div class="mt-1 text-2xl font-bold text-white tabular-nums">\${{ portfolio()!.total_value | number:'1.2-2' }}</div></div>
          <div class="rounded-2xl border border-slate-800 bg-[#0d1526] p-4"><div class="text-xs text-slate-400">Total Cost (Cost Basis)</div><div class="mt-1 text-2xl font-bold text-white tabular-nums">\${{ portfolio()!.total_cost | number:'1.2-2' }}</div></div>
          <div class="rounded-2xl border border-slate-800 bg-[#0d1526] p-4" [ngClass]="portfolio()!.total_profit_loss >= 0 ? 'border-emerald-500/50 bg-emerald-500/5 shadow-[0_0_24px_rgba(16,185,129,0.12)]' : 'border-rose-500/50 bg-rose-500/5 shadow-[0_0_24px_rgba(244,63,94,0.12)]'"><div class="text-xs text-slate-400">Total Gain / Loss</div><div class="mt-1 text-2xl font-bold tabular-nums" [class]="portfolio()!.total_profit_loss >= 0 ? 'text-emerald-400' : 'text-rose-400'">{{ portfolio()!.total_profit_loss >= 0 ? '▲ +' : '▼ -' }}\${{ Math.abs(portfolio()!.total_profit_loss) | number:'1.2-2' }} ({{ portfolio()!.total_profit_loss_percent >= 0 ? '▲ +' : '▼ ' }}{{ portfolio()!.total_profit_loss_percent | number:'1.2-2' }}%)</div></div>
          <div class="rounded-2xl border border-slate-800 bg-[#0d1526] p-4"><div class="text-xs text-slate-400">Day Change</div><div class="mt-1 text-2xl font-bold tabular-nums" [class]="portfolio()!.day_change >= 0 ? 'text-emerald-400' : 'text-rose-400'">{{ portfolio()!.day_change >= 0 ? '▲ +' : '▼ -' }}\${{ Math.abs(portfolio()!.day_change) | number:'1.2-2' }}</div></div>
        </div>

        <section class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5">
          <h2 class="text-base font-semibold text-white">Add a holding</h2>
          <form (ngSubmit)="addHolding()" class="mt-3 grid grid-cols-2 gap-3 lg:grid-cols-5">
            <input type="text" [(ngModel)]="form.ticker" name="ticker" required placeholder="Ticker (AAPL)"
              class="rounded-xl border border-slate-700 bg-[#091020] px-3 py-2 text-sm uppercase text-white placeholder:normal-case placeholder:text-slate-500 focus:border-blue-500 focus:outline-none" />
            <input type="text" [(ngModel)]="form.company_name" name="company_name" placeholder="Company name (optional)"
              class="rounded-xl border border-slate-700 bg-[#091020] px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-blue-500 focus:outline-none" />
            <input type="number" [(ngModel)]="form.shares" name="shares" required min="0" step="any" placeholder="Number of shares"
              class="rounded-xl border border-slate-700 bg-[#091020] px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-blue-500 focus:outline-none" />
            <input type="number" [(ngModel)]="form.purchase_price" name="purchase_price" required min="0" step="any" placeholder="Purchase price per share"
              class="rounded-xl border border-slate-700 bg-[#091020] px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-blue-500 focus:outline-none" />
            <button type="submit" class="rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 cursor-pointer">Add holding</button>
            <input type="text" [(ngModel)]="form.notes" name="notes" placeholder="Notes (optional)"
              class="col-span-2 rounded-xl border border-slate-700 bg-[#091020] px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-blue-500 focus:outline-none lg:col-span-5" />
          </form>
          <p class="mt-2 text-[11px] text-slate-500">A ticker that has never been opened is validated against the live providers when it is priced; an unknown symbol is priced at your purchase price until it is onboarded from Stock Analysis.</p>
        </section>

        <section class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5">
          <h2 class="text-base font-semibold text-white">Holdings ({{ portfolio()!.holdings_count }})</h2>
          @if (portfolio()!.holdings.length === 0) {
            <div class="mt-4 rounded-xl border border-dashed border-slate-800 p-8 text-center text-sm text-slate-400">
              No holdings yet. Add your first stock with the form above.
            </div>
          } @else {
            <div class="mt-3 overflow-x-auto">
              <table class="w-full min-w-[980px] text-left text-sm">
                <thead><tr class="border-b border-slate-800 text-xs text-slate-400">
                  <th class="py-2 pr-3">Ticker</th><th class="py-2 pr-3">Shares</th><th class="py-2 pr-3">Purchase Price</th>
                  <th class="py-2 pr-3">Current Price</th><th class="py-2 pr-3">Cost Basis</th><th class="py-2 pr-3">Market Value</th><th class="py-2 pr-3">Gain / Loss</th><th class="py-2 pr-3">Day Change</th><th class="py-2">Actions</th>
                </tr></thead>
                <tbody>
                  @for (h of portfolio()!.holdings; track h.id) {
                    <tr class="border-b border-slate-800/60 align-top">
                      <td class="py-3 pr-3">
                        <button type="button" (click)="openAnalysis(h.ticker)" class="font-mono font-bold text-blue-300 hover:text-blue-200 cursor-pointer">{{ h.ticker }}</button>
                        <div class="text-xs text-slate-400">{{ h.company_name }}</div>
                        @if (h.five_day_change_percent !== null && h.five_day_change_percent <= -8) {
                          <span class="mt-1 inline-flex items-center rounded-full border border-rose-500/40 bg-rose-500/10 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-rose-300">▼ Falling: {{ h.five_day_change_percent | number:'1.2-2' }}% in 5 days</span>
                        }
                        @if (h.notes) { <div class="text-[11px] text-slate-500">{{ h.notes }}</div> }
                        @if (!h.has_market_quote) { <div class="text-[11px] text-amber-300">No stored market price yet - valued at purchase price</div> }
                      </td>
                      @if (editingId() === h.id) {
                        <td class="py-3 pr-3"><input type="number" [(ngModel)]="editForm.shares" [name]="'es' + h.id" step="any" class="w-24 rounded-lg border border-slate-700 bg-[#091020] px-2 py-1 text-sm text-white" /></td>
                        <td class="py-3 pr-3"><input type="number" [(ngModel)]="editForm.purchase_price" [name]="'ep' + h.id" step="any" class="w-28 rounded-lg border border-slate-700 bg-[#091020] px-2 py-1 text-sm text-white" /></td>
                        <td class="py-3 pr-3 text-slate-300 tabular-nums">\${{ h.current_price | number:'1.2-2' }}</td>
                        <td class="py-3 pr-3 text-slate-300 tabular-nums">\${{ h.cost_basis | number:'1.2-2' }}</td>
                        <td class="py-3 pr-3 text-slate-300 tabular-nums">\${{ h.market_value | number:'1.2-2' }}</td>
                        <td class="py-3 pr-3"><input type="text" [(ngModel)]="editForm.notes" [name]="'en' + h.id" placeholder="Notes" class="w-36 rounded-lg border border-slate-700 bg-[#091020] px-2 py-1 text-sm text-white" /></td>
                        <td class="py-3 whitespace-nowrap">
                          <button type="button" (click)="saveEdit(h)" class="rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white cursor-pointer">Save</button>
                          <button type="button" (click)="editingId.set(null)" class="ml-1.5 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-300 cursor-pointer">Cancel</button>
                        </td>
                      } @else {
                        <td class="py-3 pr-3 text-slate-200 tabular-nums">{{ h.shares }}</td>
                        <td class="py-3 pr-3 text-slate-200 tabular-nums">\${{ h.purchase_price | number:'1.2-2' }}</td>
                        <td class="py-3 pr-3 text-slate-200 tabular-nums">\${{ h.current_price | number:'1.2-2' }}</td>
                        <td class="py-3 pr-3 text-slate-200 tabular-nums">\${{ h.cost_basis | number:'1.2-2' }}</td>
                        <td class="py-3 pr-3 font-semibold text-white tabular-nums">\${{ h.market_value | number:'1.2-2' }}</td>
                        <td class="py-3 pr-3 font-semibold tabular-nums" [class]="h.profit_loss >= 0 ? 'text-emerald-400' : 'text-rose-400'">{{ h.profit_loss >= 0 ? '▲ +' : '▼ -' }}\${{ Math.abs(h.profit_loss) | number:'1.2-2' }} ({{ h.profit_loss_percent >= 0 ? '▲ +' : '▼ ' }}{{ h.profit_loss_percent | number:'1.2-2' }}%)</td>
                        <td class="py-3 pr-3 tabular-nums" [class]="h.day_change_value >= 0 ? 'text-emerald-400' : 'text-rose-400'">{{ h.day_change_value >= 0 ? '▲ +' : '▼ -' }}\${{ Math.abs(h.day_change_value) | number:'1.2-2' }}</td>
                        <td class="py-3 whitespace-nowrap">
                          <button type="button" (click)="startEdit(h)" class="rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:border-blue-500/50 cursor-pointer">Edit</button>
                          <button type="button" (click)="remove(h)" class="ml-1.5 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:border-rose-500/50 hover:text-rose-300 cursor-pointer">Delete</button>
                        </td>
                      }
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          }
        </section>
      }
    </div>
  `,
})
export class PortfolioPageComponent implements OnInit {
  private readonly market = inject(MarketService);
  private readonly router = inject(Router);
  readonly Math = Math;

  readonly portfolio = this.market.portfolio;
  readonly loading = signal(true);
  readonly errorMsg = signal<string | null>(null);
  readonly editingId = signal<number | null>(null);

  form: {
    ticker: string;
    company_name: string;
    shares: number | null;
    purchase_price: number | null;
    notes: string;
  } = {
    ticker: '',
    company_name: '',
    shares: null,
    purchase_price: null,
    notes: '',
  };
  editForm = { shares: 0, purchase_price: 0, notes: '' };

  async ngOnInit(): Promise<void> {
    try {
      await this.market.loadPortfolio();
    } catch {
      this.errorMsg.set('Your portfolio could not be loaded. Please try again.');
    } finally {
      this.loading.set(false);
    }
  }

  async addHolding(): Promise<void> {
    this.errorMsg.set(null);
    const shares = this.form.shares;
    const purchasePrice = this.form.purchase_price;
    if (
      shares === null ||
      purchasePrice === null ||
      !Number.isFinite(shares) ||
      !Number.isFinite(purchasePrice)
    ) {
      this.errorMsg.set('Enter the number of shares and purchase price.');
      return;
    }

    try {
      await this.market.addHolding({
        ticker: this.form.ticker.trim().toUpperCase(),
        company_name: this.form.company_name.trim() || undefined,
        shares,
        purchase_price: purchasePrice,
        notes: this.form.notes.trim() || undefined,
      });
      this.form = {
        ticker: '',
        company_name: '',
        shares: null,
        purchase_price: null,
        notes: '',
      };
    } catch {
      this.errorMsg.set('That holding could not be added. Check the ticker, quantity, and purchase price.');
    }
  }

  startEdit(h: PortfolioHolding): void {
    this.editingId.set(h.id);
    this.editForm = { shares: h.shares, purchase_price: h.purchase_price, notes: h.notes ?? '' };
  }

  async saveEdit(h: PortfolioHolding): Promise<void> {
    await this.market.updateHolding(h.id, {
      shares: Number(this.editForm.shares),
      purchase_price: Number(this.editForm.purchase_price),
      notes: this.editForm.notes,
    });
    this.editingId.set(null);
  }

  async remove(h: PortfolioHolding): Promise<void> {
    await this.market.deleteHolding(h.id);
  }

  openAnalysis(ticker: string): void {
    this.market.selectedTicker.set(ticker);
    this.router.navigate(['/analysis', ticker]);
  }
}
