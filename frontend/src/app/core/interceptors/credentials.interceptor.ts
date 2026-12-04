import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, throwError } from 'rxjs';
import { AuthService } from '../services/auth.service';

export const credentialsInterceptor: HttpInterceptorFn = (req, next) => {
  const router = inject(Router);
  const auth = inject(AuthService);

  const cloned = req.clone({
    withCredentials: true,
  });

  return next(cloned).pipe(
    catchError((err: HttpErrorResponse) => {
      if (
        err.status === 401 &&
        !req.url.includes('/api/auth/login') &&
        !req.url.includes('/api/auth/signup') &&
        !req.url.includes('/api/auth/me')
      ) {
        auth.clearLocalUser();
        router.navigate(['/login']);
      }
      return throwError(() => err);
    })
  );
};
