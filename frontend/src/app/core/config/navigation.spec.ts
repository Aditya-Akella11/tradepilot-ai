import { APP_NAV_ITEMS, getMobilePrimaryNavItems } from './navigation';
import { User } from '../models/api.models';

describe('fundamentals navigation', () => {
  const user: User = {
    id: 1,
    email: 'trader@example.test',
    domain: 'example.test',
    is_admin: false,
    created_at: '2026-12-15',
    can_use_simulator: false,
    last_opened_at: null,
    previous_last_opened_at: null,
    rating_changes_since_last_visit: 0,
  };

  it('inserts Fundamentals after Screener in desktop navigation', () => {
    const ids = APP_NAV_ITEMS.map((item) => item.id);
    expect(ids.indexOf('fundamentals')).toBe(ids.indexOf('screener') + 1);
  });

  it('keeps Dashboard, Analysis, Screener, Fundamentals, and Portfolio mobile-primary', () => {
    expect(getMobilePrimaryNavItems(user).map((item) => item.shortLabel)).toEqual([
      'Dashboard', 'Analysis', 'Screener', 'Fundamentals', 'Portfolio',
    ]);
  });
});
