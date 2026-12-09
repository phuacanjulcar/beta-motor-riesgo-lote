"""fase 2: importacion (importacion, import_fila), DO-08, codigos sin vincular, ajustes DO-04/DO-05/DO-01

Revisada a mano: restricciones con nombre y renombre de resultado_calidad.qa_id -> id (con ids externos rellenados).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09 07:20:18.281676
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('importacion',
    sa.Column('import_id', sa.String(length=26), nullable=False),
    sa.Column('archivo', sa.String(length=200), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('importado_por', sa.String(length=40), nullable=False),
    sa.Column('importado_en', sa.DateTime(timezone=True), nullable=False),
    sa.Column('estado', sa.String(length=12), nullable=False),
    sa.Column('resumen', sa.JSON(), nullable=False),
    sa.PrimaryKeyConstraint('import_id')
    )
    op.create_index(op.f('ix_importacion_sha256'), 'importacion', ['sha256'], unique=False)
    op.create_table('codigo_sin_vincular',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('codigo_local', sa.String(length=40), nullable=False),
    sa.Column('fuente', sa.String(length=10), nullable=True),
    sa.Column('fundo', sa.String(length=40), nullable=True),
    sa.Column('variedad', sa.String(length=40), nullable=True),
    sa.Column('fecha', sa.Date(), nullable=True),
    sa.Column('kg', sa.Float(), nullable=True),
    sa.Column('observacion', sa.String(length=300), nullable=True),
    sa.Column('estado', sa.String(length=12), server_default='PENDIENTE', nullable=False),
    sa.Column('import_id', sa.String(length=26), nullable=True),
    sa.ForeignKeyConstraint(['import_id'], ['importacion.import_id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_codigo_sin_vincular_codigo_local'), 'codigo_sin_vincular', ['codigo_local'], unique=False)
    op.create_index(op.f('ix_codigo_sin_vincular_import_id'), 'codigo_sin_vincular', ['import_id'], unique=False)
    op.create_table('import_fila',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('import_id', sa.String(length=26), nullable=False),
    sa.Column('hoja', sa.String(length=30), nullable=False),
    sa.Column('fila', sa.Integer(), nullable=False),
    sa.Column('clave', sa.String(length=80), nullable=True),
    sa.Column('estado', sa.String(length=12), nullable=False),
    sa.Column('hallazgos', sa.JSON(), nullable=False),
    sa.Column('datos', sa.JSON(), nullable=False),
    sa.ForeignKeyConstraint(['import_id'], ['importacion.import_id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_import_fila_clave'), 'import_fila', ['clave'], unique=False)
    op.create_index(op.f('ix_import_fila_estado'), 'import_fila', ['estado'], unique=False)
    op.create_index(op.f('ix_import_fila_hoja'), 'import_fila', ['hoja'], unique=False)
    op.create_index(op.f('ix_import_fila_import_id'), 'import_fila', ['import_id'], unique=False)
    op.create_table('excepcion_operativa',
    sa.Column('excepcion_id', sa.String(length=30), nullable=False),
    sa.Column('tipo', sa.String(length=40), nullable=False),
    sa.Column('lot_id', sa.String(length=40), nullable=True),
    sa.Column('punto', sa.String(length=40), nullable=True),
    sa.Column('ocurrido_en', sa.DateTime(timezone=True), nullable=False),
    sa.Column('registrada_por', sa.String(length=40), nullable=True),
    sa.Column('estado', sa.String(length=12), nullable=True),
    sa.Column('detalle', sa.String(length=300), nullable=True),
    sa.Column('import_id', sa.String(length=26), nullable=True),
    sa.ForeignKeyConstraint(['import_id'], ['importacion.import_id'], ),
    sa.ForeignKeyConstraint(['lot_id'], ['lote.lot_id'], ),
    sa.PrimaryKeyConstraint('excepcion_id')
    )
    op.create_index(op.f('ix_excepcion_operativa_import_id'), 'excepcion_operativa', ['import_id'], unique=False)
    op.create_index(op.f('ix_excepcion_operativa_lot_id'), 'excepcion_operativa', ['lot_id'], unique=False)
    op.add_column('contenedor', sa.Column('termoregistros', sa.String(length=200), nullable=True))
    op.add_column('contenedor', sa.Column('import_id', sa.String(length=26), nullable=True))
    op.create_index(op.f('ix_contenedor_import_id'), 'contenedor', ['import_id'], unique=False)
    op.create_foreign_key('fk_contenedor_import_id', 'contenedor', 'importacion', ['import_id'], ['import_id'])
    op.add_column('evento_lote', sa.Column('import_id', sa.String(length=26), nullable=True))
    op.create_index(op.f('ix_evento_lote_import_id'), 'evento_lote', ['import_id'], unique=False)
    op.create_foreign_key('fk_evento_lote_import_id', 'evento_lote', 'importacion', ['import_id'], ['import_id'])
    op.add_column('genealogia_lote', sa.Column('import_id', sa.String(length=26), nullable=True))
    op.create_index(op.f('ix_genealogia_lote_import_id'), 'genealogia_lote', ['import_id'], unique=False)
    op.create_foreign_key('fk_genealogia_lote_import_id', 'genealogia_lote', 'importacion', ['import_id'], ['import_id'])
    op.add_column('lectura_temperatura', sa.Column('reading_id', sa.String(length=30), nullable=True))
    op.add_column('lectura_temperatura', sa.Column('hora_sin_zona', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('lectura_temperatura', sa.Column('import_id', sa.String(length=26), nullable=True))
    op.alter_column('lectura_temperatura', 'lot_id',
               existing_type=sa.VARCHAR(length=40),
               nullable=True)
    op.alter_column('lectura_temperatura', 'equipo',
               existing_type=sa.VARCHAR(length=20),
               type_=sa.String(length=40),
               existing_nullable=False)
    op.alter_column('lectura_temperatura', 'punto',
               existing_type=sa.VARCHAR(length=12),
               type_=sa.String(length=40),
               existing_nullable=False)
    op.create_index(op.f('ix_lectura_temperatura_import_id'), 'lectura_temperatura', ['import_id'], unique=False)
    op.create_unique_constraint('uq_lectura_temperatura_reading_id', 'lectura_temperatura', ['reading_id'])
    op.create_foreign_key('fk_lectura_temperatura_import_id', 'lectura_temperatura', 'importacion', ['import_id'], ['import_id'])
    op.add_column('lote', sa.Column('import_id', sa.String(length=26), nullable=True))
    op.alter_column('lote', 'fundo',
               existing_type=sa.VARCHAR(length=20),
               type_=sa.String(length=40),
               existing_nullable=False)
    op.alter_column('lote', 'destino',
               existing_type=sa.VARCHAR(length=40),
               nullable=True)
    op.create_index(op.f('ix_lote_import_id'), 'lote', ['import_id'], unique=False)
    op.create_foreign_key('fk_lote_import_id', 'lote', 'importacion', ['import_id'], ['import_id'])
    # DO-04: la clave entera `qa_id` pasa a llamarse `id`; `qa_id` ahora es el identificador externo ("QA-0001").
    # Las filas sintéticas existentes reciben "QA-S<id con 5 dígitos>".
    op.alter_column('resultado_calidad', 'qa_id', new_column_name='id')
    if op.get_bind().dialect.name == 'postgresql':
        op.execute('ALTER SEQUENCE IF EXISTS resultado_calidad_qa_id_seq RENAME TO resultado_calidad_id_seq')
    op.add_column('resultado_calidad', sa.Column('qa_id', sa.String(length=30), nullable=True))
    op.execute("UPDATE resultado_calidad SET qa_id = 'QA-S' || lpad(CAST(id AS VARCHAR), 5, '0')")
    op.alter_column('resultado_calidad', 'qa_id', existing_type=sa.String(length=30), nullable=False)
    op.add_column('resultado_calidad', sa.Column('import_id', sa.String(length=26), nullable=True))
    op.create_index(op.f('ix_resultado_calidad_import_id'), 'resultado_calidad', ['import_id'], unique=False)
    op.create_unique_constraint('uq_resultado_calidad_qa_id', 'resultado_calidad', ['qa_id'])
    op.create_foreign_key('fk_resultado_calidad_import_id', 'resultado_calidad', 'importacion', ['import_id'], ['import_id'])


def downgrade() -> None:
    op.drop_constraint('fk_resultado_calidad_import_id', 'resultado_calidad', type_='foreignkey')
    op.drop_constraint('uq_resultado_calidad_qa_id', 'resultado_calidad', type_='unique')
    op.drop_index(op.f('ix_resultado_calidad_import_id'), table_name='resultado_calidad')
    op.drop_column('resultado_calidad', 'import_id')
    op.drop_column('resultado_calidad', 'qa_id')
    op.alter_column('resultado_calidad', 'id', new_column_name='qa_id')
    if op.get_bind().dialect.name == 'postgresql':
        op.execute('ALTER SEQUENCE IF EXISTS resultado_calidad_id_seq RENAME TO resultado_calidad_qa_id_seq')
    op.drop_constraint('fk_lote_import_id', 'lote', type_='foreignkey')
    op.drop_index(op.f('ix_lote_import_id'), table_name='lote')
    op.alter_column('lote', 'destino',
               existing_type=sa.VARCHAR(length=40),
               nullable=False)
    op.alter_column('lote', 'fundo',
               existing_type=sa.String(length=40),
               type_=sa.VARCHAR(length=20),
               existing_nullable=False)
    op.drop_column('lote', 'import_id')
    op.drop_constraint('fk_lectura_temperatura_import_id', 'lectura_temperatura', type_='foreignkey')
    op.drop_constraint('uq_lectura_temperatura_reading_id', 'lectura_temperatura', type_='unique')
    op.drop_index(op.f('ix_lectura_temperatura_import_id'), table_name='lectura_temperatura')
    op.alter_column('lectura_temperatura', 'punto',
               existing_type=sa.String(length=40),
               type_=sa.VARCHAR(length=12),
               existing_nullable=False)
    op.alter_column('lectura_temperatura', 'equipo',
               existing_type=sa.String(length=40),
               type_=sa.VARCHAR(length=20),
               existing_nullable=False)
    op.alter_column('lectura_temperatura', 'lot_id',
               existing_type=sa.VARCHAR(length=40),
               nullable=False)
    op.drop_column('lectura_temperatura', 'import_id')
    op.drop_column('lectura_temperatura', 'hora_sin_zona')
    op.drop_column('lectura_temperatura', 'reading_id')
    op.drop_constraint('fk_genealogia_lote_import_id', 'genealogia_lote', type_='foreignkey')
    op.drop_index(op.f('ix_genealogia_lote_import_id'), table_name='genealogia_lote')
    op.drop_column('genealogia_lote', 'import_id')
    op.drop_constraint('fk_evento_lote_import_id', 'evento_lote', type_='foreignkey')
    op.drop_index(op.f('ix_evento_lote_import_id'), table_name='evento_lote')
    op.drop_column('evento_lote', 'import_id')
    op.drop_constraint('fk_contenedor_import_id', 'contenedor', type_='foreignkey')
    op.drop_index(op.f('ix_contenedor_import_id'), table_name='contenedor')
    op.drop_column('contenedor', 'import_id')
    op.drop_column('contenedor', 'termoregistros')
    op.drop_index(op.f('ix_excepcion_operativa_lot_id'), table_name='excepcion_operativa')
    op.drop_index(op.f('ix_excepcion_operativa_import_id'), table_name='excepcion_operativa')
    op.drop_table('excepcion_operativa')
    op.drop_index(op.f('ix_import_fila_import_id'), table_name='import_fila')
    op.drop_index(op.f('ix_import_fila_hoja'), table_name='import_fila')
    op.drop_index(op.f('ix_import_fila_estado'), table_name='import_fila')
    op.drop_index(op.f('ix_import_fila_clave'), table_name='import_fila')
    op.drop_table('import_fila')
    op.drop_index(op.f('ix_codigo_sin_vincular_import_id'), table_name='codigo_sin_vincular')
    op.drop_index(op.f('ix_codigo_sin_vincular_codigo_local'), table_name='codigo_sin_vincular')
    op.drop_table('codigo_sin_vincular')
    op.drop_index(op.f('ix_importacion_sha256'), table_name='importacion')
    op.drop_table('importacion')
