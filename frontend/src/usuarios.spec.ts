import { TestBed } from '@angular/core/testing';
import { Api } from './api';
import { Usuarios } from './usuarios';

describe('Alta de usuarios', () => {
  it('valida los datos del rol seleccionado al cambiar de reclutador a cliente', async () => {
    TestBed.configureTestingModule({
      providers: [{provide: Api, useValue: {listado: async () => []}}],
    });
    const fixture = TestBed.createComponent(Usuarios);
    const pantalla = fixture.componentInstance;
    fixture.detectChanges();
    await fixture.whenStable();

    pantalla.form.patchValue({correo: 'demo@example.com', clave: 'una frase de prueba'});
    expect(pantalla.formInvalido()).toBe(true);
    pantalla.form.controls.nombres.setValue('Reclutadora Demo');
    expect(pantalla.formInvalido()).toBe(false);

    pantalla.form.patchValue({rol: 'cliente', nombres: ''});
    fixture.detectChanges();
    expect(pantalla.formInvalido()).toBe(true);
    pantalla.form.controls.id_cliente.setValue('empresa-demo');
    expect(pantalla.formInvalido()).toBe(false);
  });
});
