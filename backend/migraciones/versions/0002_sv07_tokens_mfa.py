"""SV-07: token_refresco, codigo_recuperacion_mfa, usuario.mfa_ultimo_paso

Revision ID: 0002
Revises: 0001
Trazabilidad: RNF-03 (token 15 min + refresh, MFA admin)
"""
import os

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("usuario", sa.Column("mfa_ultimo_paso", sa.BigInteger()))

    op.create_table(
        "token_refresco",
        sa.Column("id_token", pg.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("id_usuario", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("familia", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("hash_token", sa.String(64), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("usado_en", sa.DateTime(timezone=True)),
        sa.Column("revocado_en", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id_token", name=op.f("pk_token_refresco")),
        sa.UniqueConstraint("hash_token", name=op.f("uq_token_refresco_hash_token")),
        sa.ForeignKeyConstraint(
            ["id_usuario"], ["usuario.id_usuario"], ondelete="CASCADE",
            name=op.f("fk_token_refresco_id_usuario_usuario"),
        ),
    )
    op.create_index(op.f("ix_token_refresco_id_usuario"), "token_refresco", ["id_usuario"])
    op.create_index(op.f("ix_token_refresco_familia"), "token_refresco", ["familia"])

    op.create_table(
        "codigo_recuperacion_mfa",
        sa.Column("id_codigo", pg.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("id_usuario", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("hash_codigo", sa.String(64), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("usado_en", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id_codigo", name=op.f("pk_codigo_recuperacion_mfa")),
        sa.UniqueConstraint("hash_codigo", name=op.f("uq_codigo_recuperacion_mfa_hash_codigo")),
        sa.ForeignKeyConstraint(
            ["id_usuario"], ["usuario.id_usuario"], ondelete="CASCADE",
            name=op.f("fk_codigo_recuperacion_mfa_id_usuario_usuario"),
        ),
    )
    op.create_index(op.f("ix_codigo_recuperacion_mfa_id_usuario"), "codigo_recuperacion_mfa", ["id_usuario"])

    rol = os.environ.get("TAWA_BD_ROL_APP", "tawa_app")
    if not rol.replace("_", "").isalnum():
        raise RuntimeError("TAWA_BD_ROL_APP invalido")
    op.execute(f"""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{rol}') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON token_refresco, codigo_recuperacion_mfa TO {rol};
            END IF;
        END $$;
    """)


def downgrade() -> None:
    op.drop_table("codigo_recuperacion_mfa")
    op.drop_table("token_refresco")
    op.drop_column("usuario", "mfa_ultimo_paso")
