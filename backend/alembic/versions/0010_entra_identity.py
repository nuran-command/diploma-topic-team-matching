"""Associate a provisioned account with one Entra tenant and object ID."""

from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("entra_identity", sa.String(73), nullable=True))
    op.create_unique_constraint(op.f("uq_users_entra_identity"), "users", ["entra_identity"])


def downgrade():
    op.drop_constraint(op.f("uq_users_entra_identity"), "users", type_="unique")
    op.drop_column("users", "entra_identity")
