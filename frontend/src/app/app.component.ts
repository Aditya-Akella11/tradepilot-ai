import { CommonModule } from '@angular/common';
import { Component, inject } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from './core/services/auth.service';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, RouterOutlet, RouterLink, RouterLinkActive, MatIconModule],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css',
})
export class AppComponent {
  readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  readonly navItems = [
    { path: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
    { path: '/analysis', label: 'Stock Analysis', icon: 'show_chart' },
    { path: '/screener', label: 'Screener', icon: 'filter_list' },
    { path: '/assistant', label: 'AI Assistant', icon: 'smart_toy' },
    { path: '/portfolio', label: 'My Portfolio', icon: 'account_balance_wallet' },
    { path: '/news', label: 'Market News', icon: 'newspaper' },
  ];

  async signOut(): Promise<void> {
    await this.auth.logout();
    await this.router.navigate(['/login']);
  }
}
