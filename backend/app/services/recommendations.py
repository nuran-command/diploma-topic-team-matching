from fastapi import HTTPException
from sqlalchemy import or_, select
from starlette.concurrency import run_in_threadpool

from app.models import StudentProfile, Team, TeamMember, Topic
from app.models.enums import InvitationStatus, TeamStatus, TopicStatus
from app.schemas.recommendations import TeammateRecommendations, TopicRecommendations
from app.services.matching import rank_teammates, rank_topics
from app.services.profiles import profile_query, profile_views
from app.services.topics import topic_query, topic_views
from app.services.workflow import require_program, validate_team_program


async def own_profile(session, user_id):
    rows = (await session.execute(profile_query().where(StudentProfile.user_id == user_id))).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Complete your student profile before requesting recommendations")
    return rows[0][0], (await profile_views(session, rows))[0]


async def recommend_topics(session, user_id, offset, limit):
    _, profile = await own_profile(session, user_id)
    rows = (await session.execute(topic_query().where(Topic.status == TopicStatus.AVAILABLE))).all()
    topics = await topic_views(session, [row for row in rows if row.remaining_teams > 0])
    ranked = await run_in_threadpool(rank_topics, profile, topics)
    return TopicRecommendations(items=ranked[offset:offset + limit], total=len(ranked), offset=offset, limit=limit)


async def teammate_context(session, profile, public):
    accepted = select(TeamMember.team_id).where(TeamMember.profile_id == profile.id, TeamMember.invitation_status == InvitationStatus.ACCEPTED)
    teams = list(await session.scalars(select(Team).where(or_(Team.leader_id == profile.id, Team.id.in_(accepted)))))
    if not teams:
        return None, [public], [public.primary_role]
    if len(teams) != 1:
        raise HTTPException(status_code=409, detail="Conflicting team memberships must be resolved before matching")
    team = teams[0]
    await validate_team_program(session, team)
    members = (await session.execute(select(TeamMember.profile_id, TeamMember.role_in_team).where(TeamMember.team_id == team.id, TeamMember.invitation_status == InvitationStatus.ACCEPTED))).all()
    member_roles = dict(members)
    ids = set(member_roles) | {team.leader_id}
    if team.status != TeamStatus.FORMING or len(ids) >= team.max_team_size:
        raise HTTPException(status_code=409, detail="Teammate recommendations require a forming team with free places")
    rows = (await session.execute(profile_query().where(StudentProfile.id.in_(ids)))).all()
    context = await profile_views(session, rows)
    roles = [member_roles.get(row[0].id, row[0].primary_role) for row in rows]
    return team.id, context, roles


async def recommend_teammates(session, user_id, offset, limit):
    profile, public = await own_profile(session, user_id)
    require_program(profile)
    team_id, context, roles = await teammate_context(session, profile, public)
    assigned = select(TeamMember.profile_id).where(TeamMember.invitation_status == InvitationStatus.ACCEPTED)
    leaders = select(Team.leader_id)
    rows = (await session.execute(profile_query().where(StudentProfile.user_id != user_id, StudentProfile.program_id == profile.program_id, StudentProfile.id.not_in(assigned), StudentProfile.id.not_in(leaders)))).all()
    candidates = await profile_views(session, rows)
    ranked = await run_in_threadpool(rank_teammates, context, roles, candidates)
    return TeammateRecommendations(items=ranked[offset:offset + limit], team_id=team_id, total=len(ranked), offset=offset, limit=limit)
