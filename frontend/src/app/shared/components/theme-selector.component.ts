import { CommonModule } from '@angular/common';
import {
  Component,
  ElementRef,
  HostListener,
  Input,
  QueryList,
  ViewChild,
  ViewChildren,
  computed,
  inject,
  signal,
} from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import { ThemePreference, ThemeService } from '../../core/services/theme.service';

interface ThemeOption {
  value: ThemePreference;
  label: string;
  icon: string;
}

const THEME_OPTIONS: readonly ThemeOption[] = [
  { value: 'light', label: 'Light', icon: 'light_mode' },
  { value: 'system', label: 'System', icon: 'contrast' },
  { value: 'dark', label: 'Dark', icon: 'dark_mode' },
];

@Component({
  selector: 'app-theme-selector',
  standalone: true,
  imports: [CommonModule, MatIconModule],
  templateUrl: './theme-selector.component.html',
  styleUrl: './theme-selector.component.css',
})
export class ThemeSelectorComponent {
  readonly theme = inject(ThemeService);
  private readonly hostRef = inject(ElementRef<HTMLElement>);

  @Input() variant: 'segmented' | 'menu' = 'segmented';
  @Input() compactLabel = false;

  @ViewChild('menuTrigger') menuTrigger?: ElementRef<HTMLButtonElement>;
  @ViewChildren('radioOption') radioOptions?: QueryList<ElementRef<HTMLButtonElement>>;
  @ViewChildren('menuOption') menuOptions?: QueryList<ElementRef<HTMLButtonElement>>;

  readonly options = THEME_OPTIONS;
  readonly menuOpen = signal(false);

  readonly currentOption = computed(
    () =>
      this.options.find((opt) => opt.value === this.theme.preference()) ??
      this.options[1]
  );

  select(value: ThemePreference): void {
    this.theme.setPreference(value);
    if (this.variant === 'menu') {
      this.closeMenu(true);
    }
  }

  toggleMenu(): void {
    if (this.menuOpen()) {
      this.closeMenu(false);
    } else {
      this.openMenu();
    }
  }

  openMenu(): void {
    this.menuOpen.set(true);
    queueMicrotask(() => {
      const items = this.menuOptions?.toArray() ?? [];
      const activeIdx = this.options.findIndex(
        (opt) => opt.value === this.theme.preference()
      );
      const target = items[activeIdx >= 0 ? activeIdx : 0];
      target?.nativeElement.focus();
    });
  }

  closeMenu(restoreFocus: boolean): void {
    if (!this.menuOpen()) return;
    this.menuOpen.set(false);
    if (restoreFocus) {
      queueMicrotask(() => this.menuTrigger?.nativeElement.focus());
    }
  }

  onSegmentedKeydown(event: KeyboardEvent, index: number): void {
    let nextIndex: number | null = null;
    if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
      nextIndex = (index + 1) % this.options.length;
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
      nextIndex = (index - 1 + this.options.length) % this.options.length;
    } else if (event.key === 'Home') {
      nextIndex = 0;
    } else if (event.key === 'End') {
      nextIndex = this.options.length - 1;
    }

    if (nextIndex === null) return;
    event.preventDefault();
    const nextOption = this.options[nextIndex];
    this.theme.setPreference(nextOption.value);
    this.radioOptions?.get(nextIndex)?.nativeElement.focus();
  }

  onMenuKeydown(event: KeyboardEvent, index: number): void {
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      this.closeMenu(true);
      return;
    }

    const items = this.menuOptions?.toArray() ?? [];
    if (!items.length) return;

    let nextIndex: number | null = null;
    if (event.key === 'ArrowDown' || event.key === 'ArrowRight') {
      nextIndex = (index + 1) % items.length;
    } else if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') {
      nextIndex = (index - 1 + items.length) % items.length;
    } else if (event.key === 'Home') {
      nextIndex = 0;
    } else if (event.key === 'End') {
      nextIndex = items.length - 1;
    } else if (event.key === 'Tab') {
      this.closeMenu(false);
      return;
    }

    if (nextIndex !== null) {
      event.preventDefault();
      items[nextIndex]?.nativeElement.focus();
    }
  }

  @HostListener('document:click', ['$event'])
  onDocumentClick(event: MouseEvent): void {
    if (!this.menuOpen()) return;
    const target = event.target as Node | null;
    if (target && !this.hostRef.nativeElement.contains(target)) {
      this.closeMenu(false);
    }
  }

  @HostListener('document:keydown.escape', ['$event'])
  onDocumentEscape(event: KeyboardEvent): void {
    if (!this.menuOpen()) return;
    event.preventDefault();
    this.closeMenu(true);
  }
}
