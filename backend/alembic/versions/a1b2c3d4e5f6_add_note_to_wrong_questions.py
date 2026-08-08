"""add note column to wrong_questions

Revision ID: a1b2c3d4e5f6
Revises: 863b4b243f0a
Create Date: 2026-08-08 23:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '863b4b243f0a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """错题本用户备注字段。"""
    op.add_column(
        'wrong_questions',
        sa.Column('note', sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('wrong_questions', 'note')
