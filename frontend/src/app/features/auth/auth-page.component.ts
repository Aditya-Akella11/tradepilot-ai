import { CommonModule } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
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
        <div class="lg:col-span-6 rounded-2xl border border-slate-800/90 bg-gradient-to-br from-[#0d172c] via-[#0b1324] to-[#08101f] p-6 sm:p-8 flex flex-col justify-center space-y-6">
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
                  Personal Stock-Market Assistant
                </div>
              </div>
            </div>

            <h1 class="text-2xl sm:text-3xl font-bold tracking-tight text-white leading-tight">
              Understand the stock market without needing chart jargon.
            </h1>

            <p class="text-sm text-slate-300 leading-relaxed">
              Sign in to view your personalized watchlist, portfolio, and stock analysis.
            </p>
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
                  : 'Create an account with a password of at least 8 characters.'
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
              New to TradePilot AI? Create an account to get started.
            </p>
          </div>
        </div>
      </div>
    </div>
  `,
})
export class AuthPageComponent {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  readonly mode = signal<'login' | 'signup'>('login');
  readonly submitting = signal(false);
  readonly errorMsg = signal<string | null>(null);

  email = '';
  password = '';

  setMode(next: 'login' | 'signup'): void {
    this.mode.set(next);
    this.errorMsg.set(null);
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
    } finally {
      this.submitting.set(false);
    }
  }
}
