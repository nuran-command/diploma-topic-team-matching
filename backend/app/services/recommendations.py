from fastapi import HTTPException
from sqlalchemy import or_, select
from starlette.concurrency import run_in_threadpool

from app.core.security import PENDING_ACTIVATION_PASSWORD
from app.models import StudentProfile, Team, TeamMember, Topic, User
from app.models.enums import InvitationStatus, TeamStatus, TopicStatus, UserRole
from app.schemas.recommendations import TeammateRecommendations, TeamTopicRecommendations, TopicRecommendations
from app.services.matching import compare_team_topic_coverage, rank_teammates, rank_team_topics, rank_topics
from app.services.profiles import profile_query, profile_views
from app.services.topics import get_topic, topic_query, topic_views
from app.services.workflow import has_membership, require_program, student_profile, validate_team_program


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


async def team_recommendation_context(session, user_id, team_id):
    profile = await student_profile(session, user_id)
    team = await session.scalar(select(Team).where(Team.id == team_id).with_for_update(read=True))
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found")
    members = (await session.execute(select(TeamMember.profile_id, TeamMember.role_in_team).where(TeamMember.team_id == team.id, TeamMember.invitation_status == InvitationStatus.ACCEPTED))).all()
    roles = dict(members)
    if profile.id not in roles:
        raise HTTPException(status_code=403, detail="Only accepted team members can request team recommendations")
    if team.status != TeamStatus.FORMING:
        raise HTTPException(status_code=409, detail="Topic recommendations require a forming team")
    program_id = await validate_team_program(session, team)
    rows = (await session.execute(profile_query().where(StudentProfile.id.in_(roles)).order_by(StudentProfile.user_id))).all()
    if len(rows) != len(members) or team.leader_id not in roles:
        raise HTTPException(status_code=409, detail="Team requires a valid accepted student roster including its leader")
    context = await profile_views(session, rows)
    return team, program_id, context, [roles[row[0].id] for row in rows]


async def recommend_team_topics(session, user_id, team_id, offset, limit):
    team, _, context, roles = await team_recommendation_context(session, user_id, team_id)
    candidates = (await session.execute(topic_query().where(Topic.status == TopicStatus.AVAILABLE, Topic.max_team_size >= len(context)))).all()
    topics = await topic_views(session, [row for row in candidates if row.remaining_teams > 0])
    ranked = await run_in_threadpool(rank_team_topics, context, roles, topics)
    return TeamTopicRecommendations(team_id=team.id, member_user_ids=[item.user_id for item in context], items=ranked[offset:offset + limit], total=len(ranked), offset=offset, limit=limit)


async def preview_team_candidate(session, user_id, team_id, topic_id, candidate_user_id, role_in_team):
    team, program_id, context, roles = await team_recommendation_context(session, user_id, team_id)
    if len(context) >= team.max_team_size:
        raise HTTPException(status_code=409, detail="Team is full")

    topic = await get_topic(session, topic_id)
    if topic.status != TopicStatus.AVAILABLE or topic.supervisor.remaining_teams <= 0:
        raise HTTPException(status_code=409, detail="Topic is not available for recommendations")
    if len(context) >= topic.max_team_size:
        raise HTTPException(status_code=409, detail="Adding the candidate would exceed topic capacity")
    available_supervisor = await session.scalar(select(User.id).where(
        User.id == topic.supervisor_id,
        User.role == UserRole.SUPERVISOR,
        User.deactivated_at.is_(None),
        User.hashed_password != PENDING_ACTIVATION_PASSWORD,
    ))
    if available_supervisor is None:
        raise HTTPException(status_code=409, detail="Topic supervisor is not available")

    query = profile_query().where(
        StudentProfile.user_id == candidate_user_id,
        User.deactivated_at.is_(None),
        User.hashed_password != PENDING_ACTIVATION_PASSWORD,
    )
    candidate_row = (await session.execute(query)).one_or_none()
    if candidate_row is None:
        raise HTTPException(status_code=404, detail="Candidate student profile not found")
    candidate_profile = candidate_row[0]
    if require_program(candidate_profile) != program_id:
        raise HTTPException(status_code=409, detail="Team and candidate must have the same study program")
    if await has_membership(session, candidate_profile.id):
        raise HTTPException(status_code=409, detail="Candidate already belongs to a team")

    invitation = await session.scalar(select(TeamMember).where(
        TeamMember.team_id == team.id, TeamMember.profile_id == candidate_profile.id,
    ))
    candidate_role = role_in_team or candidate_profile.primary_role
    if invitation is not None:
        if invitation.invitation_status != InvitationStatus.INVITED:
            raise HTTPException(status_code=409, detail="Candidate has a closed invitation for this team")
        if role_in_team is not None and role_in_team != invitation.role_in_team:
            raise HTTPException(status_code=409, detail="Role must match the pending invitation")
        candidate_role = invitation.role_in_team

    candidate = (await profile_views(session, [candidate_row]))[0]
    return await run_in_threadpool(compare_team_topic_coverage, team.id, context, roles, candidate, candidate_role, topic)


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
