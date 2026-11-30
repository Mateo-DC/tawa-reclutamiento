import { Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { Api, EstadoPostulacion, Importacion, Pagina, Portal, Postulacion, Sesion, Vacante } from './api';
import { Operacion, invalido } from './operacion';
import { ESTADOS } from './vacantes';

const ETAPAS: Record<EstadoPostulacion, string> = {
  recibida: 'Recibida',
  preseleccionada: 'Preseleccionada',
  entrevista: 'Entrevista',
  finalista: 'Finalista',
  seleccionada: 'Seleccionada',
  descartada: 'Descartada',
};

const SIGUIENTE: Partial<Record<EstadoPostulacion, EstadoPostulacion>> = {
  recibida: 'preseleccionada',
  preseleccionada: 'entrevista',
  entrevista: 'finalista',
  finalista: 'seleccionada',
};

@Component({
  imports: [RouterLink, ReactiveFormsModule, MatButtonModule],
  templateUrl: './detalle.html',
})
export class Detalle extends Operacion {
  private readonly api = inject(Api);
  private readonly ruta = inject(ActivatedRoute);
  private readonly sesion = inject(Sesion);
  private readonly fb = inject(FormBuilder).nonNullable;
  private readonly id = this.ruta.snapshot.paramMap.get('id')!;
  private readonly recurso = '/vacantes/' + this.id;
  readonly gestiona = this.sesion.perfil()?.rol !== 'cliente';
  readonly estados = ESTADOS;
  readonly etapas = ETAPAS;
  readonly siguienteEtapa = SIGUIENTE;
  readonly vacante = signal<Vacante | null>(null);
  readonly portales = signal<Portal[]>([]);
  readonly postulaciones = signal<Postulacion[]>([]);
  readonly cursor = signal<string | null>(null);
  readonly resultado = signal<Importacion | null>(null);
  readonly recibo = signal('');
  readonly cierre = this.fb.group({motivo: ['', [Validators.required, Validators.minLength(5), Validators.maxLength(500)]]});
  readonly carga = this.fb.group({portal: ['', Validators.required]});
  readonly cargaInvalida = invalido(this.carga);
  readonly cierreInvalido = invalido(this.cierre);
  readonly archivo = signal<File | null>(null);
  readonly confirmarCierre = signal(false);

  constructor() {
    super();
    void this.ejecutar(async () => {
      this.vacante.set(await this.api.get<Vacante>(this.recurso));
      if (this.gestiona) {
        await this.listar();
        this.portales.set(await this.api.get<Portal[]>('/portales'));
      }
    });
  }
  transicion(accion: 'publicar' | 'retirar' | 'cerrar') {
    if (accion === 'cerrar' && this.cierre.invalid) return;
    return this.ejecutar(async () => {
      const datos = accion === 'cerrar' ? {motivo: this.cierre.controls.motivo.value.trim()} : null;
      this.vacante.set(await this.api.post<Vacante>(this.recurso + '/' + accion, datos));
      this.confirmarCierre.set(false);
      this.recibo.set('');
      this.aviso.set({publicar: 'Vacante publicada en el portal.', retirar: 'Vacante retirada.', cerrar: 'Vacante cerrada.'}[accion]);
    });
  }
  simularDifusion() {
    return this.ejecutar(async () => {
      this.recibo.set('');
      const recibo = await this.api.post<{referencia: string}>(this.recurso + '/difusion-demo');
      this.recibo.set(recibo.referencia);
    });
  }
  elegir(entrada: HTMLInputElement) {
    this.archivo.set(entrada.files?.item(0) ?? null);
    this.resultado.set(null);
    this.error.set('');
  }
  importar(simular: boolean) {
    const archivo = this.archivo();
    if (!archivo || this.carga.invalid) return;
    return this.ejecutar(async () => {
      this.resultado.set(null);
      if (archivo.size > 5 * 1024 * 1024) throw new Error('El archivo supera el máximo de 5 MB.');
      const datos = new FormData();
      datos.append('archivo', archivo);
      datos.append('id_vacante', this.id);
      datos.append('id_portal', this.carga.controls.portal.value);
      datos.append('simular', String(simular));
      this.resultado.set(await this.api.post<Importacion>('/postulaciones/importar', datos));
      if (!simular) {
        this.vacante.set(await this.api.get<Vacante>(this.recurso));
        await this.listar();
      }
    });
  }
  plantilla() {
    return this.ejecutar(async () => {
      const blob = await this.api.blob('/postulaciones/plantilla');
      const url = URL.createObjectURL(blob);
      const enlace = document.createElement('a');
      enlace.href = url;
      enlace.download = 'plantilla-postulaciones.csv';
      enlace.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
  }
  cambiarEtapa(postulacion: Postulacion, selector: HTMLSelectElement) {
    const estado = selector.value;
    if (estado !== 'descartada' && estado !== SIGUIENTE[postulacion.estado]) return;
    return this.ejecutar(async () => {
      const actualizado = await this.api.patch<{estado: EstadoPostulacion}>(
        '/postulaciones/' + this.id + '/' + postulacion.id_postulacion + '/estado',
        {estado_actual: postulacion.estado, estado},
      );
      this.postulaciones.update(items => items.map(item => item.id_postulacion === postulacion.id_postulacion
        ? {...item, estado: actualizado.estado}
        : item));
      selector.selectedIndex = 0;
      this.aviso.set('Etapa de postulación actualizada.');
    });
  }
  actualizarPostulaciones() {
    return this.ejecutar(async () => {
      this.vacante.set(await this.api.get<Vacante>(this.recurso));
      await this.listar();
    });
  }
  private async listar(mas = false) {
    const cursor = mas ? this.cursor() : null;
    const pagina = await this.api.get<Pagina<Postulacion>>('/postulaciones', {
      id_vacante: this.id, ...(cursor ? {cursor} : {}),
    });
    this.postulaciones.set(mas ? [...this.postulaciones(), ...pagina.items] : pagina.items);
    this.cursor.set(pagina.siguiente_cursor);
  }
  mas() { return this.ejecutar(() => this.listar(true)); }
}
