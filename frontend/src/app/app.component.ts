import { CommonModule } from '@angular/common';
import {
  Component,
  ElementRef,
  HostListener,
  OnDestroy,
  ViewChild,
  computed,
  inject,
  signal,
} from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import {
  NavigationEnd,
  Router,
  RouterLink,
  RouterLinkActive,
  RouterOutlet,
} from '@angular/router';
import { Subscription, filter } from 'rxjs';
import {
  getDesktopNavItems,
  getMobilePrimaryNavItems,
  getMobileSecondaryNavItems,
} from './core/config/navigation';
import { AuthService } from './core/services/auth.service';
import { ThemeService } from './core/services/theme.service';
import { ThemeSelectorComponent } from './shared/components/theme-selector.component';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [
    CommonModule,
    RouterOutlet,
    RouterLink,
    RouterLinkActive,
    MatIconModule,
    ThemeSelectorComponent,
  ],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css',
})
export class AppComponent implements OnDestroy {
  readonly auth = inject(AuthService);
  readonly theme = inject(ThemeService);
  private readonly router = inject(Router);

  @ViewChild('moreTriggerBtn') moreTriggerBtn?: ElementRef<HTMLButtonElement>;
  @ViewChild('moreDrawerPanel') moreDrawerPanel?: ElementRef<HTMLElement>;
  @ViewChild('moreDrawerCloseBtn')
  moreDrawerCloseBtn?: ElementRef<HTMLButtonElement>;

  readonly moreDrawerOpen = signal(false);
  readonly currentUrl = signal(this.router.url || '/');

  readonly desktopNavItems = computed(() =>
    getDesktopNavItems(this.auth.currentUser())
  );
  readonly mobilePrimaryNavItems = computed(() =>
    getMobilePrimaryNavItems(this.auth.currentUser())
  );
  readonly mobileSecondaryNavItems = computed(() =>
    getMobileSecondaryNavItems(this.auth.currentUser())
  );

  readonly isSecondaryRouteActive = computed(() => {
    const url = this.currentUrl().split('?')[0].split('#')[0];
    return this.mobileSecondaryNavItems().some(
      (item) => url === item.path || url.startsWith(`${item.path}/`)
    );
  });

  private readonly navSub: Subscription;

  constructor() {
    this.navSub = this.router.events
      .pipe(filter((event): event is NavigationEnd => event instanceof NavigationEnd))
      .subscribe((event) => {
        this.currentUrl.set(event.urlAfterRedirects || event.url);
        this.closeMoreDrawer(false);
      });
  }

  ngOnDestroy(): void {
    this.navSub.unsubscribe();
  }

  openMoreDrawer(): void {
    this.moreDrawerOpen.set(true);
    queueMicrotask(() => {
      this.moreDrawerCloseBtn?.nativeElement.focus();
    });
  }

  closeMoreDrawer(restoreFocus = true): void {
    if (!this.moreDrawerOpen()) return;
    this.moreDrawerOpen.set(false);
    if (restoreFocus) {
      queueMicrotask(() => {
        this.moreTriggerBtn?.nativeElement.focus();
      });
    }
  }

  onDrawerKeydown(event: KeyboardEvent): void {
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      this.closeMoreDrawer(true);
      return;
    }
    if (event.key !== 'Tab') return;

    const panel = this.moreDrawerPanel?.nativeElement;
    if (!panel) return;
    const focusables = Array.from(
      panel.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'
      )
    );
    if (!focusables.length) return;

    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    const active = document.activeElement as HTMLElement | null;

    if (event.shiftKey && active === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  }

  @HostListener('document:keydown.escape', ['$event'])
  onDocumentEscape(event: KeyboardEvent): void {
    if (!this.moreDrawerOpen()) return;
    event.preventDefault();
    this.closeMoreDrawer(true);
  }

  async signOut(): Promise<void> {
    this.closeMoreDrawer(false);
    await this.auth.logout();
    await this.router.navigate(['/login']);
  }
}
