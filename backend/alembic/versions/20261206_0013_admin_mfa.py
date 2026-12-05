"""Admin two-factor authentication (TOTP)

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-06

Additive only.
- `admin_mfa`: one row per admin with the Fernet-encrypted TOTP secret (or a pending one
  during set-up) and the last accepted time step (replay protection).
- `admin_recovery_codes`: argon2 hashes of one-time recovery codes.
- `user_sessions.mfa_verified_at`: when that session passed the TOTP check. Existing sessions
  get NULL, so every current admin is asked to set up / enter a code on their next admin request.

DOWNGRADE drops them (admins lose their enrolment and recovery codes).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "admin_mfa",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE", name=op.f("fk_admin_mfa_user_id_users")), nullable=False),
        sa.Column("secret_encrypted", sa.String(255), nullable=True),
        sa.Column("pending_secret_encrypted", sa.String(255), nullable=True),
        sa.Column("enabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_step", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_admin_mfa")),
    )
    op.create_table(
        "admin_recovery_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE", name=op.f("fk_admin_recovery_codes_user_id_users")), nullable=False),
        sa.Column("code_hash", sa.String(255), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_recovery_codes")),
    )
    op.create_index("ix_admin_recovery_codes_user_id", "admin_recovery_codes", ["user_id"])
    op.add_column("user_sessions", sa.Column("mfa_verified_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("user_sessions", "mfa_verified_at")
    op.drop_index("ix_admin_recovery_codes_user_id", table_name="admin_recovery_codes")
    op.drop_table("admin_recovery_codes")
    op.drop_table("admin_mfa")
