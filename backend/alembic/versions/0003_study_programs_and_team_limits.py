from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    oversized = connection.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM teams WHERE max_team_size > 3 UNION ALL SELECT 1 FROM topics WHERE max_team_size > 3 UNION ALL SELECT 1 FROM team_members WHERE invitation_status = 'ACCEPTED' GROUP BY team_id HAVING count(*) > 3)"))
    if oversized:
        raise RuntimeError("Review existing team/topic capacities and rosters above three before applying migration 0003")
    op.create_table(
        "study_programs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.CheckConstraint("code = upper(btrim(code)) AND length(code) > 0", name=op.f("ck_study_programs_code_normalized")),
        sa.CheckConstraint("length(btrim(name)) > 0", name=op.f("ck_study_programs_name_nonempty")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_study_programs")),
        sa.UniqueConstraint("code", name=op.f("uq_study_programs_code")),
    )
    op.add_column("student_profiles", sa.Column("program_id", sa.Integer(), nullable=True))
    op.create_foreign_key(op.f("fk_student_profiles_program_id_study_programs"), "student_profiles", "study_programs", ["program_id"], ["id"], ondelete="RESTRICT")
    op.create_index(op.f("ix_student_profiles_program_id"), "student_profiles", ["program_id"])
    for table in ("teams", "topics"):
        op.drop_constraint(op.f(f"ck_{table}_max_team_size_minimum"), table, type_="check")
        op.create_check_constraint(op.f(f"ck_{table}_max_team_size_range"), table, "max_team_size BETWEEN 1 AND 3")


def downgrade():
    for table in ("teams", "topics"):
        op.drop_constraint(op.f(f"ck_{table}_max_team_size_range"), table, type_="check")
        op.create_check_constraint(op.f(f"ck_{table}_max_team_size_minimum"), table, "max_team_size >= 2")
    op.drop_index(op.f("ix_student_profiles_program_id"), table_name="student_profiles")
    op.drop_constraint(op.f("fk_student_profiles_program_id_study_programs"), "student_profiles", type_="foreignkey")
    op.drop_column("student_profiles", "program_id")
    op.drop_table("study_programs")
