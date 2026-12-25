from enum import StrEnum

from sqlalchemy import Enum


class UserRole(StrEnum):
    STUDENT = "STUDENT"
    SUPERVISOR = "SUPERVISOR"
    DEPARTMENT_ADMIN = "DEPARTMENT_ADMIN"


class AdminAuditAction(StrEnum):
    ROLE_CHANGED = "ROLE_CHANGED"
    QUOTA_CHANGED = "QUOTA_CHANGED"
    CSV_IMPORTED = "CSV_IMPORTED"
    PASSWORD_RESET_ISSUED = "PASSWORD_RESET_ISSUED"
    ACCOUNT_DEACTIVATED = "ACCOUNT_DEACTIVATED"


class DevelopmentRole(StrEnum):
    FRONTEND = "FRONTEND"
    BACKEND = "BACKEND"
    FULLSTACK = "FULLSTACK"
    ML = "ML"
    MOBILE = "MOBILE"


class TopicStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    ALLOCATED = "ALLOCATED"
    ARCHIVED = "ARCHIVED"


class TeamStatus(StrEnum):
    FORMING = "FORMING"
    LOCKED = "LOCKED"
    APPROVED = "APPROVED"


class InvitationStatus(StrEnum):
    INVITED = "INVITED"
    ACCEPTED = "ACCEPTED"
    DECLINED = "DECLINED"
    LEFT = "LEFT"


class ApplicationStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


def enum_column(enum: type[StrEnum], name: str) -> Enum:
    return Enum(enum, name=name, native_enum=False, create_constraint=True, validate_strings=True)
