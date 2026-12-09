"""fase 6: cadena de frio (AI-M01 / AI-M02 / regla de umbral): renombre de columnas DO-05, DO-08 por punto, lectura_score

Escrita a mano: los renombres conservan los datos (alter_column, no drop/add).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09 12:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # DO-05 con los nombres de la arquitectura
    op.alter_column('lectura_temperatura', 'equipo', new_column_name='equipo_id')
    op.alter_column('lectura_temperatura', 'valor', new_column_name='valor_c')
    op.alter_column('lectura_temperatura', 'fecha_hora', new_column_name='ocurrido_en')
    # DO-08: alertas por punto (regla de umbral, AI-M02)
    op.add_column('excepcion_operativa', sa.Column('origen', sa.String(length=12), nullable=True))
    op.add_column('excepcion_operativa', sa.Column('zona', sa.String(length=12), nullable=True))
    op.add_column('excepcion_operativa', sa.Column('inicio', sa.DateTime(timezone=True), nullable=True))
    op.add_column('excepcion_operativa', sa.Column('fin', sa.DateTime(timezone=True), nullable=True))
    op.add_column('excepcion_operativa', sa.Column('valor_max', sa.Float(), nullable=True))
    op.add_column('excepcion_operativa', sa.Column('model_version', sa.String(length=30), nullable=True))
    op.add_column('excepcion_operativa', sa.Column('ml_anticipo_min', sa.Float(), nullable=True))
    op.add_column('excepcion_operativa', sa.Column('lotes_presentes', sa.JSON(), nullable=True))
    # AI-M02: puntajes con la versión del modelo
    op.create_table('lectura_score',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('punto', sa.String(length=40), nullable=False),
    sa.Column('instante', sa.DateTime(timezone=True), nullable=False),
    sa.Column('valor_c', sa.Float(), nullable=True),
    sa.Column('base_c', sa.Float(), nullable=True),
    sa.Column('score', sa.Float(), nullable=True),
    sa.Column('model_version', sa.String(length=30), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('punto', 'instante', 'model_version', name='uq_lectura_score')
    )
    op.create_index(op.f('ix_lectura_score_punto'), 'lectura_score', ['punto'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_lectura_score_punto'), table_name='lectura_score')
    op.drop_table('lectura_score')
    for c in ('lotes_presentes', 'ml_anticipo_min', 'model_version', 'valor_max', 'fin', 'inicio', 'zona', 'origen'):
        op.drop_column('excepcion_operativa', c)
    op.alter_column('lectura_temperatura', 'ocurrido_en', new_column_name='fecha_hora')
    op.alter_column('lectura_temperatura', 'valor_c', new_column_name='valor')
    op.alter_column('lectura_temperatura', 'equipo_id', new_column_name='equipo')
