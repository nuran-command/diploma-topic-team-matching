from functools import wraps

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import StudentProfile, StudyProgram, Team, TeamMember, User
from app.models.enums import InvitationStatus, UserRole
from app.schemas.workflow import InvitationOut, TeamOut
from app.schemas.programs import ProgramOut


def workflow_transaction(operation):
    @wraps(operation)
    async def execute(session, *args, **kwargs):
        try:
            result = await operation(session, *args, **kwargs)
            await session.commit()
            return result
        except IntegrityError as exception:
            await session.rollback()
            raise HTTPException(status_code=409, detail="Workflow integrity conflict; reload the current state") from exception
        except DBAPIError as exception:
            await session.rollback()
            raise HTTPException(status_code=503, detail="Temporary database failure; reload the current state before retrying") from exception
        except BaseException:
            await session.rollback()
            raise
    return execute


async def student_profile(session, user_id, lock=False):
    query = select(StudentProfile).join(User, User.id == StudentProfile.user_id).where(StudentProfile.user_id == user_id, User.role == UserRole.STUDENT)
    if lock:
        query = query.with_for_update(of=StudentProfile)
    profile = await session.scalar(query.execution_options(populate_existing=True))
    if profile is None:
        raise HTTPException(status_code=404, detail="Student profile not found")
    return profile


async def locked_team(session, team_id):
    team = await session.scalar(select(Team).where(Team.id == team_id).with_for_update().execution_options(populate_existing=True))
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found")
    return team


async def has_membership(session, profile_id):
    return await session.scalar(select(TeamMember.id).where(TeamMember.profile_id == profile_id, TeamMember.invitation_status == InvitationStatus.ACCEPTED).limit(1)) is not None or await session.scalar(select(Team.id).where(Team.leader_id == profile_id).limit(1)) is not None


async def require_leader(session, team, profile_id):
    accepted = await session.scalar(select(TeamMember.id).where(TeamMember.team_id == team.id, TeamMember.profile_id == profile_id, TeamMember.invitation_status == InvitationStatus.ACCEPTED))
    if team.leader_id != profile_id or accepted is None:
        raise HTTPException(status_code=403, detail="Only the accepted team leader can perform this operation")


async def accepted_count(session, team_id):
    return await session.scalar(select(func.count()).select_from(TeamMember).where(TeamMember.team_id == team_id, TeamMember.invitation_status == InvitationStatus.ACCEPTED))


def require_program(profile):
    if profile.program_id is None:
        raise HTTPException(status_code=409, detail="Department administrator must confirm the student's study program")
    return profile.program_id


async def team_program_id(session, team):
    value = await session.scalar(select(StudentProfile.program_id).where(StudentProfile.id == team.leader_id))
    if value is None:
        raise HTTPException(status_code=409, detail="Department administrator must confirm the team leader's study program")
    return value


async def validate_team_program(session, team):
    program_id = await team_program_id(session, team)
    programs = list(await session.scalars(select(StudentProfile.program_id).join(TeamMember, TeamMember.profile_id == StudentProfile.id).where(TeamMember.team_id == team.id, TeamMember.invitation_status == InvitationStatus.ACCEPTED)))
    if not 1 <= len(programs) <= min(team.max_team_size, 3) or any(value != program_id for value in programs):
        raise HTTPException(status_code=409, detail="Team requires one to three accepted students from the same confirmed study program")
    return program_id


def accessible_teams(profile_id):
    membership = select(TeamMember.team_id).where(TeamMember.profile_id == profile_id, TeamMember.invitation_status == InvitationStatus.ACCEPTED)
    return select(Team.id).where(or_(Team.leader_id == profile_id, Team.id.in_(membership)))


def invitation_query():
    return select(TeamMember.id, TeamMember.team_id, Team.name.label("team_name"), StudentProfile.user_id, User.full_name, TeamMember.role_in_team, TeamMember.invitation_status).join(Team, Team.id == TeamMember.team_id).join(StudentProfile, StudentProfile.id == TeamMember.profile_id).join(User, User.id == StudentProfile.user_id)


async def invitation_view(session, invitation_id):
    row = (await session.execute(invitation_query().where(TeamMember.id == invitation_id))).mappings().one()
    return InvitationOut(**row)


async def team_view(session, team_id):
    row = (await session.execute(select(Team, StudentProfile.user_id).join(StudentProfile, StudentProfile.id == Team.leader_id).where(Team.id == team_id))).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Team not found")
    team, leader_user_id = row
    program = await session.scalar(select(StudyProgram).join(StudentProfile, StudentProfile.program_id == StudyProgram.id).where(StudentProfile.id == team.leader_id))
    members = (await session.execute(invitation_query().where(TeamMember.team_id == team.id).order_by(TeamMember.id))).mappings()
    return TeamOut(id=team.id, name=team.name, leader_user_id=leader_user_id, max_team_size=team.max_team_size, status=team.status, created_at=team.created_at, members=[InvitationOut(**member) for member in members], program=ProgramOut.model_validate(program) if program else None)
