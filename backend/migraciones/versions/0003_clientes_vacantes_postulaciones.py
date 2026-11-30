"""Etapa 2: cliente, vacante, portal_origen, candidato, postulacion; FK usuario.id_cliente

Revision ID: 0003
Revises: 0002
Trazabilidad: RF-01 (SV-01), RF-03 (parcial), RNF-04 (DNI/correo cifrados con indice ciego)
"""
import os

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLAS_APP = ("cliente", "vacante", "portal_origen", "candidato", "postulacion")


def upgrade() -> None:
    op.create_table(
        "cliente",
        sa.Column("id_cliente", pg.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("razon_social", sa.String(200), nullable=False),
        sa.Column("ruc", sa.String(11), nullable=False),
        sa.Column("contacto", sa.String(300)),
        sa.Column("activo", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id_cliente", name=op.f("pk_cliente")),
        sa.UniqueConstraint("ruc", name=op.f("uq_cliente_ruc")),
        sa.CheckConstraint("ruc ~ '^[0-9]{11}$'", name=op.f("ck_cliente_ruc_formato")),
    )

    # usuario.id_cliente: antes era una columna suelta (no habia tabla cliente). Cualquier valor previo es huerfano.
    op.execute("UPDATE usuario SET id_cliente = NULL WHERE id_cliente IS NOT NULL")
    op.execute("UPDATE usuario SET activo = false WHERE rol = 'cliente'")  # sin empresa asignada no pueden operar
    op.create_foreign_key(
        op.f("fk_usuario_id_cliente_cliente"), "usuario", "cliente", ["id_cliente"], ["id_cliente"], ondelete="RESTRICT"
    )
    op.create_index(op.f("ix_usuario_id_cliente"), "usuario", ["id_cliente"])
    huerfanos = op.get_bind().execute(sa.text("SELECT count(*) FROM usuario WHERE rol = 'cliente'")).scalar_one()
    # Si hay usuarios `cliente` previos (solo posible en desarrollo) se valida solo hacia adelante.
    op.execute(
        "ALTER TABLE usuario ADD CONSTRAINT ck_usuario_cliente_coherente "
        "CHECK ((rol = 'cliente') = (id_cliente IS NOT NULL))" + (" NOT VALID" if huerfanos else "")
    )

    op.create_table(
        "portal_origen",
        sa.Column("id_portal", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("nombre", sa.String(80), nullable=False),
        sa.Column("tipo", sa.String(10), nullable=False),
        sa.Column("activo", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.PrimaryKeyConstraint("id_portal", name=op.f("pk_portal_origen")),
        sa.UniqueConstraint("nombre", name=op.f("uq_portal_origen_nombre")),
        sa.CheckConstraint("tipo IN ('API','archivo')", name=op.f("ck_portal_origen_tipo_valido")),
    )
    op.execute(
        "INSERT INTO portal_origen (nombre, tipo) VALUES ('Bumeran','archivo'), ('Computrabajo','archivo'),"
        " ('Carga manual','archivo')"
    )

    op.create_table(
        "vacante",
        sa.Column("id_vacante", pg.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("id_cliente", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("id_reclutador", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("cargo", sa.String(150), nullable=False),
        sa.Column("descripcion", sa.Text()),
        sa.Column("ubicacion", sa.String(120)),
        sa.Column("numero_posiciones", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("estado", sa.String(20), server_default=sa.text("'borrador'"), nullable=False),
        sa.Column("fecha", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("fecha_publicacion", sa.DateTime(timezone=True)),
        sa.Column("fecha_cierre", sa.DateTime(timezone=True)),
        sa.Column("motivo_cierre", sa.String(500)),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id_vacante", name=op.f("pk_vacante")),
        sa.ForeignKeyConstraint(["id_cliente"], ["cliente.id_cliente"], ondelete="RESTRICT",
                                name=op.f("fk_vacante_id_cliente_cliente")),
        sa.ForeignKeyConstraint(["id_reclutador"], ["reclutador.id_reclutador"], ondelete="RESTRICT",
                                name=op.f("fk_vacante_id_reclutador_reclutador")),
        sa.CheckConstraint("estado IN ('borrador','publicada','en_proceso','cerrada')",
                           name=op.f("ck_vacante_estado_valido")),
        sa.CheckConstraint("numero_posiciones >= 1", name=op.f("ck_vacante_posiciones_positivas")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_vacante_version_positiva")),
        sa.CheckConstraint(
            "(estado = 'cerrada' AND fecha_cierre IS NOT NULL AND motivo_cierre IS NOT NULL)"
            " OR (estado <> 'cerrada' AND fecha_cierre IS NULL)",
            name=op.f("ck_vacante_cierre_coherente"),
        ),
    )
    op.create_index(op.f("ix_vacante_id_cliente"), "vacante", ["id_cliente"])
    op.create_index(op.f("ix_vacante_id_reclutador"), "vacante", ["id_reclutador"])
    op.create_index(op.f("ix_vacante_estado"), "vacante", ["estado"])
    op.create_index("ix_vacante_fecha_id", "vacante", ["fecha", "id_vacante"])

    op.create_table(
        "candidato",
        sa.Column("id_candidato", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre_completo", sa.String(200), nullable=False),
        sa.Column("dni_cifrado", sa.LargeBinary(), nullable=False),
        sa.Column("dni_indice", sa.String(64), nullable=False),
        sa.Column("correo_cifrado", sa.LargeBinary()),
        sa.Column("correo_indice", sa.String(64)),
        sa.Column("telefono", sa.String(30)),
        sa.Column("cv_cifrado", sa.LargeBinary()),
        sa.Column("cv_nombre", sa.String(200)),
        sa.Column("cv_tipo", sa.String(100)),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("conservar_hasta", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id_candidato", name=op.f("pk_candidato")),
        sa.UniqueConstraint("dni_indice", name=op.f("uq_candidato_dni_indice")),
        sa.UniqueConstraint("correo_indice", name=op.f("uq_candidato_correo_indice")),
    )
    op.create_index(
        "ix_candidato_nombre_trgm", "candidato", ["nombre_completo"],
        postgresql_using="gin", postgresql_ops={"nombre_completo": "gin_trgm_ops"},
    )

    op.create_table(
        "postulacion",
        sa.Column("id_postulacion", pg.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("id_vacante", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("id_candidato", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("id_portal", sa.Integer(), nullable=False),
        sa.Column("estado", sa.String(20), server_default=sa.text("'recibida'"), nullable=False),
        sa.Column("fecha", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("payload_origen", pg.JSONB()),
        sa.PrimaryKeyConstraint("id_postulacion", name=op.f("pk_postulacion")),
        sa.UniqueConstraint("id_vacante", "id_candidato", name="uq_postulacion_vacante_candidato"),
        sa.ForeignKeyConstraint(["id_vacante"], ["vacante.id_vacante"], ondelete="RESTRICT",
                                name=op.f("fk_postulacion_id_vacante_vacante")),
        sa.ForeignKeyConstraint(["id_candidato"], ["candidato.id_candidato"], ondelete="RESTRICT",
                                name=op.f("fk_postulacion_id_candidato_candidato")),
        sa.ForeignKeyConstraint(["id_portal"], ["portal_origen.id_portal"], ondelete="RESTRICT",
                                name=op.f("fk_postulacion_id_portal_portal_origen")),
        sa.CheckConstraint(
            "estado IN ('recibida','preseleccionada','entrevista','finalista','seleccionada','descartada')",
            name=op.f("ck_postulacion_estado_valido"),
        ),
    )
    op.create_index(op.f("ix_postulacion_id_vacante"), "postulacion", ["id_vacante"])
    op.create_index(op.f("ix_postulacion_id_candidato"), "postulacion", ["id_candidato"])
    op.create_index(op.f("ix_postulacion_id_portal"), "postulacion", ["id_portal"])
    op.create_index("ix_postulacion_fecha_id", "postulacion", ["fecha", "id_postulacion"])

    rol = os.environ.get("TAWA_BD_ROL_APP", "tawa_app")
    if not rol.replace("_", "").isalnum():
        raise RuntimeError("TAWA_BD_ROL_APP invalido")
    op.execute(f"""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{rol}') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON {", ".join(TABLAS_APP)} TO {rol};
                GRANT USAGE ON SEQUENCE portal_origen_id_portal_seq TO {rol};
            END IF;
        END $$;
    """)


def downgrade() -> None:
    op.drop_table("postulacion")
    op.drop_table("candidato")
    op.drop_table("vacante")
    op.drop_table("portal_origen")
    op.execute("ALTER TABLE usuario DROP CONSTRAINT IF EXISTS ck_usuario_cliente_coherente")
    op.drop_index(op.f("ix_usuario_id_cliente"), table_name="usuario")
    op.drop_constraint(op.f("fk_usuario_id_cliente_cliente"), "usuario", type_="foreignkey")
    op.drop_table("cliente")
