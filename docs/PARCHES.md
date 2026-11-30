# Convencion de actualizaciones por parche

Las entregas posteriores al bloque 1 llegan como archivos `.patch` en formato `git diff` **sin commits internos**
(no `git format-patch`): solo cambios de contenido, base = estado actual de tu arbol.

```bash
git apply --check NNNN-descripcion.patch    # simulacion: no modifica nada
git apply --index NNNN-descripcion.patch    # aplica y deja los cambios en el area de preparacion
# luego haces TU commit con TU mensaje
```
- Numeracion correlativa; cada parche indica la base que espera (ultimo parche aplicado).
- Incluye archivos nuevos y borrados; los binarios no se envian (se regeneran con scripts).
- Si modificaste archivos localmente, avisa: el parche siguiente se calcula sobre tu version.
- Todo parche trae su prueba, y actualiza `CHANGELOG.md` y `docs/trazabilidad.md`.

## 0004-etapa2-demo-soa.patch

Base esperada: Etapa 2 backend (`0adbc68` en el repositorio entregado). Si el árbol proviene del ZIP con terminaciones CRLF, usa `git -c core.autocrlf=true apply --check 0004-etapa2-demo-soa.patch` y luego `git -c core.autocrlf=true apply 0004-etapa2-demo-soa.patch`. Puedes revisar los cambios con `git diff` y preparar tu propio commit.

## 0005-semilla-demo-seguimiento.patch

Base esperada: proyecto con `0004-etapa2-demo-soa.patch` aplicado. Revisa con `git apply --check 0005-semilla-demo-seguimiento.patch` y luego aplica con `git apply 0005-semilla-demo-seguimiento.patch`. En un árbol CRLF usa `git -c core.autocrlf=true apply`.
