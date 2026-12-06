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
  templateUrl: './portfolio-page.component.html',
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
