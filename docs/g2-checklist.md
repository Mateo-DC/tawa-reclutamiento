# Puerta G2 — lista de verificacion (Etapa 2: Gestion de vacantes)
Criterios de la seccion 12: **100 % de los casos de PN-01 · cobertura >= 80 % en SV-01 · OpenAPI v1** (+ UI de vacantes e importacion por archivo).
Estado: ✅ demostrado · 🟡 parcial · ⬜ pendiente. **Etapa 2 implementada (E1–E8).** La aceptación formal de G2 queda a cargo del equipo.

## Casos de PN-01 (registrar y publicar una vacante) y su prueba
| Caso | Prueba | Estado |
|---|---|---|
| Reclutador crea vacante en borrador, asignada a si mismo | `test_reclutador_crea_vacante_asignada_a_si_mismo` | ✅ |
| Admin crea indicando reclutador; un reclutador no asigna a otro | `test_admin_debe_indicar_reclutador_y_solo_el_admin_asigna_a_otro` | ✅ |
| Cliente/reclutador inexistente o inactivo se rechaza | `test_crear_valida_cliente_y_reclutador` | ✅ |
| Datos invalidos rechazados | `test_crear_rechaza_datos_invalidos[*]` | ✅ |
| Edicion con control de version; sin pisar cambios ajenos | `test_editar_exige_version_vigente`, `test_la_edicion_espera_al_bloqueo_...` | ✅ |
| Reasignacion (solo admin) y su efecto en la visibilidad | `test_reasignar_reclutador_solo_admin_...` | ✅ |
| Publicar valida datos obligatorios; solo desde borrador; cliente activo | `test_publicar_valida_datos_obligatorios`, `test_publicar_rechaza_...` | ✅ |
| Retirar solo sin postulaciones | `test_retirar_solo_sin_postulaciones` | ✅ |
| Cerrar con motivo desde cualquier estado no terminal; cerrada inmutable | `test_cerrar_desde_cualquier_estado_no_terminal[*]`, `test_vacante_cerrada_es_inmutable` | ✅ |
| Aislamiento por rol/cliente (reclutador, cliente, admin) | `test_matriz_de_visibilidad`, `test_los_filtros_no_amplian_...` | ✅ |
| El rol cliente no modifica nada | `test_el_rol_cliente_no_puede_modificar_vacantes` | ✅ |
| Listado: filtros, busqueda, cursor | `test_listado_filtros_y_cursor` | ✅ |
| Auditoria de cada transicion sin datos personales | `test_auditoria_de_transiciones_sin_datos_personales` | ✅ |
| Publicación en ≤ 3 pasos desde la interfaz | Nueva vacante → Guardar borrador → Publicar en el portal | ✅ |

## Criterios
| Criterio | Estado | Evidencia |
|---|---|---|
| 100 % casos PN-01 (API) | ✅ | tabla anterior; los 16 pares de transiciones se prueban exhaustivamente |
| Cobertura >= 80 % en SV-01 | ✅ | vacantes 97 %, clientes 94 % (total 97 %); salvaguardas verificadas por mutacion |
| OpenAPI v1 | ✅ | `docs/contratos/openapi.json` (28 rutas, `info.version: 1.0.0`); `test_contrato.py` |
| UI de vacantes e importación | ✅ | Angular 22.3: [recorrido de demostración](demo-soa.md) |
| Importar 1 000 postulaciones <= 2 min | ✅ | `evidencias/etapa2/rendimiento-importacion.txt` (0,5 s en el entorno de pruebas) |

## Pendiente de decision/insumos (no bloquea el codigo)
Export real de Bumeran/Computrabajo para ajustar sinonimos · plazo de retencion de datos de candidatos · guia de marca para la interfaz · custodia de `TAWA_CLAVE_INDICE`.

## Verificación de esta entrega

- Suite con PostgreSQL 17.12: 254 pruebas superadas y 97 % de cobertura total.
- Frontend: lint, cuatro pruebas de sesión, guards y alta de usuarios, compilación y auditoría npm sin hallazgos.
- Chromium con la SPA compilada, FastAPI, PostgreSQL 17 y el servidor SOAP local: enrolamiento MFA, alta de empresa y usuarios, publicación en tres acciones, difusión con referencia repetible, simulación de CSV, importación y vista cliente. La ejecución automatizada de la publicación tomó 423 ms en la prueba local.
- `docker compose config -q` valida la definición de servicios. En Nginx 1.26.3 pasaron las 25 comprobaciones de sintaxis, TLS, cabeceras, límites y rutas SPA.
- Pendientes de aceptación: arranque de la pila Docker completa y comprobación del tiempo de publicación con usuarios.
