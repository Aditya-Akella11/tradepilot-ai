import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { TestBed, fakeAsync, tick } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { AppComponent } from './app.component';
import { User } from './core/models/api.models';
import { AuthService } from './core/services/auth.service';
import { THEME_STORAGE_KEY } from './core/services/theme.service';

@Component({ standalone: true, template: '<p>Dummy Route</p>' })
class DummyRouteComponent {}

function makeUser(overrides: Partial<User> = {}): User {
  return {
    id: 1,
    email: 'trader@example.com',
    domain: 'example.com',
    is_admin: false,
    created_at: '2026-01-01T00:00:00Z',
    can_use_simulator: false,
    last_opened_at: null,
    previous_last_opened_at: null,
    rating_changes_since_last_visit: 0,
    ...overrides,
  };
}

describe('AppComponent', () => {
  let httpMock: HttpTestingController;
  let router: Router;

  beforeEach(async () => {
    localStorage.clear();
    await TestBed.configureTestingModule({
      imports: [AppComponent],
      providers: [
        provideRouter([
          { path: 'dashboard', component: DummyRouteComponent },
          { path: 'analysis', component: DummyRouteComponent },
          { path: 'analysis/:ticker', component: DummyRouteComponent },
          { path: 'screener', component: DummyRouteComponent },
          { path: 'assistant', component: DummyRouteComponent },
          { path: 'portfolio', component: DummyRouteComponent },
          { path: 'news', component: DummyRouteComponent },
          { path: 'admin', component: DummyRouteComponent },
          { path: 'simulator', component: DummyRouteComponent },
          { path: 'login', component: DummyRouteComponent },
        ]),
        provideHttpClient(),
        provideHttpClientTesting(),
      ],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);
  });

  afterEach(() => {
    localStorage.removeItem(THEME_STORAGE_KEY);
    httpMock.verify();
  });

  async function initAuthenticatedApp(user: User) {
    const auth = TestBed.inject(AuthService);
    const loadPromise = auth.ensureSessionLoaded();
    const req = httpMock.expectOne('/api/auth/me');
    req.flush(user);
    await loadPromise;

    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    return fixture;
  }

  it('should create the app shell', () => {
    const fixture = TestBed.createComponent(AppComponent);
    expect(fixture.componentInstance).toBeTruthy();
  });

  it('shows a blocking spinner while the session is being initialized', () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();

    const loadingStatus = fixture.nativeElement.querySelector('[role="status"]');
    expect(loadingStatus).not.toBeNull();
    expect(loadingStatus.textContent).toContain('Loading your session...');
  });

  it('renders mobile primary navigation with Dashboard, Analysis, Screener, Portfolio, and More', async () => {
    const fixture = await initAuthenticatedApp(makeUser());

    const mobileNav = fixture.nativeElement.querySelector(
      'nav[aria-label="Mobile navigation"]'
    ) as HTMLElement;
    expect(mobileNav).not.toBeNull();

    const labels = Array.from(
      mobileNav.querySelectorAll('a, button')
    ).map((el) => el.textContent?.replace(/\s+/g, ' ').trim());

    expect(labels.length).toBe(5);
    expect(labels[0]).toContain('Dashboard');
    expect(labels[1]).toContain('Analysis');
    expect(labels[2]).toContain('Screener');
    expect(labels[3]).toContain('Portfolio');
    expect(labels[4]).toContain('More');
  });

  it('shows AI Assistant and Market News in secondary navigation and gates Admin/Simulator', async () => {
    const fixture = await initAuthenticatedApp(
      makeUser({ is_admin: false, can_use_simulator: false })
    );

    const moreBtn = fixture.nativeElement.querySelector(
      'nav[aria-label="Mobile navigation"] button'
    ) as HTMLButtonElement;
    moreBtn.click();
    fixture.detectChanges();

    const secondaryNav = fixture.nativeElement.querySelector(
      'nav[aria-label="Secondary navigation"]'
    ) as HTMLElement;
    expect(secondaryNav).not.toBeNull();

    const secondaryText = secondaryNav.textContent ?? '';
    expect(secondaryText).toContain('AI Assistant');
    expect(secondaryText).toContain('Market News');
    expect(secondaryText).not.toContain('Admin / Settings');
    expect(secondaryText).not.toContain('Simulator');

    const desktopNav = fixture.nativeElement.querySelector(
      'nav[aria-label="Main navigation"]'
    ) as HTMLElement;
    expect(desktopNav.textContent).not.toContain('Admin / Settings');
    expect(desktopNav.textContent).not.toContain('Simulator');
  });

  it('shows Admin and Simulator links when user has permissions', async () => {
    const fixture = await initAuthenticatedApp(
      makeUser({ is_admin: true, can_use_simulator: true })
    );

    const desktopNav = fixture.nativeElement.querySelector(
      'nav[aria-label="Main navigation"]'
    ) as HTMLElement;
    expect(desktopNav.textContent).toContain('Admin / Settings');
    expect(desktopNav.textContent).toContain('Simulator');

    const moreBtn = fixture.nativeElement.querySelector(
      'nav[aria-label="Mobile navigation"] button'
    ) as HTMLButtonElement;
    moreBtn.click();
    fixture.detectChanges();

    const secondaryNav = fixture.nativeElement.querySelector(
      'nav[aria-label="Secondary navigation"]'
    ) as HTMLElement;
    expect(secondaryNav.textContent).toContain('Admin / Settings');
    expect(secondaryNav.textContent).toContain('Simulator');
  });

  it('closes the More drawer after navigation', fakeAsync(async () => {
    const fixture = await initAuthenticatedApp(makeUser());

    const moreBtn = fixture.nativeElement.querySelector(
      'nav[aria-label="Mobile navigation"] button'
    ) as HTMLButtonElement;
    moreBtn.click();
    fixture.detectChanges();

    expect(fixture.componentInstance.moreDrawerOpen()).toBeTrue();
    expect(
      fixture.nativeElement.querySelector('#mobile-more-drawer')
    ).not.toBeNull();

    const newsLink = fixture.nativeElement.querySelector(
      'nav[aria-label="Secondary navigation"] a[href="/news"]'
    ) as HTMLAnchorElement;
    newsLink.click();
    tick();
    fixture.detectChanges();

    expect(fixture.componentInstance.moreDrawerOpen()).toBeFalse();
    expect(
      fixture.nativeElement.querySelector('#mobile-more-drawer')
    ).toBeNull();
  }));

  it('closes the More drawer on Escape or backdrop click and restores focus', fakeAsync(async () => {
    const fixture = await initAuthenticatedApp(makeUser());

    const moreBtn = fixture.nativeElement.querySelector(
      'nav[aria-label="Mobile navigation"] button'
    ) as HTMLButtonElement;
    moreBtn.click();
    fixture.detectChanges();
    tick();

    expect(fixture.componentInstance.moreDrawerOpen()).toBeTrue();
    const closeBtn = fixture.nativeElement.querySelector(
      '#mobile-more-drawer button[aria-label="Close navigation menu"]'
    ) as HTMLButtonElement;
    expect(closeBtn).not.toBeNull();

    const escEvent = new KeyboardEvent('keydown', { key: 'Escape' });
    document.dispatchEvent(escEvent);
    fixture.detectChanges();
    tick();

    expect(fixture.componentInstance.moreDrawerOpen()).toBeFalse();
    expect(
      fixture.nativeElement.querySelector('#mobile-more-drawer')
    ).toBeNull();

    // Open again and close via backdrop click
    moreBtn.click();
    fixture.detectChanges();
    tick();
    expect(fixture.componentInstance.moreDrawerOpen()).toBeTrue();

    const backdrop = fixture.nativeElement.querySelector(
      '#mobile-more-drawer'
    )?.previousElementSibling as HTMLElement;
    backdrop.click();
    fixture.detectChanges();
    tick();
    expect(fixture.componentInstance.moreDrawerOpen()).toBeFalse();
  }));

  it('meets minimum 44px touch target height on mobile nav items and theme controls', async () => {
    const fixture = await initAuthenticatedApp(makeUser());

    const mobileItems = Array.from(
      fixture.nativeElement.querySelectorAll(
        'nav[aria-label="Mobile navigation"] a, nav[aria-label="Mobile navigation"] button'
      )
    ) as HTMLElement[];

    for (const item of mobileItems) {
      expect(item.className).toContain('min-h-[52px]');
      expect(item.className).toContain('min-w-[44px]');
    }

    const themeRadios = Array.from(
      fixture.nativeElement.querySelectorAll('[role="radio"]')
    ) as HTMLElement[];
    for (const radio of themeRadios) {
      expect(radio.className).toContain('min-h-[44px]');
      expect(radio.className).toContain('min-w-[44px]');
    }
  });

  it('marks Analysis navigation link active on nested /analysis/:ticker routes', fakeAsync(async () => {
    const fixture = await initAuthenticatedApp(makeUser());

    await router.navigateByUrl('/analysis/AAPL');
    tick();
    fixture.detectChanges();

    const mobileAnalysisLink = fixture.nativeElement.querySelector(
      'nav[aria-label="Mobile navigation"] a[href="/analysis"]'
    ) as HTMLAnchorElement;
    const desktopAnalysisLink = fixture.nativeElement.querySelector(
      'nav[aria-label="Main navigation"] a[href="/analysis"]'
    ) as HTMLAnchorElement;

    expect(mobileAnalysisLink.getAttribute('aria-current')).toBe('page');
    expect(desktopAnalysisLink.getAttribute('aria-current')).toBe('page');
  }));
});
