from alembic import op
import sqlalchemy as sa

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users", sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM users WHERE deactivated_at IS NOT NULL)")
    ):
        raise RuntimeError("Cannot downgrade while deactivated accounts exist")
    op.drop_column("users", "deactivated_at")
