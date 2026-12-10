import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { AppComponent } from './app.component';
import { User } from './core/models/api.models';
import { AuthService } from './core/services/auth.service';
import { THEME_STORAGE_KEY, ThemeService } from './core/services/theme.service';
import { AuthPageComponent } from './features/auth/auth-page.component';
import { ScreenerPageComponent } from './features/screener/screener-page.component';

@Component({ standalone: true, template: '<p>Page Content</p>' })
class StubPageComponent {}

const SAMPLE_USER: User = {
  id: 1,
  email: 'trader@example.com',
  domain: 'example.com',
  is_admin: true,
  created_at: '2026-01-01T00:00:00Z',
  can_use_simulator: true,
  last_opened_at: null,
  previous_last_opened_at: null,
  rating_changes_since_last_visit: 0,
};

describe('Theme Tokens & Responsive Mobile Layout', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    localStorage.clear();
    await TestBed.configureTestingModule({
      imports: [AppComponent, AuthPageComponent, ScreenerPageComponent],
      providers: [
        provideRouter([
          { path: 'dashboard', component: StubPageComponent },
          { path: 'analysis', component: StubPageComponent },
          { path: 'screener', component: ScreenerPageComponent },
          { path: 'login', component: AuthPageComponent },
        ]),
        provideHttpClient(),
        provideHttpClientTesting(),
      ],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    localStorage.removeItem(THEME_STORAGE_KEY);
    document.documentElement.classList.remove('dark', 'light');
    document.documentElement.removeAttribute('data-theme');
    document.documentElement.style.colorScheme = '';
    httpMock.verify();
  });

  it('applies distinct light and dark CSS token values to root and body', () => {
    const theme = TestBed.inject(ThemeService);

    theme.setPreference('light');
    const lightRootStyles = getComputedStyle(document.documentElement);
    const lightBg = lightRootStyles.getPropertyValue('--tp-bg-app').trim();
    const lightText = lightRootStyles.getPropertyValue('--tp-text-primary').trim();
    expect(lightBg).toBe('#f3f6fb');
    expect(lightText).toBe('#0f172a');

    theme.setPreference('dark');
    const darkRootStyles = getComputedStyle(document.documentElement);
    const darkBg = darkRootStyles.getPropertyValue('--tp-bg-app').trim();
    const darkText = darkRootStyles.getPropertyValue('--tp-text-primary').trim();
    expect(darkBg).toBe('#070d1a');
    expect(darkText).toBe('#f8fafc');
  });

  it('renders AuthPageComponent with theme selector and no horizontal overflow at 360px', () => {
    const host = document.createElement('div');
    host.style.width = '360px';
    host.style.overflowX = 'visible';
    document.body.appendChild(host);

    try {
      const fixture = TestBed.createComponent(AuthPageComponent);
      host.appendChild(fixture.nativeElement);
      fixture.detectChanges();

      const el = fixture.nativeElement as HTMLElement;
      expect(el.textContent).toContain('Light');
      expect(el.textContent).toContain('System');
      expect(el.textContent).toContain('Dark');
      expect(el.scrollWidth).toBeLessThanOrEqual(360);
    } finally {
      host.remove();
    }
  });

  it('renders AppComponent shell with no horizontal overflow at 360px and 390px', async () => {
    const auth = TestBed.inject(AuthService);
    const loadPromise = auth.ensureSessionLoaded();
    httpMock.expectOne('/api/auth/me').flush(SAMPLE_USER);
    await loadPromise;

    for (const width of [360, 390]) {
      const host = document.createElement('div');
      host.style.width = `${width}px`;
      document.body.appendChild(host);

      try {
        const fixture = TestBed.createComponent(AppComponent);
        host.appendChild(fixture.nativeElement);
        fixture.detectChanges();

        const el = fixture.nativeElement as HTMLElement;
        expect(el.scrollWidth).toBeLessThanOrEqual(width);
      } finally {
        host.remove();
      }
    }
  });
});
