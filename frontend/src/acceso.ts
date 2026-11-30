import { Component, inject, signal } from '@angular/core';
import { ReactiveFormsModule, FormBuilder, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { firstValueFrom } from 'rxjs';
import { invalido } from './operacion';
import { Login, Sesion, Tokens, mensaje } from './api';

@Component({
  imports: [ReactiveFormsModule, MatButtonModule],
  selector: 'tawa-acceso',
  template: `
    <section class="acceso panel">
      <h1>Acceso al portal</h1>
      @if (recuperacion().length) {
        <h2>Códigos de recuperación</h2>
        <p>Guárdalos en un lugar seguro. Cada código se puede usar una sola vez.</p>
        <ul class="codigos">@for (c of recuperacion(); track c) {<li><code>{{c}}</code></li>}</ul>
        <button mat-flat-button (click)="continuar()" [disabled]="ocupado()">Ir a vacantes</button>
      } @else if (tokenMfa()) {
        <h2>{{ secreto() ? 'Configura tu autenticador' : 'Verifica tu identidad' }}</h2>
        @if (secreto()) {
          <p>Añade una cuenta TOTP en tu aplicación de autenticación e introduce esta clave Base32.</p>
          <p class="secreto"><code>{{secreto()}}</code></p>
        }
        <form [formGroup]="mfa" (ngSubmit)="verificar()">
          <label>{{ secreto() ? 'Código de seis dígitos' : 'Código TOTP o de recuperación' }}
            <input formControlName="codigo" autocomplete="one-time-code" maxlength="24">
          </label>
          <button mat-flat-button type="submit" [disabled]="mfaInvalido() || ocupado()">Verificar</button>
          <button mat-button type="button" (click)="reiniciar()" [disabled]="ocupado()">Volver</button>
        </form>
      } @else {
        <form [formGroup]="credenciales" (ngSubmit)="entrar()">
          <label>Correo <input type="email" formControlName="correo" autocomplete="username"></label>
          <label>Contraseña <input type="password" formControlName="clave" autocomplete="current-password"></label>
          <button mat-flat-button type="submit" [disabled]="credencialesInvalidas() || ocupado()">Ingresar</button>
        </form>
      }
      @if (error()) { <p class="error" role="alert">{{error()}}</p> }
    </section>
  `,
})
export class Acceso {
  private readonly sesion = inject(Sesion);
  private readonly router = inject(Router);
  private readonly fb = inject(FormBuilder).nonNullable;
  readonly credenciales = this.fb.group({correo: ['', [Validators.required, Validators.email]], clave: ['', Validators.required]});
  readonly mfa = this.fb.group({codigo: ['', [Validators.required, Validators.minLength(6)]]});
  readonly credencialesInvalidas = invalido(this.credenciales);
  readonly mfaInvalido = invalido(this.mfa);
  readonly ocupado = signal(false);
  readonly error = signal('');
  readonly recuperacion = signal<string[]>([]);
  private tokensPendientes?: Tokens;
  readonly tokenMfa = signal('');
  readonly secreto = signal('');

  private async ejecutar(accion: () => Promise<void>) {
    if (this.ocupado()) return;
    this.ocupado.set(true);
    this.error.set('');
    try { await accion(); }
    catch (error) { this.error.set(mensaje(error)); }
    finally { this.ocupado.set(false); }
  }
  entrar() {
    if (this.credenciales.invalid) return;
    return this.ejecutar(async () => {
      const resultado = await firstValueFrom(this.sesion.publica<Login>('login', this.credenciales.getRawValue()));
      this.credenciales.controls.clave.reset();
      if (resultado.tokens) {
        await this.sesion.iniciar(resultado.tokens);
        await this.router.navigateByUrl('/vacantes');
        return;
      }
      const token = resultado.token_mfa ?? '';
      if (resultado.estado === 'mfa_enrolamiento_requerido') {
        const enrolamiento = await firstValueFrom(this.sesion.publica<{secreto: string}>('mfa/enrolar', {token_mfa: token}));
        this.secreto.set(enrolamiento.secreto);
      }
      this.tokenMfa.set(token);
    });
  }
  verificar() {
    if (this.mfa.invalid) return;
    return this.ejecutar(async () => {
      const datos = {token_mfa: this.tokenMfa(), codigo: this.mfa.controls.codigo.value.trim()};
      if (this.secreto()) {
        const respuesta = await firstValueFrom(this.sesion.publica<{tokens: Tokens; codigos_recuperacion: string[]}>('mfa/activar', datos));
        this.reiniciar();
        this.tokensPendientes = respuesta.tokens;
        this.recuperacion.set(respuesta.codigos_recuperacion);
      } else {
        const tokens = await firstValueFrom(this.sesion.publica<Tokens>('mfa/verificar', datos));
        this.reiniciar();
        await this.sesion.iniciar(tokens);
        await this.router.navigateByUrl('/vacantes');
      }
    });
  }
  continuar() {
    return this.ejecutar(async () => {
      if (!this.tokensPendientes) return;
      await this.sesion.iniciar(this.tokensPendientes);
      this.tokensPendientes = undefined;
      this.recuperacion.set([]);
      await this.router.navigateByUrl('/vacantes');
    });
  }
  reiniciar() {
    this.tokenMfa.set('');
    this.secreto.set('');
    this.mfa.reset();
    this.error.set('');
  }
}
