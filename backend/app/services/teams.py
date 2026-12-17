from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import Application, Team, TeamMember
from app.models.enums import ApplicationStatus, InvitationStatus, TeamStatus
from app.schemas.workflow import InvitationPage
from app.services.workflow import accepted_count, accessible_teams, has_membership, invitation_query, invitation_view, locked_team, require_leader, require_program, student_profile, team_view, validate_team_program, workflow_transaction


def require_forming(team):
    if team.status != TeamStatus.FORMING:
        raise HTTPException(status_code=409, detail="Team roster is locked")


@workflow_transaction
async def leave_team(session, user_id, team_id):
    profile = await student_profile(session, user_id, lock=True)
    team = await locked_team(session, team_id)
    member = await session.scalar(
        select(TeamMember)
        .where(TeamMember.team_id == team.id, TeamMember.profile_id == profile.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if member is None or member.invitation_status not in (
        InvitationStatus.ACCEPTED,
        InvitationStatus.LEFT,
    ):
        raise HTTPException(status_code=403, detail="Only an accepted member can leave this team")
    if member.invitation_status == InvitationStatus.LEFT:
        raise HTTPException(status_code=409, detail="Student has already left this team")
    if team.leader_id == profile.id:
        raise HTTPException(status_code=403, detail="Team leader cannot leave the team")
    require_forming(team)
    active_application = await session.scalar(
        select(Application.id).where(
            Application.team_id == team.id,
            Application.status.in_([ApplicationStatus.PENDING, ApplicationStatus.APPROVED]),
        ).limit(1)
    )
    if active_application is not None:
        raise HTTPException(status_code=409, detail="Team has an active application")
    member.invitation_status = InvitationStatus.LEFT
    await session.flush()
    return await invitation_view(session, member.id)


@workflow_transaction
async def create_team(session, user_id, data):
    profile = await student_profile(session, user_id, lock=True)
    require_program(profile)
    if await has_membership(session, profile.id):
        raise HTTPException(status_code=409, detail="Student already belongs to a team")
    team = Team(leader_id=profile.id, **data.model_dump())
    session.add(team)
    await session.flush()
    session.add(TeamMember(team_id=team.id, profile_id=profile.id, role_in_team=profile.primary_role, invitation_status=InvitationStatus.ACCEPTED))
    await session.flush()
    return await team_view(session, team.id)


async def get_team(session, user_id, team_id=None):
    profile = await student_profile(session, user_id)
    ids = list(await session.scalars(accessible_teams(profile.id)))
    if team_id is None:
        if not ids:
            raise HTTPException(status_code=404, detail="Student has no team")
        if len(ids) != 1:
            raise HTTPException(status_code=409, detail="Conflicting team memberships")
        team_id = ids[0]
    elif team_id not in ids:
        exists = await session.get(Team, team_id)
        raise HTTPException(status_code=403 if exists else 404, detail="Team is not accessible" if exists else "Team not found")
    return await team_view(session, team_id)


@workflow_transaction
async def update_team(session, user_id, team_id, data):
    profile = await student_profile(session, user_id)
    team = await locked_team(session, team_id)
    await require_leader(session, team, profile.id)
    require_forming(team)
    await validate_team_program(session, team)
    if data.max_team_size < await accepted_count(session, team.id):
        raise HTTPException(status_code=409, detail="Team size cannot be below the accepted roster size")
    team.name = data.name
    team.max_team_size = data.max_team_size
    await session.flush()
    return await team_view(session, team.id)


@workflow_transaction
async def send_invitation(session, user_id, team_id, data):
    actor = await student_profile(session, user_id)
    recipient = await student_profile(session, data.user_id, lock=True)
    team = await locked_team(session, team_id)
    await require_leader(session, team, actor.id)
    require_forming(team)
    program_id = await validate_team_program(session, team)
    if require_program(recipient) != program_id:
        raise HTTPException(status_code=409, detail="Invitations require students from the same study program")
    if await has_membership(session, recipient.id):
        raise HTTPException(status_code=409, detail="Student already belongs to a team")
    existing = await session.scalar(select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.profile_id == recipient.id).with_for_update())
    if existing is not None:
        raise HTTPException(status_code=409, detail="An invitation for this student already exists")
    invitation = TeamMember(team_id=team.id, profile_id=recipient.id, role_in_team=data.role_in_team or recipient.primary_role)
    session.add(invitation)
    await session.flush()
    return await invitation_view(session, invitation.id)


async def list_invitations(session, user_id, status, offset, limit):
    profile = await student_profile(session, user_id)
    query = invitation_query().where(TeamMember.profile_id == profile.id)
    if status is not None:
        query = query.where(TeamMember.invitation_status == status)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await session.execute(query.order_by(TeamMember.id).offset(offset).limit(limit))).mappings()
    return InvitationPage(items=list(rows), total=total, offset=offset, limit=limit)


@workflow_transaction
async def decide_invitation(session, user_id, invitation_id, accept):
    profile = await student_profile(session, user_id, lock=True)
    reference = (await session.execute(select(TeamMember.team_id, TeamMember.profile_id).where(TeamMember.id == invitation_id))).one_or_none()
    if reference is None:
        raise HTTPException(status_code=404, detail="Invitation not found")
    if reference.profile_id != profile.id:
        raise HTTPException(status_code=403, detail="Only the recipient can decide this invitation")
    team = await locked_team(session, reference.team_id)
    invitation = await session.scalar(select(TeamMember).where(TeamMember.id == invitation_id).with_for_update().execution_options(populate_existing=True))
    if invitation.invitation_status != InvitationStatus.INVITED:
        raise HTTPException(status_code=409, detail="Invitation has already been decided")
    if accept:
        require_forming(team)
        program_id = await validate_team_program(session, team)
        if require_program(profile) != program_id:
            raise HTTPException(status_code=409, detail="Team and student study programs do not match")
        if await has_membership(session, profile.id):
            raise HTTPException(status_code=409, detail="Student already belongs to a team")
        if await accepted_count(session, team.id) >= team.max_team_size:
            raise HTTPException(status_code=409, detail="Team is full")
    invitation.invitation_status = InvitationStatus.ACCEPTED if accept else InvitationStatus.DECLINED
    await session.flush()
    return await invitation_view(session, invitation.id)
