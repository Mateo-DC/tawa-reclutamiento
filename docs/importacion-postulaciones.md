# Importacion de postulaciones por archivo (Etapa 2)

`POST /api/v1/postulaciones/importar` (multipart: `archivo`, `id_vacante`, `id_portal`, `simular`). Roles: `admin` y el `reclutador` asignado a la vacante.
Plantilla de ejemplo: `GET /api/v1/postulaciones/plantilla`. **Flujo recomendado:** primero `simular=true` (valida y reporta sin guardar), luego importar.

## Formato
- `.csv` (UTF-8 o Windows-1252; delimitador `,` `;` o tabulador) o `.xlsx` (primera hoja). **No** se admiten `.xls` ni libros con macros.
- Maximos: **5 MB, 5 000 filas, 40 columnas**. La primera fila no vacia son los encabezados.
- Los encabezados se normalizan (minusculas, sin tildes) y se reconocen por sinonimos:

| Campo | Obligatorio | Sinonimos reconocidos (ejemplos) |
|---|---|---|
| `dni` | si | documento, documento_de_identidad, nro_documento |
| `nombre_completo` (o `nombres` + `apellidos`) | si | nombres_y_apellidos, apellidos_y_nombres, candidato |
| `correo` | no | email, e_mail, correo_electronico |
| `telefono` | no | celular, movil |
| `fecha_postulacion` | no | fecha, fecha_de_postulacion |
| extras no personales | no | `cargo_postulado`, `ciudad`, `expectativa_salarial`, `educacion`, `experiencia_anios` |

Las columnas no reconocidas se **ignoran y se informan** (`columnas_ignoradas`); no se guardan. **Supuesto pendiente:** los sinonimos son una aproximacion;
al disponer de un export real de Bumeran/Computrabajo se ajustan en `postulaciones/formatos.py` (`ALIAS_POR_PORTAL`).

## Reglas
- DNI: 8 digitos (Excel pierde ceros a la izquierda: 6-7 digitos se completan; otro largo es error de fila).
- **Candidato existente** (mismo DNI): se **reutiliza sin modificar** sus datos y solo se agrega la postulacion. **Nunca se fusiona ni se elimina nada.**
- **Correo que ya pertenece a otro candidato** (en la BD o en el mismo archivo con otro DNI): la fila se rechaza con `CORREO_DE_OTRO_CANDIDATO` para
  revision manual (la cola de revision y la deduplicacion difusa llegan en la Etapa 3).
- DNI repetido en el archivo: se omite la repeticion (`DNI_DUPLICADO_EN_ARCHIVO`). Ya postulado a esa vacante: se omite (`ya_postulados`): reimportar es idempotente.
- Correo/telefono/fecha invalidos: la fila se importa **sin ese dato** y se cuenta en `advertencias`.
- Importacion **parcial**: las filas validas se guardan aunque otras tengan error; el informe detalla `fila` y `codigo`, **sin reproducir valores** (pueden ser datos personales).
- Solo vacantes `publicada` o `en_proceso`; la primera postulacion pasa la vacante a `en_proceso`.
- Dos importaciones simultaneas con los mismos DNI: una puede responder `409 IMPORTACION_CONCURRENTE`; basta reintentar.

## Datos personales (RNF-04)
DNI y correo se guardan **cifrados** (AES-256-GCM) y se buscan por **indice ciego** (HMAC, clave `TAWA_CLAVE_INDICE`). `payload_origen` solo conserva las columnas no
personales de la lista blanca, la huella SHA-256 del archivo y el numero de fila. Los listados muestran el DNI enmascarado (`*****678`); `GET /candidatos/{id}/dni`
lo revela y **queda auditado**. El nombre del archivo no se guarda (solo su huella).

## Seguridad del archivo
Verificacion del contenido real (no solo la extension), limite de tamano descomprimido y de entradas (zip-bomb), rechazo de macros, formulas no evaluadas,
XML endurecido (defusedxml: sin bombas de entidades), lectura en un hilo aparte. Nginx limita el cuerpo a 10 MB. El archivo se procesa en memoria: no se escribe en disco.
