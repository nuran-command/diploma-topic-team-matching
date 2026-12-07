from app.models import StudentProfile, SupervisorProfile, Topic, User
from app.models.enums import DevelopmentRole, UserRole
from tests.helpers import authorization
from tests.program_helpers import study_program_id


async def workflow_cohort(session):
    program_id = await study_program_id(session)
    students = [User(email=f"flow-{index}@astanait.edu.kz", full_name=f"Student {index}", hashed_password="hash", role=UserRole.STUDENT) for index in range(8)]
    supervisors = [User(email=f"supervisor-{index}@astanait.edu.kz", full_name=f"Supervisor {index}", hashed_password="hash", role=UserRole.SUPERVISOR) for index in range(2)]
    session.add_all([*students, *supervisors])
    await session.flush()
    profiles = [StudentProfile(user_id=user.id, student_id=f"FLOW-{index}", primary_role=DevelopmentRole.BACKEND, program_id=program_id) for index, user in enumerate(students)]
    session.add_all([*profiles, *[SupervisorProfile(user_id=user.id, max_teams=1) for user in supervisors]])
    await session.flush()
    topics = [Topic(supervisor_id=supervisors[0 if index < 3 else 1].id, title=f"Topic {index}", description="Description", expected_deliverables="Results", max_team_size=3) for index in range(4)]
    session.add_all(topics)
    await session.commit()
    return dict(students=[user.id for user in students], profiles=[profile.id for profile in profiles], supervisors=[user.id for user in supervisors], topics=[topic.id for topic in topics], headers=[authorization(user) for user in students], supervisor_headers=[authorization(user) for user in supervisors])


async def create(client, data, student=0, size=3):
    response = await client.post("/api/v1/teams", json={"name": f"Team {student}", "max_team_size": size}, headers=data["headers"][student])
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def invite(client, data, team_id, leader=0, recipient=1):
    response = await client.post(f"/api/v1/teams/{team_id}/invitations", json={"user_id": data["students"][recipient], "role_in_team": "FRONTEND"}, headers=data["headers"][leader])
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def accept(client, data, invitation_id, recipient=1):
    response = await client.post(f"/api/v1/invitations/{invitation_id}/accept", headers=data["headers"][recipient])
    assert response.status_code == 200, response.text
    return response.json()


async def submit(client, data, team_id, leader=0, topic=0):
    response = await client.post(f"/api/v1/teams/{team_id}/applications", json={"topic_id": data["topics"][topic], "justification": "Our skills cover this project"}, headers=data["headers"][leader])
    assert response.status_code == 201, response.text
    return response.json()["id"]
