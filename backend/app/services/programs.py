from fastapi import HTTPException
from sqlalchemy import select

from app.models import StudentProfile, StudyProgram, Team, TeamMember, User
from app.models.enums import InvitationStatus
from app.schemas.programs import ProgramOut
from app.services.profiles import get_profile
from app.services.roles import verify_administrator
from app.services.workflow import accessible_teams, student_profile, workflow_transaction


async def verify_program_admin(session, actor_id):
    await session.scalar(select(User).where(User.id == actor_id).with_for_update(read=True).execution_options(populate_existing=True))
    await verify_administrator(session, actor_id)


async def list_programs(session):
    return [ProgramOut.model_validate(item) for item in await session.scalars(select(StudyProgram).order_by(StudyProgram.code))]


@workflow_transaction
async def save_program(session, actor_id, data, program_id=None):
    await verify_program_admin(session, actor_id)
    if program_id is None:
        program = StudyProgram(**data.model_dump())
        session.add(program)
    else:
        program = await session.scalar(select(StudyProgram).where(StudyProgram.id == program_id).with_for_update().execution_options(populate_existing=True))
        if program is None:
            raise HTTPException(status_code=404, detail="Study program not found")
        program.code, program.name = data.code, data.name
    await session.flush()
    return ProgramOut.model_validate(program)


@workflow_transaction
async def assign_program(session, actor_id, user_id, program_id):
    await verify_program_admin(session, actor_id)
    profile = await student_profile(session, user_id, lock=True)
    teams = list(await session.scalars(select(Team).where(Team.id.in_(accessible_teams(profile.id))).order_by(Team.id).with_for_update().execution_options(populate_existing=True)))
    program = await session.scalar(select(StudyProgram).where(StudyProgram.id == program_id).with_for_update(read=True, key_share=True))
    if program is None:
        raise HTTPException(status_code=404, detail="Study program not found")
    if teams and profile.program_id is not None and profile.program_id != program_id:
        raise HTTPException(status_code=409, detail="An accepted team member's confirmed program cannot be changed")
    for team in teams:
        member_ids = select(TeamMember.profile_id).where(TeamMember.team_id == team.id, TeamMember.invitation_status == InvitationStatus.ACCEPTED)
        known = list(await session.scalars(select(StudentProfile.program_id).where(StudentProfile.id != profile.id, (StudentProfile.id.in_(member_ids)) | (StudentProfile.id == team.leader_id), StudentProfile.program_id.is_not(None))))
        if any(value != program_id for value in known):
            raise HTTPException(status_code=409, detail="Study program conflicts with existing team members")
    profile.program_id = program_id
    await session.flush()
    return await get_profile(session, user_id)
