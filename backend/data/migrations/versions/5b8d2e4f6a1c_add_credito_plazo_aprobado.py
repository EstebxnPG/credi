"""add credito plazo_aprobado

Revision ID: 5b8d2e4f6a1c
Revises: 3e4f5a6b7c8d
Create Date: 2026-11-19
"""
from alembic import op


revision = "5b8d2e4f6a1c"
down_revision = "3e4f5a6b7c8d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE creditos ADD COLUMN IF NOT EXISTS plazo_aprobado integer")
    # Los creditos ya aprobados/finalizados tomaban el plazo como definitivo.
    op.execute(
        """
        UPDATE creditos
        SET plazo_aprobado = plazo
        WHERE plazo_aprobado IS NULL
          AND estado IN ('Aprobado', 'Finalizado')
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE creditos DROP COLUMN IF EXISTS plazo_aprobado")
