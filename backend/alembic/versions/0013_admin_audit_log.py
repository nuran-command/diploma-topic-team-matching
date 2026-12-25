from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "admin_audit_events",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "actor_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "action",
            sa.Enum(
                "ROLE_CHANGED",
                "QUOTA_CHANGED",
                "CSV_IMPORTED",
                "PASSWORD_RESET_ISSUED",
                "ACCOUNT_DEACTIVATED",
                name="admin_audit_action",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "target_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
        ),
        sa.Column("details", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_admin_audit_events_actor_id_id", "admin_audit_events", ["actor_id", "id"]
    )
    op.create_index(
        "ix_admin_audit_events_action_id", "admin_audit_events", ["action", "id"]
    )


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM admin_audit_events)")
    ):
        raise RuntimeError("Cannot downgrade while admin audit events exist")
    op.drop_table("admin_audit_events")
