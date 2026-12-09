"""fase 7: cierre de alertas de frio (causa, comentario, quien y cuando) en DO-08

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-09 14:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

COLUMNAS = [('causa', sa.String(length=20)), ('cierre_comentario', sa.String(length=300)), ('cerrada_por', sa.String(length=40)),
            ('cerrada_rol', sa.String(length=20)), ('cerrada_en', sa.DateTime(timezone=True))]


def upgrade() -> None:
    for nombre, tipo in COLUMNAS:
        op.add_column('excepcion_operativa', sa.Column(nombre, tipo, nullable=True))


def downgrade() -> None:
    for nombre, _ in reversed(COLUMNAS):
        op.drop_column('excepcion_operativa', nombre)
