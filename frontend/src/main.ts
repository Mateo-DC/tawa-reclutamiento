import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { RouterLink, RouterLinkActive, RouterOutlet, provideRouter } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { Acceso } from './acceso';
import { Sesion, autenticar, requiereSesion } from './api';
import { Clientes } from './clientes';
import { Detalle } from './detalle';
import { Usuarios } from './usuarios';
import { Vacantes } from './vacantes';

@Component({
  selector: 'tawa-app',
  imports: [RouterLink, RouterLinkActive, RouterOutlet, MatButtonModule],
  template: `
    <header>
      <div class="barra">
        <div class="marca"><strong>Tawa</strong><span>Reclutamiento</span></div>
        @if (sesion.perfil(); as perfil) {
          <nav aria-label="Navegación principal">
            <a routerLink="/vacantes" routerLinkActive="actual" ariaCurrentWhenActive="page">Vacantes</a>
            <a routerLink="/clientes" routerLinkActive="actual" ariaCurrentWhenActive="page">Clientes</a>
            @if (perfil.rol === 'admin') {
              <a routerLink="/usuarios" routerLinkActive="actual" ariaCurrentWhenActive="page">Usuarios</a>
            }
          </nav>
          <div class="cuenta"><span>{{perfil.correo}}</span><button mat-button [disabled]="saliendo()" (click)="salir()">Cerrar sesión</button></div>
        }
      </div>
    </header>
    <main>
      @if (errorSalida()) {<p class="error" role="alert">Se cerró la sesión local. No se pudo confirmar la revocación en el servidor.</p>}
      <router-outlet />
    </main>
  `,
})
class App {
  readonly sesion = inject(Sesion);
  readonly saliendo = signal(false);
  readonly errorSalida = signal(false);
  async salir() {
    this.saliendo.set(true);
    this.errorSalida.set(false);
    try { await this.sesion.salir(); }
    catch { this.errorSalida.set(true); }
    finally { this.saliendo.set(false); }
  }
}

void bootstrapApplication(App, {providers: [
  provideHttpClient(withInterceptors([autenticar])),
  provideRouter([
    {path: 'acceso', component: Acceso},
    {path: 'vacantes', component: Vacantes, canActivate: [requiereSesion]},
    {path: 'vacantes/:id', component: Detalle, canActivate: [requiereSesion]},
    {path: 'clientes', component: Clientes, canActivate: [requiereSesion]},
    {path: 'usuarios', component: Usuarios, canActivate: [requiereSesion], data: {roles: ['admin']}},
    {path: '', pathMatch: 'full', redirectTo: 'vacantes'},
    {path: '**', redirectTo: 'vacantes'},
  ]),
]});
