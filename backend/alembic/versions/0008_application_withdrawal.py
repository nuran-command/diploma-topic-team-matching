from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint(
        op.f("ck_applications_application_status"), "applications", type_="check"
    )
    op.drop_constraint(
        op.f("ck_applications_decision_time"), "applications", type_="check"
    )
    op.alter_column(
        "applications",
        "status",
        existing_type=sa.String(8),
        type_=sa.String(9),
        existing_nullable=False,
    )
    op.create_check_constraint(
        op.f("ck_applications_application_status"),
        "applications",
        "status IN ('PENDING', 'APPROVED', 'REJECTED', 'WITHDRAWN')",
    )
    op.create_check_constraint(
        op.f("ck_applications_decision_time"),
        "applications",
        "(status = 'PENDING' AND decided_at IS NULL) OR "
        "(status IN ('APPROVED', 'REJECTED', 'WITHDRAWN') AND decided_at IS NOT NULL AND decided_at >= submitted_at)",
    )


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM applications WHERE status = 'WITHDRAWN')")
    ):
        raise RuntimeError("Cannot downgrade while WITHDRAWN applications exist")
    op.drop_constraint(
        op.f("ck_applications_application_status"), "applications", type_="check"
    )
    op.drop_constraint(
        op.f("ck_applications_decision_time"), "applications", type_="check"
    )
    op.alter_column(
        "applications",
        "status",
        existing_type=sa.String(9),
        type_=sa.String(8),
        existing_nullable=False,
    )
    op.create_check_constraint(
        op.f("ck_applications_application_status"),
        "applications",
        "status IN ('PENDING', 'APPROVED', 'REJECTED')",
    )
    op.create_check_constraint(
        op.f("ck_applications_decision_time"),
        "applications",
        "(status = 'PENDING' AND decided_at IS NULL) OR "
        "(status IN ('APPROVED', 'REJECTED') AND decided_at IS NOT NULL AND decided_at >= submitted_at)",
    )
