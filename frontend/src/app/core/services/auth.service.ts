import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../../environments/environment';
import { User } from '../models/api.models';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);

  private readonly _user = signal<User | null>(null);
  private readonly _initialized = signal(false);

  readonly currentUser = this._user.asReadonly();
  readonly isAuthenticated = computed(() => this._user() !== null);
  readonly isAdmin = computed(() => this._user()?.is_admin ?? false);
  readonly initialized = this._initialized.asReadonly();

  async ensureSessionLoaded(): Promise<User | null> {
    if (this._initialized()) {
      return this._user();
    }
    try {
      const user = await firstValueFrom(
        this.http.get<User>(`${environment.apiUrl}/api/auth/me`)
      );
      this._user.set(user);
      return user;
    } catch {
      this._user.set(null);
      return null;
    } finally {
      this._initialized.set(true);
    }
  }

  async login(email: string, password: string): Promise<User> {
    const user = await firstValueFrom(
      this.http.post<User>(`${environment.apiUrl}/api/auth/login`, { email, password })
    );
    this._user.set(user);
    this._initialized.set(true);
    return user;
  }

  async signup(email: string, password: string): Promise<User> {
    const user = await firstValueFrom(
      this.http.post<User>(`${environment.apiUrl}/api/auth/signup`, { email, password })
    );
    this._user.set(user);
    this._initialized.set(true);
    return user;
  }

  async logout(): Promise<void> {
    try {
      await firstValueFrom(
        this.http.post(`${environment.apiUrl}/api/auth/logout`, {})
      );
    } finally {
      this._user.set(null);
    }
  }

  clearLocalUser(): void {
    this._user.set(null);
  }
}
