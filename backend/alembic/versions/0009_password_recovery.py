from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users", sa.Column("password_reset_token_hash", sa.String(64), nullable=True)
    )
    op.add_column(
        "users",
        sa.Column(
            "password_reset_expires_at", sa.DateTime(timezone=True), nullable=True
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "password_reset_issued_at", sa.DateTime(timezone=True), nullable=True
        ),
    )
    op.add_column(
        "users",
        sa.Column("auth_version", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_unique_constraint(
        op.f("uq_users_password_reset_token_hash"),
        "users",
        ["password_reset_token_hash"],
    )
    op.create_check_constraint(
        op.f("ck_users_password_reset_token_pair"),
        "users",
        "(password_reset_token_hash IS NULL) = (password_reset_expires_at IS NULL)",
    )
    op.create_check_constraint(
        op.f("ck_users_password_reset_time"),
        "users",
        "password_reset_token_hash IS NULL OR (password_reset_issued_at IS NOT NULL AND password_reset_expires_at > password_reset_issued_at)",
    )
    op.create_check_constraint(
        op.f("ck_users_auth_version_nonnegative"), "users", "auth_version >= 0"
    )


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM users WHERE auth_version > 0)")
    ):
        raise RuntimeError(
            "Cannot downgrade after password reset has revoked access tokens"
        )
    op.drop_constraint(
        op.f("ck_users_auth_version_nonnegative"), "users", type_="check"
    )
    op.drop_constraint(op.f("ck_users_password_reset_time"), "users", type_="check")
    op.drop_constraint(
        op.f("ck_users_password_reset_token_pair"), "users", type_="check"
    )
    op.drop_constraint(
        op.f("uq_users_password_reset_token_hash"), "users", type_="unique"
    )
    op.drop_column("users", "auth_version")
    op.drop_column("users", "password_reset_issued_at")
    op.drop_column("users", "password_reset_expires_at")
    op.drop_column("users", "password_reset_token_hash")
