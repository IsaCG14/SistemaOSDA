"""correlativo unico solo entre documentos activos

Permite reutilizar el correlativo de un documento eliminado (soft delete),
sin borrar ni modificar ninguna fila existente.

Revision ID: 003_correlativo_unico_activos
Revises: 002
Create Date: 2026-12-03

"""
from alembic import op

revision = '003'
down_revision = '002'
branch_labels = None
depends_on = None


def upgrade():
    # Es una UNIQUE CONSTRAINT (no un indice suelto): hay que soltar la constraint.
    op.drop_constraint('uq_documentos_correlativo', 'documentos', type_='unique')
    op.execute(
        "CREATE UNIQUE INDEX uq_documentos_correlativo_activos "
        "ON documentos (correlativo) WHERE eliminado_en IS NULL"
    )


def downgrade():
    op.execute("DROP INDEX uq_documentos_correlativo_activos")
    op.create_unique_constraint(
        'uq_documentos_correlativo', 'documentos', ['correlativo']
    )
