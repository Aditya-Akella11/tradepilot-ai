import { CommonModule } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatIconModule } from '@angular/material/icon';
import { Router } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';

@Component({
  selector: 'app-auth-page',
  standalone: true,
  imports: [CommonModule, FormsModule, MatIconModule],
  template: `
    <div class="min-h-screen bg-[#070d1a] text-slate-100 flex items-center justify-center p-4 sm:p-6">
      <div class="w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        <!-- Left Brand & Educational Intro -->
        <div class="lg:col-span-6 rounded-2xl border border-slate-800/90 bg-gradient-to-br from-[#0d172c] via-[#0b1324] to-[#08101f] p-6 sm:p-8 flex flex-col justify-between space-y-6">
          <div class="space-y-5">
            <div class="flex items-center gap-3">
              <div class="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-emerald-500 shadow-lg shadow-blue-950/60">
                <mat-icon class="text-white">explore</mat-icon>
              </div>
              <div>
                <div class="text-xl font-bold tracking-tight text-white">
                  TradePilot AI
                </div>
                <div class="text-xs text-slate-400">
                  Personal Trading Assistant · Beginner Edition
                </div>
              </div>
            </div>

            <div class="inline-flex items-center gap-2 rounded-full border border-amber-500/35 bg-amber-500/10 px-3 py-1 text-xs font-semibold text-amber-300">
              <mat-icon class="!text-sm !w-4 !h-4">verified_user</mat-icon>
              Live Provider Data · Reference Date: Dec 1, 2026
            </div>

            <h1 class="text-2xl sm:text-3xl font-bold tracking-tight text-white leading-tight">
              Understand the stock market without needing chart jargon.
            </h1>

            <p class="text-sm text-slate-300 leading-relaxed">
              Sign in to your private TradePilot AI account. Your watchlist, portfolio, and AI stock breakdowns are saved strictly to your personal PostgreSQL account.
            </p>

            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
              <div class="rounded-xl border border-slate-800/80 bg-[#091020] p-3.5">
                <div class="text-xs font-semibold text-emerald-400 mb-1">
                  Database-First History
                </div>
                <p class="text-[11px] text-slate-400 leading-relaxed">
                  Daily bars through Nov 30, 2026 are stored in PostgreSQL; missing completed days fetch once from the live providers and save automatically.
                </p>
              </div>
              <div class="rounded-xl border border-slate-800/80 bg-[#091020] p-3.5">
                <div class="text-xs font-semibold text-blue-400 mb-1">
                  Education Only - No Trading
                </div>
                <p class="text-[11px] text-slate-400 leading-relaxed">
                  Prices and signals come from live market-data providers. There is no brokerage connection and this app never places trades.
                </p>
              </div>
            </div>
          </div>

          <!-- Allowlisted Domains Availability -->
          <div class="rounded-xl border border-slate-800/90 bg-[#091020] p-4 space-y-2.5">
            <div class="flex items-center justify-between">
              <span class="text-xs font-semibold text-slate-200">
                Allowed Signup Email Domains
              </span>
              <button
                type="button"
                (click)="refreshDomains()"
                class="text-[11px] font-medium text-blue-400 hover:text-blue-300 cursor-pointer"
              >
                Refresh spots
              </button>
            </div>

            @if (domains().length === 0) {
              @if (domainsLoaded()) {
                <p class="text-xs text-amber-300">
                  Signup is currently closed on this server - no signup
                  domains are configured. Existing accounts can still sign in.
                </p>
              } @else {
                <p class="text-xs text-slate-400">
                  Loading domain availability...
                </p>
              }
            } @else {
              <div class="space-y-1.5">
                @for (d of domains(); track d.domain) {
                  <button
                    type="button"
                    (click)="prefillDomain(d.domain)"
                    class="w-full flex items-center justify-between rounded-lg border border-slate-800 bg-[#0d1526] px-3 py-2 text-left text-xs hover:border-blue-500/40 transition cursor-pointer"
                  >
                    <span class="font-mono font-semibold text-blue-300">
                      &#64;{{ d.domain }}
                    </span>
                    <span
                      class="tabular-nums font-medium"
                      [class]="
                        d.remaining_spots === 0
                          ? 'text-rose-400'
                          : 'text-emerald-400'
                      "
                    >
                      {{ d.domain }} — {{ d.used_accounts }} of {{ d.max_accounts }} spots used
                    </span>
                  </button>
                }
              </div>
            }
          </div>
        </div>

        <!-- Right Login / Signup Card -->
        <div class="lg:col-span-6 rounded-2xl border border-slate-800/90 bg-[#0d1526] p-6 sm:p-8 flex flex-col justify-center space-y-6">
          <!-- Mode Tabs -->
          <div class="grid grid-cols-2 rounded-xl border border-slate-800 bg-[#091020] p-1">
            <button
              type="button"
              (click)="setMode('login')"
              class="rounded-lg py-2.5 text-sm font-semibold transition cursor-pointer"
              [class]="
                mode() === 'login'
                  ? 'bg-blue-600 text-white shadow'
                  : 'text-slate-400 hover:text-slate-200'
              "
            >
              Sign In
            </button>
            <button
              type="button"
              (click)="setMode('signup')"
              class="rounded-lg py-2.5 text-sm font-semibold transition cursor-pointer"
              [class]="
                mode() === 'signup'
                  ? 'bg-blue-600 text-white shadow'
                  : 'text-slate-400 hover:text-slate-200'
              "
            >
              Create Account
            </button>
          </div>

          <div>
            <h2 class="text-xl font-bold text-white">
              {{ mode() === 'login' ? 'Welcome back' : 'Create your TradePilot account' }}
            </h2>
            <p class="mt-1 text-xs text-slate-400">
              {{
                mode() === 'login'
                  ? 'Enter your email and password to access your personal dashboard.'
                  : 'Sign up using an allowlisted email domain (minimum 8-character password).'
              }}
            </p>
          </div>

          <form (ngSubmit)="submit()" class="space-y-4">
            <div>
              <label
                for="auth-email"
                class="block text-xs font-medium text-slate-300 mb-1.5"
              >
                Email Address
              </label>
              <input
                id="auth-email"
                name="email"
                type="email"
                required
                [(ngModel)]="email"
                placeholder="you@example.com"
                class="w-full rounded-xl border border-slate-700 bg-[#091020] px-4 py-2.5 text-sm text-white placeholder:text-slate-500 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
            </div>

            <div>
              <label
                for="auth-password"
                class="block text-xs font-medium text-slate-300 mb-1.5"
              >
                Password
              </label>
              <input
                id="auth-password"
                name="password"
                type="password"
                required
                minlength="8"
                [(ngModel)]="password"
                placeholder="At least 8 characters"
                class="w-full rounded-xl border border-slate-700 bg-[#091020] px-4 py-2.5 text-sm text-white placeholder:text-slate-500 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
            </div>

            @if (errorMsg()) {
              <div
                role="alert"
                class="rounded-xl border border-rose-500/40 bg-rose-500/12 px-4 py-3 text-xs font-medium text-rose-300"
              >
                {{ errorMsg() }}
              </div>
            }

            <button
              type="submit"
              [disabled]="submitting()"
              class="w-full rounded-xl bg-blue-600 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-950/50 hover:bg-blue-500 disabled:opacity-50 transition cursor-pointer"
            >
              {{
                submitting()
                  ? 'Please wait...'
                  : mode() === 'login'
                  ? 'Sign In to Dashboard'
                  : 'Create Account'
              }}
            </button>
          </form>

          <div class="border-t border-slate-800/80 pt-4">
            <p class="text-[11px] leading-relaxed text-slate-400">
              New here? Create an account with an email address on one of the allowed domains listed on the left.
              Each domain has a limited number of spots, shown next to it.
            </p>
          </div>
        </div>
      </div>
    </div>
  `,
})
export class AuthPageComponent implements OnInit {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  readonly mode = signal<'login' | 'signup'>('login');
  readonly submitting = signal(false);
  readonly errorMsg = signal<string | null>(null);
  readonly domains = this.auth.signupDomains;
  readonly domainsLoaded = this.auth.signupDomainsLoaded;

  email = '';
  password = '';

  ngOnInit(): void {
    this.refreshDomains();
  }

  async refreshDomains(): Promise<void> {
    try {
      await this.auth.refreshSignupDomains();
    } catch {
      // ignore if backend unavailable briefly
    }
  }

  setMode(next: 'login' | 'signup'): void {
    this.mode.set(next);
    this.errorMsg.set(null);
  }

  prefillDomain(domain: string): void {
    this.setMode('signup');
    const prefix = this.email.includes('@')
      ? this.email.split('@')[0] || 'learner'
      : 'learner';
    this.email = `${prefix}@${domain}`;
  }

  async submit(): Promise<void> {
    this.errorMsg.set(null);
    if (!this.email.trim() || this.password.length < 8) {
      this.errorMsg.set(
        'Please enter a valid email and a password of at least 8 characters.'
      );
      return;
    }

    this.submitting.set(true);
    try {
      if (this.mode() === 'login') {
        await this.auth.login(this.email.trim(), this.password);
      } else {
        await this.auth.signup(this.email.trim(), this.password);
      }
      await this.router.navigate(['/dashboard']);
    } catch (err) {
      if (err instanceof HttpErrorResponse) {
        const detail = err.error?.detail;
        if (typeof detail === 'string') {
          this.errorMsg.set(detail);
        } else {
          this.errorMsg.set('Authentication failed. Please check your details.');
        }
      } else {
        this.errorMsg.set('Unable to reach server. Please try again.');
      }
      await this.refreshDomains();
    } finally {
      this.submitting.set(false);
    }
  }
}
