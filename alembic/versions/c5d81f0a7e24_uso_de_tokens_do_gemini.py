"""uso de tokens do Gemini em mensagens

Revision ID: c5d81f0a7e24
Revises: a7f769e0ea19
Create Date: 2026-12-18 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'c5d81f0a7e24'
down_revision: Union[str, Sequence[str], None] = 'a7f769e0ea19'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('mensagens', sa.Column('uso_tokens', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.drop_column('mensagens', 'tokens_cache_gravados')


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column('mensagens', sa.Column('tokens_cache_gravados', sa.Integer(), nullable=True))
    op.drop_column('mensagens', 'uso_tokens')
