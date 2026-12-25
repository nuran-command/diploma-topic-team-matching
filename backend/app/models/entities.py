from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import JSONB

from app.models.base import Base
from app.models.enums import AdminAuditAction, ApplicationStatus, DevelopmentRole, InvitationStatus, TeamStatus, TopicStatus, UserRole, enum_column


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = btrim(email) AND length(email) > 0", name="email_trimmed"),
        CheckConstraint("length(btrim(full_name)) > 0", name="full_name_nonempty"),
        CheckConstraint("(activation_token_hash IS NULL) = (activation_expires_at IS NULL)", name="activation_token_pair"),
        CheckConstraint("(password_reset_token_hash IS NULL) = (password_reset_expires_at IS NULL)", name="password_reset_token_pair"),
        CheckConstraint("password_reset_token_hash IS NULL OR (password_reset_issued_at IS NOT NULL AND password_reset_expires_at > password_reset_issued_at)", name="password_reset_time"),
        CheckConstraint("auth_version >= 0", name="auth_version_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320))
    hashed_password: Mapped[str] = mapped_column(String(255))
    entra_identity: Mapped[str | None] = mapped_column(String(73), unique=True)
    activation_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    activation_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_reset_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    password_reset_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_reset_issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    auth_version: Mapped[int] = mapped_column(default=0, server_default="0")
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    role: Mapped[UserRole] = mapped_column(enum_column(UserRole, "user_role"))
    full_name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdminAuditEvent(Base):
    __tablename__ = "admin_audit_events"
    __table_args__ = (
        Index("ix_admin_audit_events_actor_id_id", "actor_id", "id"),
        Index("ix_admin_audit_events_action_id", "action", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    action: Mapped[AdminAuditAction] = mapped_column(enum_column(AdminAuditAction, "admin_audit_action"))
    target_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    details: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuthRateLimit(Base):
    __tablename__ = "auth_rate_limits"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempts: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class StudyProgram(Base):
    __tablename__ = "study_programs"
    __table_args__ = (
        CheckConstraint("code = upper(btrim(code)) AND length(code) > 0", name="code_normalized"),
        CheckConstraint("length(btrim(name)) > 0", name="name_nonempty"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200))


class StudentProfile(Base):
    __tablename__ = "student_profiles"
    __table_args__ = (CheckConstraint("length(btrim(student_id)) > 0", name="student_id_nonempty"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), unique=True)
    student_id: Mapped[str] = mapped_column(String(100), unique=True)
    program_id: Mapped[int | None] = mapped_column(ForeignKey("study_programs.id", ondelete="RESTRICT"), index=True)
    primary_role: Mapped[DevelopmentRole] = mapped_column(enum_column(DevelopmentRole, "development_role"))
    gpa: Mapped[float | None]
    bio: Mapped[str | None] = mapped_column(Text)
    preferred_methodologies: Mapped[str | None] = mapped_column(Text)
    skills: Mapped[list["StudentSkill"]] = relationship(lazy="raise")
    interests: Mapped[list["StudentInterest"]] = relationship(lazy="raise")


class SupervisorProfile(Base):
    __tablename__ = "supervisor_profiles"
    __table_args__ = (CheckConstraint("max_teams >= 0", name="max_teams_nonnegative"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True)
    max_teams: Mapped[int] = mapped_column(default=0, server_default="0")
    department: Mapped[str | None] = mapped_column(String(200))
    bio: Mapped[str | None] = mapped_column(Text)


class Skill(Base):
    __tablename__ = "skills"
    __table_args__ = (
        CheckConstraint("name = btrim(name) AND length(name) > 0", name="name_trimmed"),
        CheckConstraint("length(btrim(category)) > 0", name="category_nonempty"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(100))


class Interest(Base):
    __tablename__ = "interests"
    __table_args__ = (CheckConstraint("name = btrim(name) AND length(name) > 0", name="name_trimmed"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))


class SupervisorInterest(Base):
    __tablename__ = "supervisor_interests"

    supervisor_id: Mapped[int] = mapped_column(ForeignKey("supervisor_profiles.user_id", ondelete="RESTRICT"), primary_key=True)
    interest_id: Mapped[int] = mapped_column(ForeignKey("interests.id", ondelete="RESTRICT"), primary_key=True, index=True)


class StudentSkill(Base):
    __tablename__ = "student_skills"
    __table_args__ = (
        UniqueConstraint("profile_id", "skill_id"),
        CheckConstraint("proficiency_level BETWEEN 1 AND 5", name="proficiency_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="RESTRICT"))
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="RESTRICT"), index=True)
    proficiency_level: Mapped[int]


class StudentInterest(Base):
    __tablename__ = "student_interests"

    profile_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="RESTRICT"), primary_key=True)
    interest_id: Mapped[int] = mapped_column(ForeignKey("interests.id", ondelete="RESTRICT"), primary_key=True, index=True)


class Topic(Base):
    __tablename__ = "topics"
    __table_args__ = (
        CheckConstraint("max_team_size BETWEEN 1 AND 3", name="max_team_size_range"),
        CheckConstraint("length(btrim(title)) > 0", name="title_nonempty"),
        Index("ix_topics_supervisor_id_status", "supervisor_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    supervisor_id: Mapped[int] = mapped_column(ForeignKey("supervisor_profiles.user_id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    expected_deliverables: Mapped[str] = mapped_column(Text)
    max_team_size: Mapped[int] = mapped_column(default=3, server_default="3")
    status: Mapped[TopicStatus] = mapped_column(enum_column(TopicStatus, "topic_status"), default=TopicStatus.AVAILABLE, server_default="AVAILABLE")
    prerequisites: Mapped[list["TopicPrerequisite"]] = relationship(lazy="raise")
    interests: Mapped[list["TopicInterest"]] = relationship(lazy="raise")
    roles: Mapped[list["TopicRole"]] = relationship(lazy="raise")


class TopicPrerequisite(Base):
    __tablename__ = "topic_prerequisites"
    __table_args__ = (
        UniqueConstraint("topic_id", "skill_id"),
        CheckConstraint("min_proficiency BETWEEN 1 AND 5", name="proficiency_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="RESTRICT"))
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="RESTRICT"), index=True)
    min_proficiency: Mapped[int]


class TopicInterest(Base):
    __tablename__ = "topic_interests"

    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="RESTRICT"), primary_key=True)
    interest_id: Mapped[int] = mapped_column(ForeignKey("interests.id", ondelete="RESTRICT"), primary_key=True, index=True)


class TopicRole(Base):
    __tablename__ = "topic_roles"

    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="RESTRICT"), primary_key=True)
    role: Mapped[DevelopmentRole] = mapped_column(enum_column(DevelopmentRole, "development_role"), primary_key=True)


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = (
        CheckConstraint("length(btrim(name)) > 0", name="name_nonempty"),
        CheckConstraint("max_team_size BETWEEN 1 AND 3", name="max_team_size_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    leader_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="RESTRICT"), index=True)
    max_team_size: Mapped[int] = mapped_column(default=3, server_default="3")
    status: Mapped[TeamStatus] = mapped_column(enum_column(TeamStatus, "team_status"), default=TeamStatus.FORMING, server_default="FORMING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    members: Mapped[list["TeamMember"]] = relationship(lazy="raise")


class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = (
        UniqueConstraint("team_id", "profile_id"),
        Index("ix_team_members_team_id_invitation_status", "team_id", "invitation_status"),
        Index("uq_team_members_accepted_profile", "profile_id", unique=True, postgresql_where=text("invitation_status = 'ACCEPTED'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="RESTRICT"))
    profile_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="RESTRICT"))
    role_in_team: Mapped[DevelopmentRole] = mapped_column(enum_column(DevelopmentRole, "development_role"))
    invitation_status: Mapped[InvitationStatus] = mapped_column(enum_column(InvitationStatus, "invitation_status"), default=InvitationStatus.INVITED, server_default="INVITED")


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        CheckConstraint("length(btrim(justification)) > 0", name="justification_nonempty"),
        CheckConstraint("status != 'REJECTED' OR (feedback IS NOT NULL AND length(btrim(feedback)) > 0)", name="rejection_feedback"),
        CheckConstraint(
            "(status = 'PENDING' AND decided_at IS NULL) OR "
            "(status IN ('APPROVED', 'REJECTED', 'WITHDRAWN') AND decided_at IS NOT NULL AND decided_at >= submitted_at)",
            name="decision_time",
        ),
        Index("ix_applications_topic_id_status", "topic_id", "status"),
        Index("ix_applications_team_id_status", "team_id", "status"),
        Index("uq_applications_active_pair", "team_id", "topic_id", unique=True, postgresql_where=text("status IN ('PENDING', 'APPROVED')")),
        Index("uq_applications_pending_team", "team_id", unique=True, postgresql_where=text("status = 'PENDING'")),
        Index("uq_applications_approved_team", "team_id", unique=True, postgresql_where=text("status = 'APPROVED'")),
        Index("uq_applications_approved_topic", "topic_id", unique=True, postgresql_where=text("status = 'APPROVED'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="RESTRICT"))
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="RESTRICT"))
    justification: Mapped[str] = mapped_column(Text)
    submission_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[ApplicationStatus] = mapped_column(enum_column(ApplicationStatus, "application_status"), default=ApplicationStatus.PENDING, server_default="PENDING")
    feedback: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


Index("uq_users_email_lower", func.lower(User.email), unique=True)
Index("uq_skills_name_lower", func.lower(Skill.name), unique=True)
Index("uq_interests_name_lower", func.lower(Interest.name), unique=True)
