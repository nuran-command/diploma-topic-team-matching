from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('interests',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.CheckConstraint('name = btrim(name) AND length(name) > 0', name=op.f('ck_interests_name_trimmed')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_interests'))
    )
    op.create_index('uq_interests_name_lower', 'interests', [sa.literal_column('lower(name)')], unique=True)
    op.create_table('skills',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('category', sa.String(length=100), nullable=False),
    sa.CheckConstraint('length(btrim(category)) > 0', name=op.f('ck_skills_category_nonempty')),
    sa.CheckConstraint('name = btrim(name) AND length(name) > 0', name=op.f('ck_skills_name_trimmed')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_skills'))
    )
    op.create_index('uq_skills_name_lower', 'skills', [sa.literal_column('lower(name)')], unique=True)
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('hashed_password', sa.String(length=255), nullable=False),
    sa.Column('role', sa.Enum('STUDENT', 'SUPERVISOR', 'ADMIN', name='user_role', native_enum=False, create_constraint=True), nullable=False),
    sa.Column('full_name', sa.String(length=200), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('email = btrim(email) AND length(email) > 0', name=op.f('ck_users_email_trimmed')),
    sa.CheckConstraint('length(btrim(full_name)) > 0', name=op.f('ck_users_full_name_nonempty')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users'))
    )
    op.create_index('uq_users_email_lower', 'users', [sa.literal_column('lower(email)')], unique=True)
    op.create_table('student_profiles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('student_id', sa.String(length=100), nullable=False),
    sa.Column('primary_role', sa.Enum('FRONTEND', 'BACKEND', 'FULLSTACK', 'ML', 'MOBILE', name='development_role', native_enum=False, create_constraint=True), nullable=False),
    sa.Column('gpa', sa.Float(), nullable=True),
    sa.Column('bio', sa.Text(), nullable=True),
    sa.Column('preferred_methodologies', sa.Text(), nullable=True),
    sa.CheckConstraint('length(btrim(student_id)) > 0', name=op.f('ck_student_profiles_student_id_nonempty')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_student_profiles_user_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_student_profiles')),
    sa.UniqueConstraint('student_id', name=op.f('uq_student_profiles_student_id')),
    sa.UniqueConstraint('user_id', name=op.f('uq_student_profiles_user_id'))
    )
    op.create_table('supervisor_profiles',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('max_teams', sa.Integer(), server_default='0', nullable=False),
    sa.CheckConstraint('max_teams >= 0', name=op.f('ck_supervisor_profiles_max_teams_nonnegative')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_supervisor_profiles_user_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('user_id', name=op.f('pk_supervisor_profiles'))
    )
    op.create_table('student_interests',
    sa.Column('profile_id', sa.Integer(), nullable=False),
    sa.Column('interest_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['interest_id'], ['interests.id'], name=op.f('fk_student_interests_interest_id_interests'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['profile_id'], ['student_profiles.id'], name=op.f('fk_student_interests_profile_id_student_profiles'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('profile_id', 'interest_id', name=op.f('pk_student_interests'))
    )
    op.create_index(op.f('ix_student_interests_interest_id'), 'student_interests', ['interest_id'], unique=False)
    op.create_table('student_skills',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('profile_id', sa.Integer(), nullable=False),
    sa.Column('skill_id', sa.Integer(), nullable=False),
    sa.Column('proficiency_level', sa.Integer(), nullable=False),
    sa.CheckConstraint('proficiency_level BETWEEN 1 AND 5', name=op.f('ck_student_skills_proficiency_range')),
    sa.ForeignKeyConstraint(['profile_id'], ['student_profiles.id'], name=op.f('fk_student_skills_profile_id_student_profiles'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['skill_id'], ['skills.id'], name=op.f('fk_student_skills_skill_id_skills'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_student_skills')),
    sa.UniqueConstraint('profile_id', 'skill_id', name=op.f('uq_student_skills_profile_id'))
    )
    op.create_index(op.f('ix_student_skills_skill_id'), 'student_skills', ['skill_id'], unique=False)
    op.create_table('teams',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('leader_id', sa.Integer(), nullable=False),
    sa.Column('max_team_size', sa.Integer(), server_default='3', nullable=False),
    sa.Column('status', sa.Enum('FORMING', 'LOCKED', 'APPROVED', name='team_status', native_enum=False, create_constraint=True), server_default='FORMING', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('length(btrim(name)) > 0', name=op.f('ck_teams_name_nonempty')),
    sa.CheckConstraint('max_team_size >= 2', name=op.f('ck_teams_max_team_size_minimum')),
    sa.ForeignKeyConstraint(['leader_id'], ['student_profiles.id'], name=op.f('fk_teams_leader_id_student_profiles'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_teams'))
    )
    op.create_index(op.f('ix_teams_leader_id'), 'teams', ['leader_id'], unique=False)
    op.create_table('topics',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('supervisor_id', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('expected_deliverables', sa.Text(), nullable=False),
    sa.Column('max_team_size', sa.Integer(), server_default='3', nullable=False),
    sa.Column('status', sa.Enum('AVAILABLE', 'ALLOCATED', 'ARCHIVED', name='topic_status', native_enum=False, create_constraint=True), server_default='AVAILABLE', nullable=False),
    sa.CheckConstraint('length(btrim(title)) > 0', name=op.f('ck_topics_title_nonempty')),
    sa.CheckConstraint('max_team_size >= 2', name=op.f('ck_topics_max_team_size_minimum')),
    sa.ForeignKeyConstraint(['supervisor_id'], ['supervisor_profiles.user_id'], name=op.f('fk_topics_supervisor_id_supervisor_profiles'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_topics'))
    )
    op.create_index('ix_topics_supervisor_id_status', 'topics', ['supervisor_id', 'status'], unique=False)
    op.create_table('applications',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('topic_id', sa.Integer(), nullable=False),
    sa.Column('justification', sa.Text(), nullable=False),
    sa.Column('status', sa.Enum('PENDING', 'APPROVED', 'REJECTED', name='application_status', native_enum=False, create_constraint=True), server_default='PENDING', nullable=False),
    sa.Column('feedback', sa.Text(), nullable=True),
    sa.Column('submitted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("(status = 'PENDING' AND decided_at IS NULL) OR (status IN ('APPROVED', 'REJECTED') AND decided_at IS NOT NULL AND decided_at >= submitted_at)", name=op.f('ck_applications_decision_time')),
    sa.CheckConstraint("status != 'REJECTED' OR (feedback IS NOT NULL AND length(btrim(feedback)) > 0)", name=op.f('ck_applications_rejection_feedback')),
    sa.CheckConstraint('length(btrim(justification)) > 0', name=op.f('ck_applications_justification_nonempty')),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_applications_team_id_teams'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['topic_id'], ['topics.id'], name=op.f('fk_applications_topic_id_topics'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_applications'))
    )
    op.create_index('ix_applications_team_id_status', 'applications', ['team_id', 'status'], unique=False)
    op.create_index('ix_applications_topic_id_status', 'applications', ['topic_id', 'status'], unique=False)
    op.create_index('uq_applications_active_pair', 'applications', ['team_id', 'topic_id'], unique=True, postgresql_where=sa.text("status IN ('PENDING', 'APPROVED')"))
    op.create_index('uq_applications_approved_team', 'applications', ['team_id'], unique=True, postgresql_where=sa.text("status = 'APPROVED'"))
    op.create_index('uq_applications_approved_topic', 'applications', ['topic_id'], unique=True, postgresql_where=sa.text("status = 'APPROVED'"))
    op.create_index('uq_applications_pending_team', 'applications', ['team_id'], unique=True, postgresql_where=sa.text("status = 'PENDING'"))
    op.create_table('team_members',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('profile_id', sa.Integer(), nullable=False),
    sa.Column('role_in_team', sa.Enum('FRONTEND', 'BACKEND', 'FULLSTACK', 'ML', 'MOBILE', name='development_role', native_enum=False, create_constraint=True), nullable=False),
    sa.Column('invitation_status', sa.Enum('INVITED', 'ACCEPTED', 'DECLINED', name='invitation_status', native_enum=False, create_constraint=True), server_default='INVITED', nullable=False),
    sa.ForeignKeyConstraint(['profile_id'], ['student_profiles.id'], name=op.f('fk_team_members_profile_id_student_profiles'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_members_team_id_teams'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_team_members')),
    sa.UniqueConstraint('team_id', 'profile_id', name=op.f('uq_team_members_team_id'))
    )
    op.create_index('ix_team_members_team_id_invitation_status', 'team_members', ['team_id', 'invitation_status'], unique=False)
    op.create_index('uq_team_members_accepted_profile', 'team_members', ['profile_id'], unique=True, postgresql_where=sa.text("invitation_status = 'ACCEPTED'"))
    op.create_table('topic_interests',
    sa.Column('topic_id', sa.Integer(), nullable=False),
    sa.Column('interest_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['interest_id'], ['interests.id'], name=op.f('fk_topic_interests_interest_id_interests'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['topic_id'], ['topics.id'], name=op.f('fk_topic_interests_topic_id_topics'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('topic_id', 'interest_id', name=op.f('pk_topic_interests'))
    )
    op.create_index(op.f('ix_topic_interests_interest_id'), 'topic_interests', ['interest_id'], unique=False)
    op.create_table('topic_prerequisites',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('topic_id', sa.Integer(), nullable=False),
    sa.Column('skill_id', sa.Integer(), nullable=False),
    sa.Column('min_proficiency', sa.Integer(), nullable=False),
    sa.CheckConstraint('min_proficiency BETWEEN 1 AND 5', name=op.f('ck_topic_prerequisites_proficiency_range')),
    sa.ForeignKeyConstraint(['skill_id'], ['skills.id'], name=op.f('fk_topic_prerequisites_skill_id_skills'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['topic_id'], ['topics.id'], name=op.f('fk_topic_prerequisites_topic_id_topics'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_topic_prerequisites')),
    sa.UniqueConstraint('topic_id', 'skill_id', name=op.f('uq_topic_prerequisites_topic_id'))
    )
    op.create_index(op.f('ix_topic_prerequisites_skill_id'), 'topic_prerequisites', ['skill_id'], unique=False)
    op.create_table('topic_roles',
    sa.Column('topic_id', sa.Integer(), nullable=False),
    sa.Column('role', sa.Enum('FRONTEND', 'BACKEND', 'FULLSTACK', 'ML', 'MOBILE', name='development_role', native_enum=False, create_constraint=True), nullable=False),
    sa.ForeignKeyConstraint(['topic_id'], ['topics.id'], name=op.f('fk_topic_roles_topic_id_topics'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('topic_id', 'role', name=op.f('pk_topic_roles'))
    )


def downgrade():
    op.drop_table('topic_roles')
    op.drop_index(op.f('ix_topic_prerequisites_skill_id'), table_name='topic_prerequisites')
    op.drop_table('topic_prerequisites')
    op.drop_index(op.f('ix_topic_interests_interest_id'), table_name='topic_interests')
    op.drop_table('topic_interests')
    op.drop_index('uq_team_members_accepted_profile', table_name='team_members', postgresql_where=sa.text("invitation_status = 'ACCEPTED'"))
    op.drop_index('ix_team_members_team_id_invitation_status', table_name='team_members')
    op.drop_table('team_members')
    op.drop_index('uq_applications_pending_team', table_name='applications', postgresql_where=sa.text("status = 'PENDING'"))
    op.drop_index('uq_applications_approved_topic', table_name='applications', postgresql_where=sa.text("status = 'APPROVED'"))
    op.drop_index('uq_applications_approved_team', table_name='applications', postgresql_where=sa.text("status = 'APPROVED'"))
    op.drop_index('uq_applications_active_pair', table_name='applications', postgresql_where=sa.text("status IN ('PENDING', 'APPROVED')"))
    op.drop_index('ix_applications_topic_id_status', table_name='applications')
    op.drop_index('ix_applications_team_id_status', table_name='applications')
    op.drop_table('applications')
    op.drop_index('ix_topics_supervisor_id_status', table_name='topics')
    op.drop_table('topics')
    op.drop_index(op.f('ix_teams_leader_id'), table_name='teams')
    op.drop_table('teams')
    op.drop_index(op.f('ix_student_skills_skill_id'), table_name='student_skills')
    op.drop_table('student_skills')
    op.drop_index(op.f('ix_student_interests_interest_id'), table_name='student_interests')
    op.drop_table('student_interests')
    op.drop_table('supervisor_profiles')
    op.drop_table('student_profiles')
    op.drop_index('uq_users_email_lower', table_name='users')
    op.drop_table('users')
    op.drop_index('uq_skills_name_lower', table_name='skills')
    op.drop_table('skills')
    op.drop_index('uq_interests_name_lower', table_name='interests')
    op.drop_table('interests')
