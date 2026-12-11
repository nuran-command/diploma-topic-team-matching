from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("supervisor_profiles", sa.Column("department", sa.String(200), nullable=True))
    op.add_column("supervisor_profiles", sa.Column("bio", sa.Text(), nullable=True))
    op.create_table(
        "supervisor_interests",
        sa.Column("supervisor_id", sa.Integer(), nullable=False),
        sa.Column("interest_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["supervisor_id"], ["supervisor_profiles.user_id"], name=op.f("fk_supervisor_interests_supervisor_id_supervisor_profiles"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["interest_id"], ["interests.id"], name=op.f("fk_supervisor_interests_interest_id_interests"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("supervisor_id", "interest_id", name=op.f("pk_supervisor_interests")),
    )
    op.create_index(op.f("ix_supervisor_interests_interest_id"), "supervisor_interests", ["interest_id"])


def downgrade():
    op.drop_index(op.f("ix_supervisor_interests_interest_id"), table_name="supervisor_interests")
    op.drop_table("supervisor_interests")
    op.drop_column("supervisor_profiles", "bio")
    op.drop_column("supervisor_profiles", "department")
