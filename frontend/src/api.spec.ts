import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ActivatedRouteSnapshot, RouterStateSnapshot, UrlTree, provideRouter } from '@angular/router';
import { Api, Sesion, autenticar, requiereSesion } from './api';

describe('Sesión', () => {
  let sesion: Sesion;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({providers: [
      provideRouter([]), provideHttpClient(withInterceptors([autenticar])), provideHttpClientTesting(),
    ]});
    sesion = TestBed.inject(Sesion);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('renueva una sola vez cuando dos peticiones concurrentes reciben 401', async () => {
    sesion.tokens = {acceso: 'anterior', refresco: 'rotar'};
    const api = TestBed.inject(Api);
    const clientes = api.get('/clientes');
    const vacantes = api.get('/vacantes');
    const anterior = http.match(req => req.headers.get('Authorization') === 'Bearer anterior');
    expect(anterior).toHaveLength(2);
    for (const req of anterior) req.flush({}, {status: 401, statusText: 'Unauthorized'});
    const refresco = http.expectOne('/api/v1/auth/refresh');
    expect(refresco.request.body).toEqual({refresco: 'rotar'});
    expect(refresco.request.headers.has('Authorization')).toBe(false);
    refresco.flush({acceso: 'nuevo', refresco: 'siguiente'});
    const repetidas = http.match(req => req.headers.get('Authorization') === 'Bearer nuevo');
    expect(repetidas).toHaveLength(2);
    for (const req of repetidas) req.flush({items: []});
    await Promise.all([clientes, vacantes]);
    expect(sesion.tokens?.refresco).toBe('siguiente');
  });

  it('limita el bearer a la API del portal', () => {
    sesion.tokens = {acceso: 'secreto', refresco: 'rotar'};
    sesion.publica('login', {}).subscribe();
    expect(http.expectOne('/api/v1/auth/login').request.headers.has('Authorization')).toBe(false);
  });

  it('redirige sin sesión y restringe la ruta de administración', () => {
    const ruta = {data: {roles: ['admin']}} as unknown as ActivatedRouteSnapshot;
    const evaluar = () => TestBed.runInInjectionContext(
      () => requiereSesion(ruta, {} as RouterStateSnapshot),
    );
    expect((evaluar() as UrlTree).toString()).toBe('/acceso');
    sesion.perfil.set({correo: 'cliente@example.com', rol: 'cliente'});
    expect((evaluar() as UrlTree).toString()).toBe('/vacantes');
    sesion.perfil.set({correo: 'admin@example.com', rol: 'admin'});
    expect(evaluar()).toBe(true);
  });
});
