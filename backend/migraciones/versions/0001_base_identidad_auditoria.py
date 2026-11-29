"""Base: usuario, reclutador, auditoria (solo insercion)

Revision ID: 0001
Revises:
Trazabilidad: RNF-03, RNF-04, PA-04
"""

import os

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute(
        "CREATE EXTENSION IF NOT EXISTS pg_trgm"
    )  # lo usara la deduplicacion (Etapa 3)

    op.create_table(
        "usuario",
        sa.Column(
            "id_usuario",
            pg.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("correo", sa.String(254), nullable=False),
        sa.Column("hash_clave", sa.String(255), nullable=False),
        sa.Column("rol", sa.String(20), nullable=False),
        sa.Column(
            "activo", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "intentos_fallidos",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("bloqueado_hasta", sa.DateTime(timezone=True)),
        sa.Column(
            "mfa_activo", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("secreto_mfa", sa.LargeBinary()),
        sa.Column("id_cliente", pg.UUID(as_uuid=True)),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id_usuario", name=op.f("pk_usuario")),
        sa.UniqueConstraint("correo", name=op.f("uq_usuario_correo")),
        sa.CheckConstraint(
            "rol IN ('admin','reclutador','cliente')",
            name=op.f("ck_usuario_rol_valido"),
        ),
        sa.CheckConstraint(
            "correo = lower(correo)", name=op.f("ck_usuario_correo_normalizado")
        ),
        sa.CheckConstraint(
            "intentos_fallidos >= 0", name=op.f("ck_usuario_intentos_no_negativos")
        ),
    )

    op.create_table(
        "reclutador",
        sa.Column(
            "id_reclutador",
            pg.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("id_usuario", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("nombres", sa.String(120), nullable=False),
        sa.Column("cargo", sa.String(80)),
        sa.PrimaryKeyConstraint("id_reclutador", name=op.f("pk_reclutador")),
        sa.UniqueConstraint("id_usuario", name=op.f("uq_reclutador_id_usuario")),
        sa.ForeignKeyConstraint(
            ["id_usuario"],
            ["usuario.id_usuario"],
            ondelete="CASCADE",
            name=op.f("fk_reclutador_id_usuario_usuario"),
        ),
    )

    op.create_table(
        "auditoria",
        sa.Column(
            "id_evento", sa.BigInteger(), sa.Identity(always=True), nullable=False
        ),
        sa.Column("id_usuario", pg.UUID(as_uuid=True)),
        sa.Column("accion", sa.String(80), nullable=False),
        sa.Column("entidad", sa.String(60), nullable=False),
        sa.Column("id_entidad", sa.String(64)),
        sa.Column(
            "fecha_hora",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("ip_origen", pg.INET()),
        sa.Column("correlacion_id", sa.String(64)),
        sa.Column("detalle", pg.JSONB()),
        sa.PrimaryKeyConstraint("id_evento", name=op.f("pk_auditoria")),
        sa.ForeignKeyConstraint(
            ["id_usuario"],
            ["usuario.id_usuario"],
            ondelete="RESTRICT",
            name=op.f("fk_auditoria_id_usuario_usuario"),
        ),
    )
    op.create_index(op.f("ix_auditoria_id_usuario"), "auditoria", ["id_usuario"])
    op.create_index(op.f("ix_auditoria_fecha_hora"), "auditoria", ["fecha_hora"])

    # --- Inmutabilidad de la auditoria: defensa en dos capas ---
    op.execute("""
        CREATE FUNCTION auditoria_bloquear_modificacion() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'La tabla auditoria es de solo insercion (operacion % rechazada)', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END $$;
    """)
    op.execute("""
        CREATE TRIGGER trg_auditoria_solo_insercion
        BEFORE UPDATE OR DELETE ON auditoria
        FOR EACH ROW EXECUTE FUNCTION auditoria_bloquear_modificacion();
    """)
    op.execute("""
        CREATE TRIGGER trg_auditoria_sin_truncate
        BEFORE TRUNCATE ON auditoria
        FOR EACH STATEMENT EXECUTE FUNCTION auditoria_bloquear_modificacion();
    """)

    # --- Privilegios minimos del rol de la aplicacion (si existe; lo crea infra/postgres/init) ---
    rol = os.environ.get("TAWA_BD_ROL_APP", "tawa_app")
    if not rol.replace("_", "").isalnum():
        raise RuntimeError("TAWA_BD_ROL_APP invalido")
    op.execute(f"""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{rol}') THEN
                GRANT USAGE ON SCHEMA public TO {rol};
                GRANT SELECT, INSERT, UPDATE, DELETE ON usuario, reclutador TO {rol};
                REVOKE ALL ON auditoria FROM {rol};
                GRANT SELECT, INSERT ON auditoria TO {rol};
                GRANT USAGE ON SEQUENCE auditoria_id_evento_seq TO {rol};
            END IF;
        END $$;
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_auditoria_sin_truncate ON auditoria")
    op.execute("DROP TRIGGER IF EXISTS trg_auditoria_solo_insercion ON auditoria")
    op.drop_table("auditoria")
    op.execute("DROP FUNCTION IF EXISTS auditoria_bloquear_modificacion()")
    op.drop_table("reclutador")
    op.drop_table("usuario")
