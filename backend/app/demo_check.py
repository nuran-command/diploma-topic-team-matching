import argparse
import csv
import io
import json
from secrets import token_hex

import httpx


def request(client, method, path, expected=200, token=None, **kwargs):
    headers = kwargs.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = client.request(method, "/api/v1" + path, headers=headers, **kwargs)
    if response.status_code != expected:
        raise RuntimeError(
            f"{method} {path}: expected {expected}, received {response.status_code}"
        )
    if expected == 204:
        return None
    return response.json()


def login(client, email, password):
    result = request(
        client, "POST", "/auth/login", json={"email": email, "password": password}
    )
    return result["access_token"]


def import_users(client, admin, role, records):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(records[0]))
    writer.writeheader()
    writer.writerows(records)
    content = stream.getvalue().encode("utf-8")
    headers = {"Content-Type": "text/csv"}
    preview = request(
        client,
        "POST",
        f"/admin/imports/preview?role={role}",
        token=admin,
        headers=headers,
        content=content,
    )
    assert preview["can_import"] and not preview["persisted"]
    headers["X-Import-Preview-Token"] = preview["confirmation_token"]
    result = request(
        client,
        "POST",
        f"/admin/imports/confirm?role={role}",
        201,
        admin,
        headers=headers,
        content=content,
    )
    request(
        client,
        "POST",
        f"/admin/imports/confirm?role={role}",
        409,
        admin,
        headers=headers,
        content=content,
    )
    return result["users"]


def activate_user(client, admin, user, password):
    credentials = {"email": user["email"], "password": password}
    request(client, "POST", "/auth/login", 401, json=credentials)
    issued = request(
        client,
        "POST",
        f"/admin/users/{user['id']}/activation",
        token=admin,
        json={"identity_confirmed": True},
    )
    payload = {"token": issued["activation_token"], "password": password}
    request(client, "POST", "/auth/activate", 204, json=payload)
    request(client, "POST", "/auth/activate", 400, json=payload)
    return login(client, user["email"], password)


def check_demo(base_url):
    suffix = token_hex(6)
    password = "AuditOwner-" + token_hex(16)
    with httpx.Client(base_url=base_url.rstrip("/"), timeout=30) as client:
        for path in ("/health", "/docs", "/openapi.json"):
            response = client.get(path)
            assert response.status_code == 200, path
        admin = login(client, "demo.admin@astanait.edu.kz", "DemoAdmin2026!")
        foreign_supervisor = login(
            client, "demo.supervisor.web@astanait.edu.kz", "DemoTeacher2026!"
        )
        request(
            client,
            "POST",
            "/auth/register",
            403,
            json={
                "email": f"audit-register-{suffix}@astanait.edu.kz",
                "full_name": "Audit registration",
                "password": password,
            },
        )
        supervisor = import_users(
            client,
            admin,
            "SUPERVISOR",
            [
                {
                    "email": f"audit-supervisor-{suffix}@astanait.edu.kz",
                    "full_name": "Audit supervisor",
                    "department": "Software Engineering",
                }
            ],
        )[0]
        students = []
        for index, role in enumerate(("BACKEND", "FRONTEND")):
            students.append(
                {
                    "email": f"audit-student-{suffix}-{index}@astanait.edu.kz",
                    "full_name": f"Audit student {index}",
                    "student_id": f"AUDIT-{suffix}-{index}",
                    "program_code": "SE",
                    "primary_role": role,
                }
            )
        accounts = import_users(client, admin, "STUDENT", students)
        supervisor_token = activate_user(client, admin, supervisor, password)
        student_tokens = [
            activate_user(client, admin, account, password) for account in accounts
        ]
        skills = request(client, "GET", "/skills", token=admin)
        interests = request(client, "GET", "/interests", token=admin)
        skill_ids = [
            next(item["id"] for item in skills if item["name"] == name)
            for name in ("Python", "React")
        ]
        interest_id = interests[0]["id"]
        for index, token in enumerate(student_tokens):
            profile = request(
                client,
                "PUT",
                "/profiles/me",
                token=token,
                json={
                    "student_id": students[index]["student_id"],
                    "primary_role": students[index]["primary_role"],
                    "skills": [{"skill_id": skill_ids[index], "proficiency": 4}],
                    "interest_ids": [interest_id],
                },
            )
            assert profile["program"]["code"] == "SE"
        request(
            client,
            "PUT",
            f"/admin/supervisors/{supervisor['id']}/quota",
            token=admin,
            json={"max_teams": 1},
        )
        topic = request(
            client,
            "POST",
            "/topics",
            201,
            supervisor_token,
            json={
                "title": f"Audit topic {suffix}",
                "description": "Disposable demo verification",
                "expected_deliverables": "Verified API workflow",
                "max_team_size": 2,
                "prerequisites": [
                    {"skill_id": value, "min_proficiency": 4} for value in skill_ids
                ],
                "required_roles": ["BACKEND", "FRONTEND"],
                "interest_ids": [interest_id],
            },
        )
        team = request(
            client,
            "POST",
            "/teams",
            201,
            student_tokens[0],
            json={"name": f"Audit team {suffix}", "max_team_size": 2},
        )
        invitation = request(
            client,
            "POST",
            f"/teams/{team['id']}/invitations",
            201,
            student_tokens[0],
            json={"user_id": accounts[1]["id"], "role_in_team": "FRONTEND"},
        )
        request(
            client,
            "POST",
            f"/invitations/{invitation['id']}/accept",
            token=student_tokens[1],
        )
        request(client, "GET", "/recommendations/topics", token=student_tokens[0])
        ranked = request(
            client,
            "GET",
            f"/recommendations/teams/{team['id']}/topics?limit=100",
            token=student_tokens[0],
        )
        recommended = next(
            item for item in ranked["items"] if item["topic"]["id"] == topic["id"]
        )
        assert (
            recommended["score"] == 100
            and recommended["explainability"]["missing_roles"] == []
        )
        application_path = f"/teams/{team['id']}/applications"
        application = request(
            client,
            "POST",
            application_path,
            201,
            student_tokens[0],
            json={
                "topic_id": topic["id"],
                "justification": "Both required roles and skills are covered",
            },
        )
        path = f"/applications/{application['id']}"
        roster = request(client, "GET", path + "/team", token=supervisor_token)
        assert len(roster["members"]) == 2
        request(client, "GET", path + "/team", 403, foreign_supervisor)
        request(
            client,
            "PUT",
            f"/teams/{team['id']}",
            409,
            student_tokens[0],
            json={"name": "Blocked edit", "max_team_size": 2},
        )
        request(
            client,
            "POST",
            path + "/reject",
            token=supervisor_token,
            json={"feedback": "Demonstrate rejection and resubmission"},
        )
        application = request(
            client,
            "POST",
            application_path,
            201,
            student_tokens[0],
            json={"topic_id": topic["id"], "justification": "Revised application"},
        )
        path = f"/applications/{application['id']}"
        approved = request(
            client, "POST", path + "/approve", token=supervisor_token, json={}
        )
        assert approved["status"] == "APPROVED"
        request(client, "POST", path + "/approve", 409, supervisor_token, json={})
        quota = request(
            client, "GET", f"/admin/supervisors/{supervisor['id']}/quota", token=admin
        )
        assert quota["approved_teams"] == 1 and quota["remaining_teams"] == 0
        request(
            client,
            "PUT",
            f"/admin/supervisors/{supervisor['id']}/quota",
            409,
            admin,
            json={"max_teams": 0},
        )
        assert (
            request(client, "GET", f"/topics/{topic['id']}", token=admin)["status"]
            == "ALLOCATED"
        )
        assert (
            request(client, "GET", "/teams/me", token=student_tokens[0])["status"]
            == "APPROVED"
        )
        return {
            "result": "passed",
            "team_id": team["id"],
            "topic_id": topic["id"],
            "application_id": application["id"],
            "supervisor_id": supervisor["id"],
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--allow-demo-writes", action="store_true")
    args = parser.parse_args()
    if not args.allow_demo_writes:
        parser.error(
            "This check creates disposable demo records; use --allow-demo-writes on an isolated seeded stand"
        )
    print(json.dumps(check_demo(args.base_url)))


if __name__ == "__main__":
    main()
