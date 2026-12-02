from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint(op.f("ck_users_user_role"), "users", type_="check")
    op.alter_column("users", "role", existing_type=sa.String(10), type_=sa.String(16), existing_nullable=False)
    op.execute("UPDATE users SET role = 'DEPARTMENT_ADMIN' WHERE role = 'ADMIN'")
    op.create_check_constraint(op.f("ck_users_user_role"), "users", "role IN ('STUDENT', 'SUPERVISOR', 'DEPARTMENT_ADMIN')")


def downgrade():
    op.drop_constraint(op.f("ck_users_user_role"), "users", type_="check")
    op.execute("UPDATE users SET role = 'ADMIN' WHERE role = 'DEPARTMENT_ADMIN'")
    op.alter_column("users", "role", existing_type=sa.String(16), type_=sa.String(10), existing_nullable=False)
    op.create_check_constraint(op.f("ck_users_user_role"), "users", "role IN ('STUDENT', 'SUPERVISOR', 'ADMIN')")
