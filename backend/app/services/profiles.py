from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Interest, Skill, StudentInterest, StudentProfile, StudentSkill, StudyProgram, User
from app.models.enums import DevelopmentRole, UserRole
from app.schemas.catalogs import InterestOut
from app.schemas.profiles import ProfileOut, ProfilePage, ProfilePublic, ProfileSkillOut, ProfileWrite
from app.schemas.programs import ProgramOut
from app.services.catalogs import validate_catalog_ids


def profile_query():
    return select(StudentProfile, User.full_name).join(User, User.id == StudentProfile.user_id).where(User.role == UserRole.STUDENT)


async def profile_views(session: AsyncSession, rows) -> list[ProfilePublic]:
    if not rows:
        return []
    profile_ids = [profile.id for profile, name in rows]
    program_ids = {profile.program_id for profile, name in rows if profile.program_id is not None}
    programs = {item.id: ProgramOut.model_validate(item) for item in await session.scalars(select(StudyProgram).where(StudyProgram.id.in_(program_ids)))} if program_ids else {}
    skills = defaultdict(list)
    query = (
        select(StudentSkill.profile_id, StudentSkill.skill_id, Skill.name, Skill.category, StudentSkill.proficiency_level)
        .join(Skill, Skill.id == StudentSkill.skill_id)
        .where(StudentSkill.profile_id.in_(profile_ids))
        .order_by(StudentSkill.profile_id, StudentSkill.skill_id)
    )
    for profile_id, skill_id, name, category, proficiency in await session.execute(query):
        skills[profile_id].append(ProfileSkillOut(skill_id=skill_id, name=name, category=category, proficiency=proficiency))
    interests = defaultdict(list)
    query = (
        select(StudentInterest.profile_id, Interest.id, Interest.name)
        .join(Interest, Interest.id == StudentInterest.interest_id)
        .where(StudentInterest.profile_id.in_(profile_ids))
        .order_by(StudentInterest.profile_id, Interest.id)
    )
    for profile_id, interest_id, name in await session.execute(query):
        interests[profile_id].append(InterestOut(id=interest_id, name=name))
    return [
        ProfilePublic(
            program=programs.get(profile.program_id),
            user_id=profile.user_id,
            full_name=name,
            primary_role=profile.primary_role,
            bio=profile.bio,
            preferred_methodologies=profile.preferred_methodologies,
            skills=skills[profile.id],
            interests=interests[profile.id],
        )
        for profile, name in rows
    ]


async def get_profile(session: AsyncSession, user_id: int) -> ProfilePublic:
    rows = (await session.execute(profile_query().where(StudentProfile.user_id == user_id))).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Student profile not found")
    return (await profile_views(session, rows))[0]


async def get_own_profile(session: AsyncSession, user_id: int) -> ProfileOut:
    rows = (await session.execute(profile_query().where(StudentProfile.user_id == user_id))).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Student profile not found")
    profile = rows[0][0]
    public = (await profile_views(session, rows))[0]
    return ProfileOut(**public.model_dump(), student_id=profile.student_id, gpa=profile.gpa)


async def list_profiles(session: AsyncSession, primary_role: DevelopmentRole | None, offset: int, limit: int) -> ProfilePage:
    query = profile_query()
    if primary_role is not None:
        query = query.where(StudentProfile.primary_role == primary_role)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await session.execute(query.order_by(StudentProfile.user_id).offset(offset).limit(limit))).all()
    return ProfilePage(items=await profile_views(session, rows), total=total or 0, offset=offset, limit=limit)


async def save_profile(session: AsyncSession, user_id: int, data: ProfileWrite) -> ProfileOut:
    user = await session.scalar(select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True))
    if user is None or user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Only students can update their own profile")
    await validate_catalog_ids(session, [item.skill_id for item in data.skills], data.interest_ids)
    profile = await session.scalar(select(StudentProfile).where(StudentProfile.user_id == user_id))
    values = data.model_dump(exclude={"skills", "interest_ids"})
    if profile is None:
        profile = StudentProfile(user_id=user_id, **values)
        session.add(profile)
    else:
        for field, value in values.items():
            setattr(profile, field, value)
    try:
        await session.flush()
        await session.execute(delete(StudentSkill).where(StudentSkill.profile_id == profile.id))
        await session.execute(delete(StudentInterest).where(StudentInterest.profile_id == profile.id))
        session.add_all(StudentSkill(profile_id=profile.id, skill_id=item.skill_id, proficiency_level=item.proficiency) for item in data.skills)
        session.add_all(StudentInterest(profile_id=profile.id, interest_id=value) for value in data.interest_ids)
        await session.flush()
        response = await get_own_profile(session, user_id)
        await session.commit()
    except IntegrityError as exception:
        await session.rollback()
        if getattr(exception.orig, "sqlstate", None) == "23505":
            raise HTTPException(status_code=409, detail="Student ID already belongs to another profile")
        raise
    return response
