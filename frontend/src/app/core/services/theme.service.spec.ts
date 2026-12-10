import { TestBed } from '@angular/core/testing';
import { THEME_STORAGE_KEY, ThemeService } from './theme.service';

interface MockMediaQueryList {
  matches: boolean;
  media: string;
  addEventListener: jasmine.Spy;
  removeEventListener: jasmine.Spy;
  trigger: (matches: boolean) => void;
}

function createMockMediaQueryList(initialMatches: boolean): MockMediaQueryList {
  const listeners = new Set<(event: MediaQueryListEvent) => void>();
  const mock: MockMediaQueryList = {
    matches: initialMatches,
    media: '(prefers-color-scheme: dark)',
    addEventListener: jasmine.createSpy('addEventListener').and.callFake(
      (_type: string, listener: (event: MediaQueryListEvent) => void) => {
        listeners.add(listener);
      }
    ),
    removeEventListener: jasmine.createSpy('removeEventListener').and.callFake(
      (_type: string, listener: (event: MediaQueryListEvent) => void) => {
        listeners.delete(listener);
      }
    ),
    trigger: (matches: boolean) => {
      mock.matches = matches;
      const evt = { matches, media: mock.media } as MediaQueryListEvent;
      for (const listener of listeners) {
        listener(evt);
      }
    },
  };
  return mock;
}

describe('ThemeService', () => {
  let mediaMock: MockMediaQueryList;
  let originalMatchMedia: typeof window.matchMedia;

  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove('dark', 'light');
    document.documentElement.removeAttribute('data-theme');
    document.documentElement.style.colorScheme = '';
    originalMatchMedia = window.matchMedia;
    mediaMock = createMockMediaQueryList(true);
    spyOn(window, 'matchMedia').and.returnValue(mediaMock as unknown as MediaQueryList);
    TestBed.configureTestingModule({});
  });

  afterEach(() => {
    window.matchMedia = originalMatchMedia;
    localStorage.clear();
    document.documentElement.classList.remove('dark', 'light');
    document.documentElement.removeAttribute('data-theme');
    document.documentElement.style.colorScheme = '';
  });

  it('defaults to system on first visit and follows prefers-color-scheme', () => {
    mediaMock.matches = false;
    const service = TestBed.inject(ThemeService);

    expect(service.preference()).toBe('system');
    expect(service.resolvedTheme()).toBe('light');
    expect(document.documentElement.classList.contains('light')).toBeTrue();
    expect(document.documentElement.classList.contains('dark')).toBeFalse();
    expect(document.documentElement.style.colorScheme).toBe('light');
  });

  it('restores saved light preference', () => {
    localStorage.setItem(THEME_STORAGE_KEY, 'light');
    mediaMock.matches = true;
    const service = TestBed.inject(ThemeService);

    expect(service.preference()).toBe('light');
    expect(service.resolvedTheme()).toBe('light');
    expect(document.documentElement.classList.contains('light')).toBeTrue();
    expect(document.documentElement.style.colorScheme).toBe('light');
  });

  it('restores saved dark preference', () => {
    localStorage.setItem(THEME_STORAGE_KEY, 'dark');
    mediaMock.matches = false;
    const service = TestBed.inject(ThemeService);

    expect(service.preference()).toBe('dark');
    expect(service.resolvedTheme()).toBe('dark');
    expect(document.documentElement.classList.contains('dark')).toBeTrue();
    expect(document.documentElement.style.colorScheme).toBe('dark');
  });

  it('falls back to system when stored preference is invalid', () => {
    localStorage.setItem(THEME_STORAGE_KEY, 'neon-purple');
    mediaMock.matches = true;
    const service = TestBed.inject(ThemeService);

    expect(service.preference()).toBe('system');
    expect(service.resolvedTheme()).toBe('dark');
    expect(document.documentElement.classList.contains('dark')).toBeTrue();
  });

  it('updates live when OS theme changes in system mode', () => {
    mediaMock.matches = false;
    const service = TestBed.inject(ThemeService);

    expect(service.resolvedTheme()).toBe('light');

    mediaMock.trigger(true);
    expect(service.preference()).toBe('system');
    expect(service.resolvedTheme()).toBe('dark');
    expect(document.documentElement.classList.contains('dark')).toBeTrue();
    expect(document.documentElement.style.colorScheme).toBe('dark');

    mediaMock.trigger(false);
    expect(service.resolvedTheme()).toBe('light');
    expect(document.documentElement.classList.contains('light')).toBeTrue();
    expect(document.documentElement.style.colorScheme).toBe('light');
  });

  it('ignores OS theme changes when explicit light or dark is selected', () => {
    mediaMock.matches = true;
    const service = TestBed.inject(ThemeService);

    service.setPreference('light');
    expect(service.resolvedTheme()).toBe('light');
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('light');

    mediaMock.trigger(true);
    expect(service.preference()).toBe('light');
    expect(service.resolvedTheme()).toBe('light');
    expect(document.documentElement.classList.contains('light')).toBeTrue();

    service.setPreference('dark');
    expect(service.resolvedTheme()).toBe('dark');
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark');

    mediaMock.trigger(false);
    expect(service.preference()).toBe('dark');
    expect(service.resolvedTheme()).toBe('dark');
    expect(document.documentElement.classList.contains('dark')).toBeTrue();
  });

  it('persists selected preference and cleans up media listener on destroy', () => {
    const service = TestBed.inject(ThemeService);
    service.setPreference('light');

    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('light');
    expect(mediaMock.addEventListener).toHaveBeenCalled();

    service.ngOnDestroy();
    expect(mediaMock.removeEventListener).toHaveBeenCalled();
  });
});
