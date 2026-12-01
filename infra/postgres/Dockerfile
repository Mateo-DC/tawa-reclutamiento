# PostgreSQL 17 + pgBackRest (archivado continuo de WAL y respaldos cifrados).
FROM postgres:19
RUN apt-get update \
 && apt-get install -y --no-install-recommends pgbackrest \
 && rm -rf /var/lib/apt/lists/* \
 && mkdir -p /var/lib/pgbackrest /var/log/pgbackrest /tmp/pgbackrest \
 && chown -R postgres:postgres /var/lib/pgbackrest /var/log/pgbackrest /tmp/pgbackrest \
 && chmod 750 /var/lib/pgbackrest
