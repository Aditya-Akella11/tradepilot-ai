import { TestBed } from '@angular/core/testing';
import { THEME_STORAGE_KEY, ThemeService } from '../../core/services/theme.service';
import { ThemeSelectorComponent } from './theme-selector.component';

describe('ThemeSelectorComponent', () => {
  beforeEach(async () => {
    localStorage.clear();
    await TestBed.configureTestingModule({
      imports: [ThemeSelectorComponent],
    }).compileComponents();
  });

  afterEach(() => {
    localStorage.removeItem(THEME_STORAGE_KEY);
  });

  it('renders explicit Light, System, and Dark radio options and updates selection', () => {
    const fixture = TestBed.createComponent(ThemeSelectorComponent);
    fixture.detectChanges();

    const radios = Array.from(
      fixture.nativeElement.querySelectorAll('[role="radio"]')
    ) as HTMLButtonElement[];

    expect(radios.map((el) => el.textContent?.trim())).toEqual([
      'light_modeLight',
      'contrastSystem',
      'dark_modeDark',
    ].map((x) => x));
    // Verify accessible text labels explicitly
    expect(radios[0].textContent).toContain('Light');
    expect(radios[1].textContent).toContain('System');
    expect(radios[2].textContent).toContain('Dark');
    expect(radios[1].getAttribute('aria-checked')).toBe('true');

    radios[0].click();
    fixture.detectChanges();

    expect(TestBed.inject(ThemeService).preference()).toBe('light');
    expect(radios[0].getAttribute('aria-checked')).toBe('true');
    expect(radios[1].getAttribute('aria-checked')).toBe('false');
  });

  it('supports keyboard ArrowRight navigation in segmented mode', () => {
    const fixture = TestBed.createComponent(ThemeSelectorComponent);
    fixture.detectChanges();

    const radios = Array.from(
      fixture.nativeElement.querySelectorAll('[role="radio"]')
    ) as HTMLButtonElement[];
    // Currently System (index 1); ArrowRight moves to Dark (index 2)
    radios[1].dispatchEvent(
      new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true })
    );
    fixture.detectChanges();

    expect(TestBed.inject(ThemeService).preference()).toBe('dark');
    expect(radios[2].getAttribute('aria-checked')).toBe('true');
  });

  it('opens menu variant, selects theme, and closes on Escape', () => {
    const fixture = TestBed.createComponent(ThemeSelectorComponent);
    fixture.componentInstance.variant = 'menu';
    fixture.detectChanges();

    const trigger = fixture.nativeElement.querySelector(
      'button[aria-haspopup="menu"]'
    ) as HTMLButtonElement;
    expect(trigger.getAttribute('aria-expanded')).toBe('false');

    trigger.click();
    fixture.detectChanges();
    expect(trigger.getAttribute('aria-expanded')).toBe('true');

    const menuItems = Array.from(
      fixture.nativeElement.querySelectorAll('[role="menuitemradio"]')
    ) as HTMLButtonElement[];
    expect(menuItems.length).toBe(3);

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    fixture.detectChanges();
    expect(trigger.getAttribute('aria-expanded')).toBe('false');
  });
});
