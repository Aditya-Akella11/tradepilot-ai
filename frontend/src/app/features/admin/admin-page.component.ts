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
  template: `
    <div class="space-y-6">
      <div>
        <h1 class="text-2xl sm:text-3xl font-bold tracking-tight text-white">Admin / Settings</h1>
        <p class="mt-1 text-sm text-slate-400">Review the signup domains configured on this server and the provider fetch logs. Signup domains are read-only here - they are set in the server configuration, not in the database.</p>
      </div>

      @if (!auth.isAdmin()) {
        <div class="rounded-xl border border-amber-500/35 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
          This page is for administrator accounts only. Your account is not an admin.
          An existing account can be promoted directly in the database:
          <code class="mt-1 block font-mono text-xs">UPDATE users SET is_admin = true WHERE email = 'you&#64;example.com';</code>
        </div>
      } @else {
        @if (errorMsg()) {
          <div class="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">{{ errorMsg() }}</div>
        }

        <section class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5">
          <h2 class="text-base font-semibold text-white">Allowed Email Domains (read-only)</h2>
          <p class="mt-1 text-xs leading-relaxed text-slate-400">
            Domains are configured in the server <code class="font-mono text-slate-300">.env</code> file
            (<code class="font-mono text-slate-300">ALLOWED_DOMAINS</code>), never in the database.
            To add, remove, or re-limit a domain, edit <code class="font-mono text-slate-300">ALLOWED_DOMAINS</code>
            in <code class="font-mono text-slate-300">backend/.env</code> and restart the backend.
          </p>

          @if (domains().length === 0) {
            <div class="mt-4 rounded-xl border border-dashed border-slate-800 p-6 text-center text-sm text-amber-300">
              No signup domains are configured - signup is closed. Set ALLOWED_DOMAINS in backend/.env and restart the backend.
            </div>
          } @else {
            <div class="mt-4 overflow-x-auto">
              <table class="w-full min-w-[560px] text-left text-sm">
                <thead><tr class="border-b border-slate-800 text-xs text-slate-400">
                  <th class="py-2 pr-3">Domain</th><th class="py-2 pr-3">Used</th><th class="py-2 pr-3">Max Accounts</th>
                  <th class="py-2">Remaining</th>
                </tr></thead>
                <tbody>
                  @for (d of domains(); track d.domain) {
                    <tr class="border-b border-slate-800/60">
                      <td class="py-3 pr-3 font-mono text-blue-300">&#64;{{ d.domain }}</td>
                      <td class="py-3 pr-3 text-slate-200 tabular-nums">{{ d.used_accounts }}</td>
                      <td class="py-3 pr-3 text-slate-200 tabular-nums">{{ d.max_accounts }}</td>
                      <td class="py-3 tabular-nums" [class]="d.remaining_spots === 0 ? 'text-rose-400' : 'text-emerald-400'">{{ d.remaining_spots }}</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          }
          <p class="mt-2 text-[11px] text-slate-500">Lowering a limit below the current usage blocks new signups for that domain but never deletes existing accounts.</p>
        </section>

        <section class="rounded-2xl border border-slate-800/90 bg-[#0d1526] p-5">
          <h2 class="text-base font-semibold text-white">Provider Fetch Logs</h2>
          <p class="text-xs text-slate-400">Every live fetch that saved daily bars to PostgreSQL is recorded here (latest 100).</p>
          @if (logs().length === 0) {
            <div class="mt-3 rounded-xl border border-dashed border-slate-800 p-6 text-center text-sm text-slate-400">No fetches logged yet.</div>
          } @else {
            <div class="mt-3 overflow-x-auto">
              <table class="w-full min-w-[720px] text-left text-sm">
                <thead><tr class="border-b border-slate-800 text-xs text-slate-400">
                  <th class="py-2 pr-3">When</th><th class="py-2 pr-3">Ticker</th><th class="py-2 pr-3">Provider</th>
                  <th class="py-2 pr-3">Range</th><th class="py-2 pr-3">Bars Saved</th><th class="py-2">Status</th>
                </tr></thead>
                <tbody>
                  @for (log of logs(); track log.id) {
                    <tr class="border-b border-slate-800/60 text-xs">
                      <td class="py-2.5 pr-3 text-slate-300">{{ log.fetched_at }}</td>
                      <td class="py-2.5 pr-3 font-mono font-semibold text-white">{{ log.ticker }}</td>
                      <td class="py-2.5 pr-3 text-slate-300">{{ log.adapter_name }}</td>
                      <td class="py-2.5 pr-3 text-slate-300 tabular-nums">{{ log.date_from }} → {{ log.date_to }}</td>
                      <td class="py-2.5 pr-3 text-slate-300 tabular-nums">{{ log.bars_saved }}</td>
                      <td class="py-2.5 text-slate-300">{{ log.status }}</td>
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
