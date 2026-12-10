import { CommonModule } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatIconModule } from '@angular/material/icon';
import { Router } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { ThemeSelectorComponent } from '../../shared/components/theme-selector.component';

@Component({
  selector: 'app-auth-page',
  standalone: true,
  imports: [CommonModule, FormsModule, MatIconModule, ThemeSelectorComponent],
  templateUrl: './auth-page.component.html',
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
