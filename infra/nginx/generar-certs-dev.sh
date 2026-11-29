#!/bin/sh
# Genera un certificado AUTOFIRMADO solo para desarrollo/pruebas. En produccion monte el certificado real
# (corporativo o Let's Encrypt) en infra/nginx/certs/{fullchain.pem,privkey.pem}.
set -eu
DIR="$(cd "$(dirname "$0")" && pwd)/certs"
CN="${1:-localhost}"
mkdir -p "$DIR"
if [ -f "$DIR/privkey.pem" ] && [ -z "${FORZAR:-}" ]; then echo "Ya existe $DIR/privkey.pem (use FORZAR=1 para regenerar)"; exit 0; fi
openssl req -x509 -newkey rsa:3072 -sha256 -days 365 -nodes \
  -keyout "$DIR/privkey.pem" -out "$DIR/fullchain.pem" \
  -subj "/CN=$CN/O=Tawa Consulting (DESARROLLO)" -addext "subjectAltName=DNS:$CN,DNS:localhost,IP:127.0.0.1"
chmod 600 "$DIR/privkey.pem"
echo "Certificado de desarrollo generado en $DIR"
