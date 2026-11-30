import { Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { Api, Cliente, Pagina, Sesion } from './api';
import { Operacion, invalido } from './operacion';

@Component({
  imports: [MatButtonModule, ReactiveFormsModule],
  template: `
    <div class="encabezado"><h1>Clientes</h1>
      @if (gestiona) {<button mat-flat-button (click)="editar(null)" [disabled]="ocupado()">Nuevo cliente</button>}
    </div>
    @if (error()) {<p class="error" role="alert">{{error()}}</p>}
    @if (aviso()) {<p class="aviso" role="status">{{aviso()}}</p>}
    @if (formulario()) {
      <form class="panel cuadrilla" [formGroup]="form" (ngSubmit)="guardar()">
        <h2>{{ seleccionado() ? 'Editar cliente' : 'Registrar cliente' }}</h2>
        <label>Razón social <input formControlName="razon_social" required maxlength="200"></label>
        @if (!seleccionado()) {<label>RUC <input formControlName="ruc" required inputmode="numeric" maxlength="11"></label>}
        <label>Contacto <input formControlName="contacto" maxlength="300"></label>
        @if (seleccionado() && admin) {<label class="check"><input type="checkbox" formControlName="activo"> Cliente activo</label>}
        <div class="acciones">
          <button mat-flat-button type="submit" [disabled]="formInvalido() || ocupado()">Guardar</button>
          <button mat-button type="button" (click)="formulario.set(false)" [disabled]="ocupado()">Cancelar</button>
        </div>
      </form>
    }
    <div class="panel tabla">
      <table>
        <thead><tr><th>Razón social</th><th>RUC</th><th>Contacto</th><th>Estado</th>@if (gestiona) {<th>Acciones</th>}</tr></thead>
        <tbody>
          @for (cliente of clientes(); track cliente.id_cliente) {
            <tr><td>{{cliente.razon_social}}</td><td>{{cliente.ruc}}</td><td>{{cliente.contacto || '—'}}</td>
              <td>{{cliente.activo ? 'Activo' : 'Inactivo'}}</td>
              @if (gestiona) {<td><button mat-button [attr.aria-label]="'Editar ' + cliente.razon_social" (click)="editar(cliente)" [disabled]="ocupado()">Editar</button></td>}
            </tr>
          } @empty {
            @if (!ocupado()) {<tr><td [attr.colspan]="gestiona ? 5 : 4">Sin clientes para mostrar.</td></tr>}
          }
        </tbody>
      </table>
      @if (cursor()) {<button mat-button (click)="cargar(true)" [disabled]="ocupado()">Cargar más</button>}
      @if (ocupado()) {<p role="status">Cargando…</p>}
    </div>
  `,
})
export class Clientes extends Operacion {
  private readonly api = inject(Api);
  private readonly sesion = inject(Sesion);
  private readonly fb = inject(FormBuilder).nonNullable;
  readonly admin = this.sesion.perfil()?.rol === 'admin';
  readonly gestiona = this.sesion.perfil()?.rol !== 'cliente';
  readonly clientes = signal<Cliente[]>([]);
  readonly cursor = signal<string | null>(null);
  readonly form = this.fb.group({
    razon_social: ['', [Validators.required, Validators.minLength(2)]],
    ruc: ['', [Validators.required, Validators.pattern(/^\d{11}$/)]],
    contacto: [''],
    activo: [true],
  });
  readonly formInvalido = invalido(this.form);
  readonly seleccionado = signal<Cliente | null>(null);
  readonly formulario = signal(false);

  constructor() {
    super();
    void this.cargar();
  }
  editar(cliente: Cliente | null) {
    this.seleccionado.set(cliente);
    this.form.reset(cliente ? {...cliente, contacto: cliente.contacto ?? ''} : {activo: true});
    this.formulario.set(true);
  }
  private async listar(mas = false) {
    const cursor = mas ? this.cursor() : null;
    const pagina = await this.api.get<Pagina<Cliente>>('/clientes', cursor ? {cursor} : {});
    this.clientes.set(mas ? [...this.clientes(), ...pagina.items] : pagina.items);
    this.cursor.set(pagina.siguiente_cursor);
  }
  cargar(mas = false) { return this.ejecutar(() => this.listar(mas)); }
  guardar() {
    if (this.form.invalid) return;
    return this.ejecutar(async () => {
      const {razon_social, ruc, contacto, activo} = this.form.getRawValue();
      const campos = {razon_social: razon_social.trim(), contacto: contacto.trim() || null};
      const seleccionado = this.seleccionado();
      if (seleccionado) {
        await this.api.patch('/clientes/' + seleccionado.id_cliente, {...campos, ...(this.admin ? {activo} : {})});
      } else {
        await this.api.post('/clientes', {...campos, ruc});
      }
      this.formulario.set(false);
      this.aviso.set('Cliente guardado.');
      await this.listar();
    });
  }
}
