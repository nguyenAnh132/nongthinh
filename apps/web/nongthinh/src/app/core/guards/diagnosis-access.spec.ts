import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ActivatedRouteSnapshot, CanActivateFn, Router, RouterStateSnapshot, UrlTree, provideRouter } from '@angular/router';
import { firstValueFrom, isObservable } from 'rxjs';
import { routes } from '../../app.routes';
import { AUTH_SERVICE_URL } from '../api/auth-api.service';
import { AuthService } from '../auth/auth.service';

describe('Diagnosis route access', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    // Keep the real AuthService and guard. Only the /me response is simulated.
    TestBed.configureTestingModule({ providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()] });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  function checkDiagnosisRoute() {
    const route = routes.find(item => item.path === 'app')!.children!.find(item => item.path === 'diagnosis')!;
    const guard = route.canActivate![0] as CanActivateFn;
    const result = TestBed.runInInjectionContext(() => guard({} as ActivatedRouteSnapshot, {} as RouterStateSnapshot));
    return isObservable(result) ? firstValueFrom(result) : Promise.resolve(result);
  }

  function expectRedirect(result: unknown, path: string): void {
    expect(result).toBeInstanceOf(UrlTree);
    expect(TestBed.inject(Router).serializeUrl(result as UrlTree)).toBe(path);
  }

  for (const [role, expected] of [
    ['ROLE_FARMER', true],
    ['ROLE_BRAND', true],
    ['ROLE_ADMIN', '/admin/dashboard'],
    ['ROLE_UNKNOWN', '/'],
  ] as const) {
    it(`checks diagnosis access for ${role} after loading a complete profile`, async () => {
      const result = checkDiagnosisRoute();
      http.expectOne({ method: 'GET', url: AUTH_SERVICE_URL + '/me' })
        .flush({ result: { role, profile: { status: 'ACTIVE' } } });
      const resolved = await result;
      if (expected === true) expect(resolved).toBe(true);
      else expectRedirect(resolved, expected);
    });
  }

  it.each(['ROLE_FARMER', 'ROLE_ADMIN'] as const)(
    'requires profile completion for a signed-in %s with an incomplete profile', async (role) => {
      const result = checkDiagnosisRoute();
      http.expectOne({ method: 'GET', url: AUTH_SERVICE_URL + '/me' }).flush(
        { code: 'AUTH_REGISTRATION_REQUIRED', result: { email: 'incomplete@example.invalid', role } },
        { status: 409, statusText: 'Conflict' },
      );
      expectRedirect(await result, '/complete-registration');
      expect(TestBed.inject(AuthService).registrationRequired()?.role).toBe(role);
      expect(TestBed.inject(AuthService).currentUser()).toBeNull();
    },
  );

  it('does not treat an unauthenticated response as incomplete registration', async () => {
    const result = checkDiagnosisRoute();
    http.expectOne({ method: 'GET', url: AUTH_SERVICE_URL + '/me' })
      .flush({}, { status: 401, statusText: 'Unauthorized' });
    expectRedirect(await result, '/');
    expect(TestBed.inject(AuthService).registrationRequired()).toBeNull();
  });
});
