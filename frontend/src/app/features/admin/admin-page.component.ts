import { CommonModule } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import { ApiFetchLog, DomainAvailability } from '../../core/models/api.models';
import { AuthService } from '../../core/services/auth.service';
import { MarketService } from '../../core/services/market.service';

@Component({
  selector: 'app-admin-page',
  standalone: true,
  imports: [CommonModule, MatIconModule],
  templateUrl: './admin-page.component.html',
})
export class AdminPageComponent implements OnInit {
  readonly auth = inject(AuthService);
  private readonly market = inject(MarketService);

  readonly domains = signal<DomainAvailability[]>([]);
  readonly logs = signal<ApiFetchLog[]>([]);
  readonly errorMsg = signal<string | null>(null);

  async ngOnInit(): Promise<void> {
    if (!this.auth.isAdmin()) return;
    await this.refresh();
  }

  async refresh(): Promise<void> {
    try {
      const [domains, logs] = await Promise.all([
        this.market.adminGetDomains(),
        this.market.adminGetFetchLogs(),
      ]);
      this.domains.set(domains);
      this.logs.set(logs);
    } catch {
      this.errorMsg.set('Admin data could not be loaded.');
    }
  }
}
