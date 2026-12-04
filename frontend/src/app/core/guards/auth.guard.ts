import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from '../services/auth.service';

export const authGuard: CanActivateFn = async () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  const user = await auth.ensureSessionLoaded();
  if (user) {
    return true;
  }
  return router.createUrlTree(['/login']);
};

/**
 * Simulator route guard: the nav link is hidden unless /auth/me says
 * can_use_simulator, and this guard keeps the URL itself closed too.
 * The backend 403 is the real enforcement.
 */
export const simulatorGuard: CanActivateFn = async () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  const user = await auth.ensureSessionLoaded();
  if (user?.can_use_simulator) {
    return true;
  }
  return router.createUrlTree(['/dashboard']);
};

export const guestGuard: CanActivateFn = async () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  const user = await auth.ensureSessionLoaded();
  if (user) {
    return router.createUrlTree(['/dashboard']);
  }
  return true;
};
