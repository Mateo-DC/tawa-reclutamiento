# Demostración local de reclutamiento y SOA

Usa datos ficticios. La difusión SOAP se simula y la importación consume archivos manuales. El perfil de administración usa el MFA de la API.

## Arranque

1. Si es una instalación nueva, copia `infra/.env.example` a `infra/.env` y completa los secretos con los formatos indicados en el archivo. Si ya tienes la API en Compose, conserva tu `.env`, tus claves y los volúmenes.
2. Ejecuta `make levantar` desde la raíz. En Windows puedes usar Git Bash o WSL, ejecutar `bash infra/nginx/generar-certs-dev.sh` y luego `docker compose -f infra/docker-compose.yml --env-file infra/.env up -d --build`.
3. Si aún no tienes administrador, créalo con el comando de la sección **Arranque (desarrollo)** del [README](../README.md). Abre [el portal](https://localhost:8443/) y confía en el certificado de desarrollo de tu instalación.
4. Ingresa como administrador. Si es el primer acceso, registra la clave Base32 en tu aplicación TOTP, verifica el código y guarda los códigos de recuperación que aparecen.

## Datos listos para probar

Con el parche aplicado, carga el escenario desde la raíz del repositorio:

```bash
docker compose -f infra/docker-compose.yml --env-file infra/.env run --rm --build sembrar-demo
```

El comando funciona con `TAWA_ENTORNO=desarrollo`. Si quieres fijar las claves iniciales, añade estos nombres a tu `infra/.env` y asigna a cada uno una contraseña distinta de al menos 12 caracteres. En blanco, se genera una clave aleatoria por cuenta y se muestra en la terminal al crearla.

| Correo | Rol | Variable de clave inicial |
|---|---|---|
| `admin@demo.example.org` | Administrador con TOTP | `TAWA_DEMO_ADMIN_CLAVE` |
| `reclutador-a@demo.example.org` | Reclutador de Horizonte | `TAWA_DEMO_RECLUTADOR_A_CLAVE` |
| `reclutador-b@demo.example.org` | Reclutador de Vértice | `TAWA_DEMO_RECLUTADOR_B_CLAVE` |
| `cliente-a@demo.example.org` | Cliente de Horizonte | `TAWA_DEMO_CLIENTE_A_CLAVE` |
| `cliente-b@demo.example.org` | Cliente de Vértice | `TAWA_DEMO_CLIENTE_B_CLAVE` |

El comando añade dos empresas, una vacante por cada estado y tres postulaciones ficticias en **[Demo] Especialista de datos**. Puedes repetirlo sobre el mismo volumen. Conserva contraseñas, MFA y cambios posteriores en los registros existentes. Las claves del `.env` se usan únicamente al dar de alta la cuenta. Si encuentra un conflicto, revierte la carga completa.

Entra con el reclutador A, abre **[Demo] Especialista de datos** y usa **Cambiar etapa** en una postulación. El flujo avanza de recibida a preseleccionada, entrevista, finalista y seleccionada. Puedes descartar antes de seleccionar. La API registra cada transición y rechaza cambios fuera del alcance del reclutador, con etapas desactualizadas o en vacantes cerradas. Comprueba el aislamiento entrando luego con el reclutador B o con cualquiera de las dos cuentas cliente.

## Recorrido desde cero

1. En **Clientes**, registra una empresa de prueba. Puedes usar el RUC de ejemplo `20100070970` en la base de desarrollo.
2. En **Usuarios**, crea un reclutador. Para probar la vista de solo lectura, crea también un usuario cliente vinculado a la empresa.
3. En **Vacantes**, pulsa **Nueva vacante**. Selecciona empresa y reclutador e indica cargo, ubicación y una descripción de al menos 30 caracteres. Pulsa **Guardar borrador** y después **Publicar en el portal**.
4. Pulsa **Simular difusión**. Guarda la referencia de respuesta y repite la operación. La misma versión de la vacante devuelve la misma referencia. Consulta la correlación y la referencia en los logs:

   ```bash
   docker compose -f infra/docker-compose.yml --env-file infra/.env logs --since 10m api-core soap-workin
   ```

5. Descarga la **plantilla CSV**, elige un origen, carga el archivo y pulsa **Validar archivo**. Revisa el informe y pulsa **Importar**. La primera postulación cambia la vacante a **En proceso** y aparece en el listado con DNI enmascarado.
6. Cierra sesión e ingresa como usuario cliente. Comprueba la lectura de las vacantes de su empresa. El servidor aplica el aislamiento y los permisos independientemente de las opciones visibles en la SPA.

## Límite entre servicios

```mermaid
sequenceDiagram
    participant UI as Angular
    participant REST as API de vacantes
    participant BD as PostgreSQL
    participant SOAP as Adaptador SOAP
    UI->>REST: POST difusión de prueba
    REST->>BD: Verificar rol, visibilidad y estado
    REST->>SOAP: PublicarVacante (SOAP 1.1)
    SOAP-->>REST: Referencia simulada
    REST-->>UI: Referencia JSON
```

Angular consume `/api/v1` mediante Nginx. FastAPI reúne los módulos REST de identidad, clientes, vacantes e importación y verifica las reglas de negocio. El adaptador SOAP corre en un contenedor separado, en una red interna que comparte con `api-core`. Su contrato usa el espacio de nombres `urn:tawa:workin:demo:v1` y la operación `PublicarVacante` con `idVacante`, `version` y `cargo`. Devuelve `PublicarVacanteResponse/referencia`. Con el adaptador detenido, el flujo de difusión responde con HTTP 502 y la publicación local sigue disponible.

La sesión de Angular reside en memoria. Recargar la página requiere volver a iniciar sesión. El simulador puede deshabilitarse con `TAWA_SOAP_DEMO_URL=`; la API habilita su uso en el entorno `desarrollo`.

La compatibilidad con exportaciones reales de portales requiere archivos de muestra. La línea base conserva el aplazamiento de la gestión de CV y la deduplicación difusa a SV-03, y requiere una política de conservación antes de automatizar el borrado. Consulta [ADR-004](adr/004-datos-personales-vacantes-e-importacion.md).
