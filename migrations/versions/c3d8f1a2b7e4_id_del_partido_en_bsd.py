"""id del partido en BSD (Bzzoiro Sports Data)

Revision ID: c3d8f1a2b7e4
Revises: f4df00e6268e
Create Date: 2026-12-16 03:10:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c3d8f1a2b7e4'
down_revision: Union[str, Sequence[str], None] = 'f4df00e6268e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('match', sa.Column('bsd_id', sa.BigInteger(), nullable=True))
    op.create_unique_constraint('match_bsd_id_key', 'match', ['bsd_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('match_bsd_id_key', 'match', type_='unique')
    op.drop_column('match', 'bsd_id')
