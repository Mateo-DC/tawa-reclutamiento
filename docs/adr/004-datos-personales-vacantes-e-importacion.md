# ADR-004: Datos personales de candidatos, vacantes e importacion
Estado: aprobada con la confirmacion de la Etapa 2 · Trazabilidad: RF-01, RF-03, RNF-04, PA-03, PA-04

1. **DNI y correo cifrados con indice ciego.** `UK dni (cifrado)` es imposible con AES-GCM (nonce aleatorio), asi que: `dni_cifrado` + `dni_indice`
   (HMAC-SHA256 con clave propia). Igual para el correo. AAD = id del candidato: un valor copiado a otra fila no descifra.
   Riesgo aceptado y documentado: BD + clave de indice juntas permiten recuperar DNI por fuerza bruta (8 digitos); por eso la clave es distinta y se custodia aparte.
2. **Minimizacion:** listados con DNI enmascarado; el DNI completo solo por un endpoint auditado y restringido. `payload_origen` con lista blanca de columnas
   no personales. Telefono y nombre quedan en claro (necesarios para busqueda y, en la Etapa 3, para deduplicacion con `pg_trgm`); se revisara si la politica de retencion lo exige.
3. **Importacion sin deduplicacion difusa:** DNI exacto => se reutiliza el candidato (jamas se modifica ni fusiona); correo ajeno => rechazo para revision manual.
4. **Estados de vacante** (`borrador -> publicada -> en_proceso -> cerrada`) como funcion pura probada exhaustivamente; `retirar` solo sin postulaciones;
   `cerrada` terminal; la primera postulacion abre el proceso. Una restriccion CHECK en BD impide cerrar sin fecha y motivo aunque se omita la API.
5. **Concurrencia optimista:** `version` obligatoria en PATCH + `SELECT ... FOR UPDATE`; probado de forma determinista (no con carreras).
6. **Visibilidad:** reclutador = asignadas; cliente = las de su empresa sin borradores; lo no visible responde **404** (indistinguible de inexistente).
   Los filtros se componen con la visibilidad, nunca la amplian. Un usuario `cliente` pertenece a UNA empresa (CHECK + FK).
7. **Portal `Carga manual`** sembrado junto a Bumeran y Computrabajo, para postulaciones que no vienen de un portal. Los tres son tipo `archivo` hasta la Etapa 3.
8. **Cierre de vacante** implementado de forma basica en SV-01 (motivo obligatorio); SV-05 lo ampliara en la Etapa 4 (finalistas, decision del cliente).
9. **Pendiente:** retencion (`conservar_hasta` existe, sin borrado programado: falta el plazo), CV cifrado (columna lista, sin endpoint hasta SV-03),
   rotacion de claves, ajuste de sinonimos con exports reales.
