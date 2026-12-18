"""codigo de cancelamento em agendamentos

Revision ID: e2b64c9d1f38
Revises: c5d81f0a7e24
Create Date: 2026-12-18 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'e2b64c9d1f38'
down_revision: Union[str, Sequence[str], None] = 'c5d81f0a7e24'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('agendamentos', sa.Column('codigo_cancelamento', sa.Integer(), nullable=True))
    # Os agendamentos que já existem recebem um código sorteado, porque a coluna é obrigatória
    op.execute("UPDATE agendamentos SET codigo_cancelamento = 100000 + floor(random() * 900000)")
    op.alter_column('agendamentos', 'codigo_cancelamento', nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('agendamentos', 'codigo_cancelamento')
