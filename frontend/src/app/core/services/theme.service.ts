import { DOCUMENT } from '@angular/common';
import { Injectable, OnDestroy, inject, signal } from '@angular/core';

export type ThemePreference = 'system' | 'light' | 'dark';
export type ResolvedTheme = 'light' | 'dark';

export const THEME_STORAGE_KEY = 'tradepilot-theme';

function parseThemePreference(value: string | null | undefined): ThemePreference {
  if (value === 'light' || value === 'dark' || value === 'system') {
    return value;
  }
  return 'system';
}

@Injectable({ providedIn: 'root' })
export class ThemeService implements OnDestroy {
  private readonly doc = inject(DOCUMENT);
  private readonly mediaQuery: MediaQueryList | null;

  private readonly _preference = signal<ThemePreference>('system');
  private readonly _resolvedTheme = signal<ResolvedTheme>('dark');

  readonly preference = this._preference.asReadonly();
  readonly resolvedTheme = this._resolvedTheme.asReadonly();

  private readonly handleMediaChange = (event: MediaQueryListEvent): void => {
    if (this._preference() === 'system') {
      this.applyResolvedTheme(event.matches ? 'dark' : 'light');
    }
  };

  constructor() {
    const win = this.doc.defaultView;
    this.mediaQuery =
      win && typeof win.matchMedia === 'function'
        ? win.matchMedia('(prefers-color-scheme: dark)')
        : null;

    if (this.mediaQuery) {
      if (typeof this.mediaQuery.addEventListener === 'function') {
        this.mediaQuery.addEventListener('change', this.handleMediaChange);
      } else if (typeof this.mediaQuery.addListener === 'function') {
        this.mediaQuery.addListener(this.handleMediaChange);
      }
    }

    const stored = this.readStoredPreference();
    this._preference.set(stored);
    this.applyResolvedTheme(this.resolvePreference(stored));
  }

  setPreference(preference: ThemePreference): void {
    const next = parseThemePreference(preference);
    this._preference.set(next);
    this.writeStoredPreference(next);
    this.applyResolvedTheme(this.resolvePreference(next));
  }

  ngOnDestroy(): void {
    if (!this.mediaQuery) return;
    if (typeof this.mediaQuery.removeEventListener === 'function') {
      this.mediaQuery.removeEventListener('change', this.handleMediaChange);
    } else if (typeof this.mediaQuery.removeListener === 'function') {
      this.mediaQuery.removeListener(this.handleMediaChange);
    }
  }

  private resolvePreference(preference: ThemePreference): ResolvedTheme {
    if (preference === 'light') return 'light';
    if (preference === 'dark') return 'dark';
    return this.mediaQuery?.matches ? 'dark' : 'light';
  }

  private applyResolvedTheme(resolved: ResolvedTheme): void {
    this._resolvedTheme.set(resolved);
    const root = this.doc.documentElement;
    if (!root) return;
    root.classList.toggle('dark', resolved === 'dark');
    root.classList.toggle('light', resolved === 'light');
    root.setAttribute('data-theme', resolved);
    root.style.colorScheme = resolved;
  }

  private readStoredPreference(): ThemePreference {
    try {
      return parseThemePreference(this.doc.defaultView?.localStorage?.getItem(THEME_STORAGE_KEY));
    } catch {
      return 'system';
    }
  }

  private writeStoredPreference(preference: ThemePreference): void {
    try {
      this.doc.defaultView?.localStorage?.setItem(THEME_STORAGE_KEY, preference);
    } catch {
      // Ignore storage errors (e.g. private browsing / disabled storage)
    }
  }
}
