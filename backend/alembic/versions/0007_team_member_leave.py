from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint(
        op.f("ck_team_members_invitation_status"), "team_members", type_="check"
    )
    op.create_check_constraint(
        op.f("ck_team_members_invitation_status"),
        "team_members",
        "invitation_status IN ('INVITED', 'ACCEPTED', 'DECLINED', 'LEFT')",
    )


def downgrade():
    connection = op.get_bind()
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM team_members WHERE invitation_status = 'LEFT')"
        )
    ):
        raise RuntimeError("Cannot downgrade while LEFT membership records exist")
    op.drop_constraint(
        op.f("ck_team_members_invitation_status"), "team_members", type_="check"
    )
    op.create_check_constraint(
        op.f("ck_team_members_invitation_status"),
        "team_members",
        "invitation_status IN ('INVITED', 'ACCEPTED', 'DECLINED')",
    )
