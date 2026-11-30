#!/usr/bin/env bash
# shellcheck disable=SC2034  # variables usadas dentro de cadenas evaluadas por chk()
# Verifica la configuracion de Nginx con un nginx local y un upstream falso (sin Docker).
# Requiere: nginx, openssl, curl, python3, envsubst.   Uso: infra/nginx/probar-nginx.sh
set -uo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
T="$(mktemp -d)"; PUP=18000; PH=18080; PS=18443; FALLAS=0; NGPID=; UPPID=
trap 'kill "$NGPID" "$UPPID" 2>/dev/null; rm -rf "$T"' EXIT
ok()  { printf 'OK     %s\n' "$1"; }
mal() { printf 'FALLA  %s\n' "$1"; FALLAS=$((FALLAS+1)); }
chk() { if eval "$2"; then ok "$1"; else mal "$1"; fi; }

# --- render de plantillas y adaptacion de rutas/puertos a un entorno sin root ---
export NGINX_HSTS_MAX_AGE=31536000 NGINX_PUERTO_HTTPS=$PS NGINX_SERVER_NAME=localhost
mkdir -p "$T/conf.d/snippets" "$T/certs" "$T/html" "$T/tmp"
for f in "$AQUI"/templates/*.template "$AQUI"/templates/snippets/*.template; do
  rel="${f#"$AQUI"/templates/}"; envsubst '${NGINX_HSTS_MAX_AGE} ${NGINX_PUERTO_HTTPS} ${NGINX_SERVER_NAME}' < "$f" > "$T/conf.d/${rel%.template}"
done
openssl req -x509 -newkey rsa:2048 -sha256 -days 2 -nodes -keyout "$T/certs/privkey.pem" -out "$T/certs/fullchain.pem" \
  -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" 2>/dev/null
echo "<h1>spa</h1>" > "$T/html/index.html"; chmod 755 "$T" "$T/html"; chmod 644 "$T/html/index.html"
sed -e "s#/etc/nginx/conf.d#$T/conf.d#g" -e "s#/etc/nginx/certs#$T/certs#g" -e "s#/usr/share/nginx/html#$T/html#g" \
    -e "s#api-core:8000#127.0.0.1:$PUP#" -e "s#listen 80;#listen $PH;#" -e "s#listen 443 ssl;#listen $PS ssl;#" \
    -e "s#/dev/stdout#$T/acceso.log#g" -e "s#/dev/stderr#$T/error.log#g" -i "$T/conf.d/default.conf" "$T/conf.d/snippets/"*.conf
cat > "$T/nginx.conf" <<NG
worker_processes 1; pid $T/nginx.pid; error_log $T/error.log warn;
events { worker_connections 256; }
http { include /etc/nginx/mime.types; server_tokens off; client_max_body_size 10m;
  client_body_temp_path $T/tmp/b; proxy_temp_path $T/tmp/p; fastcgi_temp_path $T/tmp/f; uwsgi_temp_path $T/tmp/u; scgi_temp_path $T/tmp/s;
  include $T/conf.d/*.conf; }
NG
# http2 on; exige nginx >= 1.25.1 (la imagen de produccion es 1.27): en versiones anteriores solo se omite en esta prueba
VER=$(nginx -v 2>&1 | sed -E 's#.*/([0-9]+)\.([0-9]+)\.([0-9]+).*#\1 \2 \3#'); read -r MA MI PA <<<"$VER"
if (( MA*10000 + MI*100 + PA < 12501 )); then sed -i 's#^ *http2 on;##' "$T/conf.d/default.conf"; echo "AVISO  nginx $MA.$MI.$PA < 1.25.1: se omite 'http2 on;' en esta prueba"; fi
nginx -t -c "$T/nginx.conf" 2>"$T/t.txt" && ok "nginx -t: sintaxis valida" || { mal "nginx -t"; cat "$T/t.txt"; exit 1; }

# --- upstream falso: devuelve en JSON las cabeceras recibidas ---
python3 - "$PUP" > "$T/up.log" 2>&1 <<'PY' &
import json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
class H(BaseHTTPRequestHandler):
    def _r(self):
        n = int(self.headers.get("Content-Length") or 0); self.rfile.read(n)
        cuerpo = json.dumps({"ruta": self.path, "cab": {k.lower(): v for k, v in self.headers.items()}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo))); self.end_headers(); self.wfile.write(cuerpo)
    do_GET = do_POST = _r
    def log_message(self, *a): pass
ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
PY
UPPID=$!
nginx -c "$T/nginx.conf" & NGPID=$!
for _ in $(seq 20); do curl -ksf "https://127.0.0.1:$PS/" >/dev/null && break; sleep 0.3; done
NGPID=$(cat "$T/nginx.pid" 2>/dev/null || echo "$NGPID")
S="https://localhost:$PS"; C="curl -sk --resolve localhost:$PS:127.0.0.1"

# --- HTTP -> HTTPS ---
R=$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' "http://127.0.0.1:$PH/api/v1/salud" -H 'Host: localhost')
chk "HTTP redirige a HTTPS (301)" '[[ "$R" == "301 https://localhost:'$PS'/api/v1/salud" ]]'

# --- TLS: 1.2 y 1.3 aceptados; 1.1 y 1.0 rechazados ---
L="openssl s_client -connect 127.0.0.1:$PS -servername localhost"
T13=$($L -tls1_3 </dev/null 2>&1); T12=$($L -tls1_2 </dev/null 2>&1)
T11=$($L -tls1_1 -cipher 'DEFAULT:@SECLEVEL=0' </dev/null 2>&1); T10=$($L -tls1 -cipher 'DEFAULT:@SECLEVEL=0' </dev/null 2>&1)
chk "TLS 1.3 aceptado" 'grep -q "New, TLSv1.3, Cipher is" <<<"$T13"'
chk "TLS 1.2 aceptado" 'grep -q "New, TLSv1.2, Cipher is" <<<"$T12"'
chk "TLS 1.1 rechazado" '! grep -q "Cipher is [A-Z]" <<<"$T11"'
chk "TLS 1.0 rechazado" '! grep -q "Cipher is [A-Z]" <<<"$T10"'

# --- cabeceras de seguridad ---
H=$($C -sI "$S/api/v1/salud")
for h in 'strict-transport-security: max-age=31536000' 'x-content-type-options: nosniff' 'x-frame-options: DENY' 'referrer-policy: no-referrer' "content-security-policy: default-src 'self'"; do
  chk "cabecera $h" "grep -qi \"^$h\" <<<\"\$H\""
done
chk "no revela version de Nginx" '! grep -qiE "^server: nginx/" <<<"$H"'
D=$($C -sI "$S/api/v1/docs")
chk "Swagger UI: CSP permite jsDelivr solo aqui" 'grep -qi "cdn.jsdelivr.net" <<<"$D" && ! grep -qi "cdn.jsdelivr.net" <<<"$H"'
chk "Swagger UI conserva HSTS (snippet reincluido)" 'grep -qi "^strict-transport-security" <<<"$D"'

# --- /metrics no expuesto; cabeceras de proxy ---
chk "/metrics -> 404 sin llegar al upstream" '[[ "$($C -o /dev/null -w "%{http_code}" "$S/metrics")" == 404 ]]'
J=$($C "$S/api/v1/salud" -H 'X-Forwarded-For: 6.6.6.6' -H 'X-Correlation-ID: <script>')
chk "X-Forwarded-For del cliente se sobrescribe" 'grep -q "\"x-forwarded-for\": \"127.0.0.1\"" <<<"$J"'
chk "correlacion invalida se reemplaza por un id generado" '! grep -q "<script>" <<<"$J" && grep -Eq "\"x-correlation-id\": \"[0-9a-f]{32}\"" <<<"$J"'
J2=$($C "$S/api/v1/salud" -H 'X-Correlation-ID: abc-12345678')
chk "correlacion valida se conserva" 'grep -q "\"x-correlation-id\": \"abc-12345678\"" <<<"$J2"'

# --- limite de peticiones en /auth (30/min, rafaga 10) y no en trafico normal ---
CODES=$(for _ in $(seq 60); do $C -o /dev/null -w '%{http_code}\n' -X POST "$S/api/v1/auth/login" -d '{}'; done | sort | uniq -c | tr '\n' ' ')
chk "auth: ráfaga excesiva -> 429 ($CODES)" 'grep -q "429" <<<"$CODES" && grep -q "200" <<<"$CODES"'
B=$($C -si -X POST "$S/api/v1/auth/login" -d '{}')
chk "429 en formato uniforme {codigo,mensaje,detalle} con Retry-After" 'grep -q "\"codigo\":\"DEMASIADAS_SOLICITUDES\"" <<<"$B" && grep -qi "^retry-after: 60" <<<"$B" && grep -qi "^strict-transport" <<<"$B"'
N429=$(for _ in $(seq 30); do $C -o /dev/null -w '%{http_code}\n' "$S/api/v1/salud"; done | grep -c 429 || true)
chk "trafico normal de la API no se limita (0 de 30 con 429)" '[[ "$N429" == 0 ]]'
SPA=$($C -s "$S/")
chk "SPA servida en /" 'grep -q "<h1>spa</h1>" <<<"$SPA"'
RUTA_SPA=$($C -s "$S/vacantes/demo")
chk "SPA: acceso directo a ruta Angular" '[[ "$RUTA_SPA" == "$SPA" ]]'
SPA_HEADERS=$($C -sI "$S/vacantes/demo")
chk "SPA: CSP compatible con la etiqueta base y estilos Material" 'grep -qi "base-uri.*self" <<<"$SPA_HEADERS" && grep -qi "style-src.*unsafe-inline" <<<"$SPA_HEADERS" && ! grep -qi "script-src.*unsafe-inline" <<<"$SPA_HEADERS"'
chk "SPA conserva HSTS y evita caché obsoleta de index.html" 'grep -qi "^strict-transport-security" <<<"$SPA_HEADERS" && grep -qi "^cache-control: no-cache" <<<"$SPA_HEADERS"'

echo; [[ $FALLAS -eq 0 ]] && echo "TODAS LAS VERIFICACIONES PASARON" || echo "$FALLAS verificacion(es) fallaron"
exit "$FALLAS"
