import { User } from '../models/api.models';

export interface NavItem {
  id: string;
  path: string;
  label: string;
  shortLabel: string;
  icon: string;
  /**
   * Primary destinations appear in the mobile bottom navigation bar (max 4,
   * alongside the "More" drawer trigger). Future routes such as Fundamentals
   * can be inserted here without redesigning the shell.
   */
  primaryMobile: boolean;
  requiresAdmin?: boolean;
  requiresSimulator?: boolean;
}

export const APP_NAV_ITEMS: readonly NavItem[] = [
  {
    id: 'dashboard',
    path: '/dashboard',
    label: 'Dashboard',
    shortLabel: 'Dashboard',
    icon: 'dashboard',
    primaryMobile: true,
  },
  {
    id: 'analysis',
    path: '/analysis',
    label: 'Stock Analysis',
    shortLabel: 'Analysis',
    icon: 'show_chart',
    primaryMobile: true,
  },
  {
    id: 'screener',
    path: '/screener',
    label: 'Screener',
    shortLabel: 'Screener',
    icon: 'filter_list',
    primaryMobile: true,
  },
  {
    id: 'fundamentals',
    path: '/fundamentals',
    label: 'Fundamentals',
    shortLabel: 'Fundamentals',
    icon: 'monitoring',
    primaryMobile: true,
  },
  {
    id: 'assistant',
    path: '/assistant',
    label: 'AI Assistant',
    shortLabel: 'Assistant',
    icon: 'smart_toy',
    primaryMobile: false,
  },
  {
    id: 'portfolio',
    path: '/portfolio',
    label: 'My Portfolio',
    shortLabel: 'Portfolio',
    icon: 'account_balance_wallet',
    primaryMobile: true,
  },
  {
    id: 'news',
    path: '/news',
    label: 'Market News',
    shortLabel: 'News',
    icon: 'newspaper',
    primaryMobile: false,
  },
  {
    id: 'admin',
    path: '/admin',
    label: 'Admin / Settings',
    shortLabel: 'Admin',
    icon: 'admin_panel_settings',
    primaryMobile: false,
    requiresAdmin: true,
  },
  {
    id: 'simulator',
    path: '/simulator',
    label: 'Simulator',
    shortLabel: 'Simulator',
    icon: 'history',
    primaryMobile: false,
    requiresSimulator: true,
  },
];

function isNavItemVisible(item: NavItem, user: User | null): boolean {
  if (!user) return false;
  if (item.requiresAdmin && !user.is_admin) return false;
  if (item.requiresSimulator && !user.can_use_simulator) return false;
  return true;
}

export function getDesktopNavItems(user: User | null): NavItem[] {
  return APP_NAV_ITEMS.filter((item) => isNavItemVisible(item, user));
}

export function getMobilePrimaryNavItems(user: User | null): NavItem[] {
  return APP_NAV_ITEMS.filter(
    (item) => item.primaryMobile && isNavItemVisible(item, user)
  );
}

export function getMobileSecondaryNavItems(user: User | null): NavItem[] {
  return APP_NAV_ITEMS.filter(
    (item) => !item.primaryMobile && isNavItemVisible(item, user)
  );
}
