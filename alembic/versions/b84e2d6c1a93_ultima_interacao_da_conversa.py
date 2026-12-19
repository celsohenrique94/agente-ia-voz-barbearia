"""ultima interacao da conversa

Revision ID: b84e2d6c1a93
Revises: f19d3b7a52c6
Create Date: 2026-12-19 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'b84e2d6c1a93'
down_revision: Union[str, Sequence[str], None] = 'f19d3b7a52c6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('conversacoes', sa.Column('ultima_interacao_id', sa.String(), nullable=True))
    op.create_unique_constraint('conversacoes_ultima_interacao_id_key', 'conversacoes', ['ultima_interacao_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('conversacoes_ultima_interacao_id_key', 'conversacoes', type_='unique')
    op.drop_column('conversacoes', 'ultima_interacao_id')
