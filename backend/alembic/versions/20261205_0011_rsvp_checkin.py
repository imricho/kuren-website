"""Record the number of people checked in for each RSVP.

Revision ID: 0011
Revises: 0010
"""
import sqlalchemy as sa
from alembic import op

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('invitation_rsvp_responses', sa.Column('checked_in_people', sa.SmallInteger(), nullable=False, server_default='0'))
    op.create_check_constraint(op.f('ck_invitation_rsvp_responses_checked_in_people'), 'invitation_rsvp_responses', 'checked_in_people >= 0 AND checked_in_people <= 20')


def downgrade() -> None:
    op.drop_constraint(op.f('ck_invitation_rsvp_responses_checked_in_people'), 'invitation_rsvp_responses', type_='check')
    op.drop_column('invitation_rsvp_responses', 'checked_in_people')
