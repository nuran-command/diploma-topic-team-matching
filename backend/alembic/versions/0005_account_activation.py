from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("activation_token_hash", sa.String(64), nullable=True))
    op.add_column("users", sa.Column("activation_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint(op.f("uq_users_activation_token_hash"), "users", ["activation_token_hash"])
    op.create_check_constraint(op.f("ck_users_activation_token_pair"), "users", "(activation_token_hash IS NULL) = (activation_expires_at IS NULL)")


def downgrade():
    op.drop_constraint(op.f("ck_users_activation_token_pair"), "users", type_="check")
    op.drop_constraint(op.f("uq_users_activation_token_hash"), "users", type_="unique")
    op.drop_column("users", "activation_expires_at")
    op.drop_column("users", "activation_token_hash")
