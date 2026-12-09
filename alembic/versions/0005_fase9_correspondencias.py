"""fase 9: auditoria de la resolucion de codigos sin vincular (AI-M03 -> DO-07 con aprobacion)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-09 16:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None

COLUMNAS = [('resuelto_por', sa.String(length=40)), ('resuelto_en', sa.DateTime(timezone=True)), ('lot_id_aprobado', sa.String(length=40)),
            ('confianza', sa.Float()), ('model_version', sa.String(length=30))]


def upgrade() -> None:
    for nombre, tipo in COLUMNAS:
        op.add_column('codigo_sin_vincular', sa.Column(nombre, tipo, nullable=True))


def downgrade() -> None:
    for nombre, _ in reversed(COLUMNAS):
        op.drop_column('codigo_sin_vincular', nombre)
