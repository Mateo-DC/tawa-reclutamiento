import { Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { Api, Cliente, Estado, Pagina, Reclutador, Sesion, Vacante } from './api';
import { Operacion, invalido } from './operacion';

export const ESTADOS: Record<Estado, string> = {
  borrador: 'Borrador', publicada: 'Publicada', en_proceso: 'En proceso', cerrada: 'Cerrada',
};

@Component({
  imports: [ReactiveFormsModule, RouterLink, MatButtonModule],
  templateUrl: './vacantes.html',
})
export class Vacantes extends Operacion {
  private readonly api = inject(Api);
  private readonly router = inject(Router);
  private readonly fb = inject(FormBuilder).nonNullable;
  private readonly sesion = inject(Sesion);
  readonly admin = this.sesion.perfil()?.rol === 'admin';
  readonly gestiona = this.sesion.perfil()?.rol !== 'cliente';
  readonly estados = ESTADOS;
  readonly claves = Object.keys(ESTADOS) as Estado[];
  readonly items = signal<Vacante[]>([]);
  readonly cursor = signal<string | null>(null);
  readonly clientes = signal<Cliente[]>([]);
  readonly reclutadores = signal<Reclutador[]>([]);
  readonly filtros = this.fb.group({q: ['', Validators.maxLength(100)], estado: ['']});
  private parametros: Record<string, string> = {};
  readonly form = this.fb.group({
    id_cliente: [''], id_reclutador: [''],
    cargo: ['', [Validators.required, Validators.minLength(3), Validators.maxLength(150)]],
    ubicacion: ['', Validators.maxLength(120)],
    numero_posiciones: [1, [Validators.required, Validators.min(1), Validators.max(500)]],
    descripcion: ['', Validators.maxLength(10000)],
  });
  readonly formInvalido = invalido(this.form);
  readonly filtrosInvalidos = invalido(this.filtros);
  editando = signal<Vacante | null>(null);
  formulario = signal(false);

  constructor() {
    super();
    void this.buscar();
  }
  private async listar(mas = false) {
    const cursor = mas ? this.cursor() : null;
    const pagina = await this.api.get<Pagina<Vacante>>('/vacantes', {
      ...this.parametros, ...(cursor ? {cursor} : {}),
    });
    this.items.set(mas ? [...this.items(), ...pagina.items] : pagina.items);
    this.cursor.set(pagina.siguiente_cursor);
  }
  buscar() {
    if (this.filtros.invalid) return;
    return this.ejecutar(async () => {
      const {q, estado} = this.filtros.getRawValue();
      this.parametros = {...(q.trim() ? {q: q.trim()} : {}), ...(estado ? {estado} : {})};
      await this.listar();
    });
  }
  mas() { return this.ejecutar(() => this.listar(true)); }
  editar(vacante: Vacante | null = null) {
    return this.ejecutar(async () => {
      if (!vacante) this.clientes.set(await this.api.listado<Cliente>('/clientes', {activo: 'true'}));
      if (this.admin) this.reclutadores.set(await this.api.listado<Reclutador>('/usuarios/reclutadores'));
      this.editando.set(vacante);
      this.form.reset(vacante ? {...vacante, descripcion: vacante.descripcion ?? '', ubicacion: vacante.ubicacion ?? ''} : {numero_posiciones: 1});
      this.formulario.set(true);
    });
  }
  guardar() {
    if (this.form.invalid) return;
    return this.ejecutar(async () => {
      const {id_cliente, id_reclutador, cargo, descripcion, ubicacion, numero_posiciones} = this.form.getRawValue();
      const cambios = {cargo: cargo.trim(), descripcion: descripcion.trim() || null, ubicacion: ubicacion.trim() || null, numero_posiciones};
      const actual = this.editando();
      if (actual) {
        const asignacion = this.admin && id_reclutador !== actual.id_reclutador ? {id_reclutador} : {};
        await this.api.patch('/vacantes/' + actual.id_vacante, {...cambios, ...asignacion, version: actual.version});
        this.formulario.set(false);
        this.aviso.set('Vacante actualizada.');
        await this.listar();
      } else {
        const nueva = await this.api.post<Vacante>('/vacantes', {
          ...cambios, id_cliente, ...(this.admin ? {id_reclutador} : {}),
        });
        await this.router.navigate(['/vacantes', nueva.id_vacante]);
      }
    });
  }
}
