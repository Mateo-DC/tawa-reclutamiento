import { HttpClient, HttpContext, HttpContextToken, HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { Observable, catchError, finalize, firstValueFrom, shareReplay, switchMap, tap, throwError, timeout } from 'rxjs';

const API = '/api/v1';
const PUBLICA = new HttpContextToken(() => false);
export type Rol = 'admin' | 'reclutador' | 'cliente';
export interface Perfil { correo: string; rol: Rol }
export interface Tokens { acceso: string; refresco: string }
export interface Login {
  estado: 'autenticado' | 'mfa_requerido' | 'mfa_enrolamiento_requerido';
  tokens: Tokens | null;
  token_mfa: string | null;
}
export interface Pagina<T> { items: T[]; siguiente_cursor: string | null }
export interface Cliente {id_cliente: string; razon_social: string; ruc: string; contacto: string | null; activo: boolean}
export interface Reclutador {id_reclutador: string; nombres: string}
export type Estado = 'borrador' | 'publicada' | 'en_proceso' | 'cerrada';
export interface Vacante {
  id_vacante: string; id_cliente: string; cliente: string; id_reclutador: string; reclutador: string;
  cargo: string; descripcion: string | null; ubicacion: string | null; numero_posiciones: number;
  estado: Estado; version: number; total_postulaciones: number; motivo_cierre: string | null;
}
export interface Portal {id_portal: number; nombre: string}
export type EstadoPostulacion = 'recibida' | 'preseleccionada' | 'entrevista' | 'finalista' | 'seleccionada' | 'descartada';

export interface Postulacion {
  id_postulacion: string; candidato: {nombre_completo: string; dni_enmascarado: string};
  portal: string; estado: EstadoPostulacion;
}
export interface Importacion {
  simulacion: boolean; filas_leidas: number; postulaciones_creadas: number; ya_postulados: number;
  candidatos_nuevos: number; candidatos_existentes: number; duplicados_en_archivo: number;
  filas_con_error: number; errores: {fila: number; codigo: string; mensaje: string}[]; errores_truncados: boolean;
  advertencias: Record<string, number>;
}

@Injectable({providedIn: 'root'})
export class Api {
  private readonly http = inject(HttpClient);
  get<T>(ruta: string, params: Record<string, string> = {}) {
    return firstValueFrom(this.http.get<T>(API + ruta, {params}));
  }
  async listado<T>(ruta: string, params: Record<string, string> = {}): Promise<T[]> {
    const items: T[] = [];
    let cursor: string | null = null;
    do {
      const pagina: Pagina<T> = await this.get<Pagina<T>>(ruta, cursor ? {...params, cursor} : params);
      items.push(...pagina.items);
      cursor = pagina.siguiente_cursor;
    } while (cursor);
    return items;
  }
  post<T>(ruta: string, datos: unknown = null) {
    return firstValueFrom(this.http.post<T>(API + ruta, datos));
  }
  patch<T>(ruta: string, datos: unknown) {
    return firstValueFrom(this.http.patch<T>(API + ruta, datos));
  }
  blob(ruta: string) {
    return firstValueFrom(this.http.get(API + ruta, {responseType: 'blob'}));
  }
}

@Injectable({providedIn: 'root'})
export class Sesion {
  private readonly http = inject(HttpClient);
  private readonly router = inject(Router);
  readonly perfil = signal<Perfil | null>(null);
  tokens: Tokens | null = null;
  private rotacion?: Observable<Tokens>;

  publica<T>(ruta: string, datos: unknown) {
    return this.http.post<T>(API + '/auth/' + ruta, datos, {context: new HttpContext().set(PUBLICA, true)});
  }
  async iniciar(tokens: Tokens) {
    this.tokens = tokens;
    try {
      const perfil = await firstValueFrom(this.http.get<Perfil>(API + '/auth/yo'));
      this.perfil.set(perfil);
    } catch (error) {
      this.limpiar();
      throw error;
    }
  }
  private limpiar() {
    this.tokens = null;
    this.perfil.set(null);
  }
  expirar() {
    this.limpiar();
    void this.router.navigateByUrl('/acceso');
  }
  async salir() {
    try {
      const tokens = this.rotacion ? await firstValueFrom(this.rotacion) : this.tokens;
      if (tokens) await firstValueFrom(this.publica('logout', {refresco: tokens.refresco}).pipe(timeout(5000)));
    } finally {
      this.expirar();
    }
  }
  refrescar(usado: Tokens): Observable<Tokens> {
    if (this.rotacion) return this.rotacion;
    this.rotacion = this.publica<Tokens>('refresh', {refresco: usado.refresco}).pipe(
      tap(tokens => { if (this.tokens) this.tokens = tokens; }),
      catchError(error => {
        this.expirar();
        return throwError(() => error);
      }),
      finalize(() => { this.rotacion = undefined; }),
      shareReplay({bufferSize: 1, refCount: false}),
    );
    return this.rotacion;
  }
}

export const autenticar: HttpInterceptorFn = (req, next) => {
  if (!req.url.startsWith(API + '/') || req.context.get(PUBLICA)) return next(req);
  const sesion = inject(Sesion);
  const token = sesion.tokens;
  if (!token) return next(req);
  const conAcceso = (tokens: Tokens) => req.clone({setHeaders: {Authorization: 'Bearer ' + tokens.acceso}});
  return next(conAcceso(token)).pipe(catchError(error => {
    if (!(error instanceof HttpErrorResponse) || error.status !== 401 || !sesion.tokens) {
      return throwError(() => error);
    }
    if (sesion.tokens !== token) return next(conAcceso(sesion.tokens));
    return sesion.refrescar(token).pipe(switchMap(tokens => next(conAcceso(tokens))));
  }));
};

export const requiereSesion: CanActivateFn = (ruta) => {
  const perfil = inject(Sesion).perfil();
  const router = inject(Router);
  if (!perfil) return router.parseUrl('/acceso');
  const roles = ruta.data['roles'] as Rol[] | undefined;
  return !roles || roles.includes(perfil.rol) ? true : router.parseUrl('/vacantes');
};

export function mensaje(error: unknown): string {
  if (!(error instanceof HttpErrorResponse)) return error instanceof Error ? error.message : 'No se pudo completar la operación.';
  if (error.status === 0) return 'No hay conexión con la API.';
  const detalle = error.error?.detalle;
  if (Array.isArray(detalle?.faltantes)) return error.error.mensaje + ' Campos: ' + detalle.faltantes.join(', ') + '.';
  return error.error?.mensaje || 'No se pudo completar la operación (' + error.status + ').';
}
