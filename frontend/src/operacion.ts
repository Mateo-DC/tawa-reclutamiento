import { signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { AbstractControl } from '@angular/forms';
import { map } from 'rxjs';
import { mensaje } from './api';

export class Operacion {
  readonly ocupado = signal(false);
  readonly error = signal('');
  readonly aviso = signal('');

  async ejecutar(accion: () => Promise<void>) {
    if (this.ocupado()) return;
    this.ocupado.set(true);
    this.error.set('');
    this.aviso.set('');
    try { await accion(); }
    catch (error) { this.error.set(mensaje(error)); }
    finally { this.ocupado.set(false); }
  }
}

export function invalido(control: AbstractControl) {
  return toSignal(control.statusChanges.pipe(map(status => status !== 'VALID')), {initialValue: !control.valid});
}
