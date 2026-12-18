"""limite de erros no cancelamento

Revision ID: f19d3b7a52c6
Revises: e2b64c9d1f38
Create Date: 2026-12-18 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'f19d3b7a52c6'
down_revision: Union[str, Sequence[str], None] = 'e2b64c9d1f38'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('agendamentos', sa.Column('erros_cancelamento', sa.SmallInteger(), server_default='0', nullable=False))
    op.add_column('agendamentos', sa.Column('ultimo_erro_cancelamento', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('agendamentos', 'ultimo_erro_cancelamento')
    op.drop_column('agendamentos', 'erros_cancelamento')
