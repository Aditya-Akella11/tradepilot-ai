import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { DomainAvailability, User } from '../models/api.models';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);

  private readonly _user = signal<User | null>(null);
  private readonly _initialized = signal(false);
  private readonly _domains = signal<DomainAvailability[]>([]);
  private readonly _domainsLoaded = signal(false);

  readonly currentUser = this._user.asReadonly();
  readonly isAuthenticated = computed(() => this._user() !== null);
  readonly isAdmin = computed(() => this._user()?.is_admin ?? false);
  readonly initialized = this._initialized.asReadonly();
  readonly signupDomains = this._domains.asReadonly();
  readonly signupDomainsLoaded = this._domainsLoaded.asReadonly();

  async ensureSessionLoaded(): Promise<User | null> {
    if (this._initialized()) {
      return this._user();
    }
    try {
      const user = await firstValueFrom(this.http.get<User>('/api/auth/me'));
      this._user.set(user);
      return user;
    } catch {
      this._user.set(null);
      return null;
    } finally {
      this._initialized.set(true);
    }
  }

  async refreshSignupDomains(): Promise<DomainAvailability[]> {
    const list = await firstValueFrom(
      this.http.get<DomainAvailability[]>('/api/auth/domains')
    );
    this._domains.set(list);
    this._domainsLoaded.set(true);
    return list;
  }

  async login(email: string, password: string): Promise<User> {
    const user = await firstValueFrom(
      this.http.post<User>('/api/auth/login', { email, password })
    );
    this._user.set(user);
    this._initialized.set(true);
    return user;
  }

  async signup(email: string, password: string): Promise<User> {
    const user = await firstValueFrom(
      this.http.post<User>('/api/auth/signup', { email, password })
    );
    this._user.set(user);
    this._initialized.set(true);
    return user;
  }

  async logout(): Promise<void> {
    try {
      await firstValueFrom(this.http.post('/api/auth/logout', {}));
    } finally {
      this._user.set(null);
    }
  }

  clearLocalUser(): void {
    this._user.set(null);
  }
}
