import argparse
import asyncio
import os

from sqlalchemy import func, select, text
from starlette.concurrency import run_in_threadpool

from app.core.default_catalogs import DEFAULT_INTERESTS, DEFAULT_SKILLS
from app.core.demo_data import DEMO_ADMIN, DEMO_DOMAIN, DEMO_PASSWORDS, DEMO_PROGRAMS, DEMO_STUDENT_PROGRAMS, DEMO_STUDENTS, DEMO_SUPERVISOR_PROFILES, DEMO_SUPERVISORS, DEMO_TOPICS
from app.core.security import hash_password
from app.models import Application, Interest, Skill, StudentInterest, StudentProfile, StudentSkill, StudyProgram, SupervisorInterest, SupervisorProfile, Team, TeamMember, Topic, TopicInterest, TopicPrerequisite, TopicRole, User
from app.models.enums import DevelopmentRole, InvitationStatus, TeamStatus, UserRole
from app.services.catalogs import lock_catalogs
from app.services.roles import lock_role_management


async def demo_catalogs(session):
    await lock_catalogs(session)
    skills = {item.name.casefold(): item for item in await session.scalars(select(Skill))}
    interests = {item.name.casefold(): item for item in await session.scalars(select(Interest))}
    for name, category in DEFAULT_SKILLS:
        if name.casefold() not in skills:
            skills[name.casefold()] = Skill(name=name, category=category)
            session.add(skills[name.casefold()])
    for name in DEFAULT_INTERESTS:
        if name.casefold() not in interests:
            interests[name.casefold()] = Interest(name=name)
            session.add(interests[name.casefold()])
    await session.flush()
    return skills, interests


async def seed_demo(session):
    try:
        await lock_role_management(session)
        await session.execute(text("SELECT pg_advisory_xact_lock(hashtext('diploma.demo_seed'))"))
        accounts = [(*DEMO_ADMIN, UserRole.DEPARTMENT_ADMIN)]
        accounts.extend((login, name, UserRole.SUPERVISOR) for login, name, quota in DEMO_SUPERVISORS)
        accounts.extend((login, name, UserRole.STUDENT) for login, name, role, skills, interests in DEMO_STUDENTS)
        emails = {f"{login}@{DEMO_DOMAIN}" for login, name, role in accounts}
        existing = set(await session.scalars(select(func.lower(User.email))))
        if emails <= existing:
            await session.commit()
            return "Demo dataset already exists; existing state preserved"
        if existing:
            raise RuntimeError("Demo seed requires an empty user database; use a separate demo Compose project or disable DEMO_SEED_ENABLED")
        skills, interests = await demo_catalogs(session)
        programs = {item.code: item for item in await session.scalars(select(StudyProgram))}
        for code, name in DEMO_PROGRAMS:
            if code not in programs:
                programs[code] = StudyProgram(code=code, name=name)
                session.add(programs[code])
        await session.flush()
        users = {}
        for login, name, role in accounts:
            password_hash = await run_in_threadpool(hash_password, DEMO_PASSWORDS[role])
            users[login] = User(email=f"{login}@{DEMO_DOMAIN}", full_name=name, role=role, hashed_password=password_hash)
        session.add_all(users.values())
        await session.flush()
        session.add_all(SupervisorProfile(user_id=users[login].id, max_teams=quota, department=metadata[0], bio=metadata[1]) for (login, name, quota), metadata in zip(DEMO_SUPERVISORS, DEMO_SUPERVISOR_PROFILES))
        profiles = []
        for index, (login, name, role, levels, domains) in enumerate(DEMO_STUDENTS):
            profile = StudentProfile(user_id=users[login].id, student_id=f"DEMO-2026-{index + 1:03d}", program_id=programs[DEMO_STUDENT_PROGRAMS[index]].id, primary_role=role, bio=f"Demo student interested in {', '.join(domains)}.", preferred_methodologies="Agile, iterative prototyping")
            profiles.append(profile)
            session.add(profile)
        await session.flush()
        for (login, _, _), (_, _, domains) in zip(DEMO_SUPERVISORS, DEMO_SUPERVISOR_PROFILES):
            session.add_all(SupervisorInterest(supervisor_id=users[login].id, interest_id=interests[name.casefold()].id) for name in domains)
        for profile, (_, _, _, levels, domains) in zip(profiles, DEMO_STUDENTS):
            session.add_all(StudentSkill(profile_id=profile.id, skill_id=skills[name.casefold()].id, proficiency_level=level) for name, level in levels.items())
            session.add_all(StudentInterest(profile_id=profile.id, interest_id=interests[name.casefold()].id) for name in domains)
        topics = []
        for title, supervisor, description, deliverables, size, prerequisites, roles, domains in DEMO_TOPICS:
            topic = Topic(supervisor_id=users[DEMO_SUPERVISORS[supervisor][0]].id, title=title, description=description, expected_deliverables=deliverables, max_team_size=size)
            topics.append(topic)
            session.add(topic)
        await session.flush()
        for topic, (_, _, _, _, _, prerequisites, roles, domains) in zip(topics, DEMO_TOPICS):
            session.add_all(TopicPrerequisite(topic_id=topic.id, skill_id=skills[name.casefold()].id, min_proficiency=level) for name, level in prerequisites.items())
            session.add_all(TopicRole(topic_id=topic.id, role=role) for role in roles)
            session.add_all(TopicInterest(topic_id=topic.id, interest_id=interests[name.casefold()].id) for name in domains)
        web_team = Team(name="Demo Web Research", leader_id=profiles[0].id, max_team_size=3)
        data_team = Team(name="Demo Learning Analytics", leader_id=profiles[5].id, max_team_size=3, status=TeamStatus.LOCKED)
        session.add_all([web_team, data_team])
        await session.flush()
        session.add_all([
            TeamMember(team_id=web_team.id, profile_id=profiles[0].id, role_in_team=DevelopmentRole.BACKEND, invitation_status=InvitationStatus.ACCEPTED),
            TeamMember(team_id=web_team.id, profile_id=profiles[1].id, role_in_team=DevelopmentRole.FRONTEND, invitation_status=InvitationStatus.ACCEPTED),
            TeamMember(team_id=web_team.id, profile_id=profiles[2].id, role_in_team=DevelopmentRole.ML, invitation_status=InvitationStatus.INVITED),
            TeamMember(team_id=data_team.id, profile_id=profiles[5].id, role_in_team=DevelopmentRole.ML, invitation_status=InvitationStatus.ACCEPTED),
            TeamMember(team_id=data_team.id, profile_id=profiles[7].id, role_in_team=DevelopmentRole.FRONTEND, invitation_status=InvitationStatus.ACCEPTED),
        ])
        await session.flush()
        from app.services.application_snapshots import capture_snapshot
        snapshot = await capture_snapshot(session, data_team.id, topics[2].id)
        session.add(Application(
            team_id=data_team.id,
            topic_id=topics[2].id,
            justification="We combine data analysis and frontend skills to explain learning outcome predictions to students and supervisors.",
            submission_snapshot=snapshot,
        ))
        await session.commit()
        return "Created demo dataset: 1 admin, 3 supervisors, 10 students, 6 topics, 2 teams, 1 pending invitation, 1 pending application"
    except BaseException:
        await session.rollback()
        raise


async def main():
    from app.core.database import engine, session_factory

    try:
        async with session_factory() as session:
            print(await seed_demo(session))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--if-enabled", action="store_true")
    args = parser.parse_args()
    if args.if_enabled and os.getenv("DEMO_SEED_ENABLED", "false").strip().lower() != "true":
        print("Demo seed disabled")
    else:
        asyncio.run(main())
