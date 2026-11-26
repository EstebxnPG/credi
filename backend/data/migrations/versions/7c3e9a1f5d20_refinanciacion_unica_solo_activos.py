"""refinanciacion unica solo entre creditos activos

Revision ID: 7c3e9a1f5d20
Revises: 5b8d2e4f6a1c
Create Date: 2026-11-26

La restriccion unica sobre credito_refinanciado_id contaba tambien los creditos
desactivados: si se desactivaba una refinanciacion mal registrada, no se podia
crear otra para el mismo credito (error 500). El servicio ya valida la unicidad
solo entre activos; el indice parcial deja la base alineada con esa regla.
"""
from alembic import op


revision = "7c3e9a1f5d20"
down_revision = "5b8d2e4f6a1c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("uq_creditos_credito_refinanciado", "creditos", type_="unique")
    op.execute(
        """
        CREATE UNIQUE INDEX uq_creditos_credito_refinanciado_activo
        ON creditos (credito_refinanciado_id)
        WHERE is_active = TRUE AND credito_refinanciado_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_creditos_credito_refinanciado_activo")
    op.create_unique_constraint(
        "uq_creditos_credito_refinanciado", "creditos", ["credito_refinanciado_id"]
    )
