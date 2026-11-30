import { Component, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { Api, Cliente, Rol } from './api';
import { Operacion, invalido } from './operacion';

@Component({
  imports: [MatButtonModule, ReactiveFormsModule],
  template: `
    <h1>Alta de usuarios</h1>
    <form class="panel" [formGroup]="form" (ngSubmit)="guardar()">
      <fieldset class="cuadrilla" [disabled]="ocupado()">
      <label>Correo <input type="email" formControlName="correo" required autocomplete="off"></label>
      <label>Contraseña inicial
        <input type="password" formControlName="clave" required minlength="12" maxlength="256" autocomplete="new-password">
      </label>
      <div class="campo"><label for="rol-usuario">Rol</label>
        <select id="rol-usuario" formControlName="rol"><option value="reclutador">Reclutador</option><option value="cliente">Cliente</option><option value="admin">Administrador</option></select>
      </div>
      @if (rolElegido() === 'reclutador') {
        <label>Nombres <input formControlName="nombres" aria-required="true" maxlength="120"></label>
      }
      @if (rolElegido() === 'cliente') {
        <div class="campo"><label for="empresa-usuario">Empresa</label>
        <select id="empresa-usuario" formControlName="id_cliente" aria-required="true"><option value="">Selecciona una empresa</option>
            @for (cliente of clientes(); track cliente.id_cliente) {<option [value]="cliente.id_cliente">{{cliente.razon_social}}</option>}
          </select>
      </div>
      }
      <div class="acciones"><button mat-flat-button type="submit" [disabled]="formInvalido() || ocupado()">Crear usuario</button></div>
      </fieldset>
    </form>
    @if (ocupado()) {<p role="status">Procesando…</p>}
    @if (error()) {<p class="error" role="alert">{{error()}}</p>}
    @if (aviso()) {<p class="aviso" role="status">{{aviso()}}</p>}
  `,
})
export class Usuarios extends Operacion {
  private readonly api = inject(Api);
  private readonly fb = inject(FormBuilder).nonNullable;
  readonly clientes = signal<Cliente[]>([]);
  readonly form = this.fb.group({
    correo: ['', [Validators.required, Validators.email]],
    clave: ['', [Validators.required, Validators.minLength(12)]],
    rol: this.fb.control<Rol>('reclutador'),
    nombres: [''],
    id_cliente: [''],
  }, {validators: control => {
    const rol = control.get('rol')?.value;
    if (rol === 'reclutador' && String(control.get('nombres')?.value ?? '').trim().length < 2) {
      return {nombresRequeridos: true};
    }
    return rol === 'cliente' && !control.get('id_cliente')?.value ? {empresaRequerida: true} : null;
  }});
  readonly formInvalido = invalido(this.form);
  readonly rolElegido = toSignal(this.form.controls.rol.valueChanges, {initialValue: this.form.controls.rol.value});
  constructor() {
    super();
    void this.ejecutar(async () => this.clientes.set(await this.api.listado<Cliente>('/clientes', {activo: 'true'})));
  }
  guardar() {
    if (this.form.invalid) return;
    return this.ejecutar(async () => {
      const {correo, clave, rol, nombres, id_cliente} = this.form.getRawValue();
      await this.api.post('/usuarios', {
        correo, clave, rol,
        ...(rol === 'reclutador' ? {nombres: nombres.trim()} : {}),
        ...(rol === 'cliente' ? {id_cliente} : {}),
      });
      this.form.reset();
      this.aviso.set('Usuario creado.');
    });
  }
}
