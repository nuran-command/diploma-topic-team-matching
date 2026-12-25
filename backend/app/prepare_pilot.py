import argparse
import re
import csv
import json
import platform
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from random import Random
from secrets import token_hex

from app.evaluate_matching import rank_case
from app.models.enums import TopicStatus
from app.schemas.profiles import ProfilePublic
from app.schemas.topics import TopicOut
from app.services.matching import TOPIC_WEIGHTS, capabilities, rank_team_topics, rank_topics

ROOT = Path(__file__).resolve().parents[2]
EVALUATION = ROOT / "docs" / "evaluation"
PROTOCOL = "pilot-v1"
TOP_K = 5
EXPLANATION_COUNT = 3
RANDOM_SEED = 42
ASSIGNMENTS = {
    "STUDENT": ((0,), (1,), (2,), (3,), (4,), (5,), (0, 3), (1, 4), (2, 5)),
    "SUPERVISOR": ((0, 4), (1, 3), (2, 5)),
}
PHASES = {"phase-a": "relevance", "phase-b": "explanation"}


def topics_from_snapshot(records, topic_ids, skill_ids, interest_ids):
    topics = []
    for record, topic_id in zip(records, topic_ids, strict=True):
        remaining = record["remaining_teams"]
        topics.append(TopicOut(
            id=topic_id, supervisor_id=topic_id, title=record["title"],
            description=record["description"], expected_deliverables=record["deliverables"],
            max_team_size=record["capacity"], status=record["status"],
            supervisor=dict(supervisor_id=topic_id, full_name="Fictional supervisor",
                            max_teams=3, approved_teams=3 - remaining, remaining_teams=remaining),
            prerequisites=[dict(skill_id=skill_ids[name], name=name, category="IT", min_proficiency=level)
                           for name, level in record["skills"].items()],
            required_roles=record["roles"],
            interests=[dict(id=interest_ids[name], name=name) for name in record["interests"]],
        ))
    return topics


def prepare_case(case, topics, current_topic_ids, skill_ids, interest_ids, rng):
    members = [
        ProfilePublic(
            user_id=index, full_name=f"Member {index}", primary_role=member["role"],
            bio=None, preferred_methodologies=None,
            skills=[dict(skill_id=skill_ids[name], name=name, category="IT", proficiency=level)
                    for name, level in member["skills"].items()],
            interests=[dict(id=interest_ids[name], name=name) for name in member["interests"]],
        )
        for index, member in enumerate(case["members"], 1)
    ]
    query_id = f"Q-{rng.getrandbits(48):012x}"
    pool = sorted(
        (topic for topic in topics
         if topic.status == TopicStatus.AVAILABLE and topic.id in current_topic_ids
         and topic.supervisor.remaining_teams > 0 and topic.max_team_size >= len(members)),
        key=lambda topic: topic.id,
    )
    roles = [member.primary_role for member in members]
    production = rank_topics(members[0], pool) if len(members) == 1 else rank_team_topics(members, roles, pool)
    rankings = {
        "multi_criteria": [item.topic.id for item in production[:TOP_K]],
        "skills_only": [topic.id for topic in rank_case("skills_only", members, roles, pool, RANDOM_SEED)[:TOP_K]],
        "random": [topic.id for topic in rank_case(
            "random", members, roles, pool, f"{PROTOCOL}:{RANDOM_SEED}:{query_id}",
        )[:TOP_K]],
    }
    pooled_ids = sorted({topic_id for ids in rankings.values() for topic_id in ids})
    candidate_codes = {topic_id: f"C-{rng.getrandbits(48):012x}" for topic_id in pooled_ids}
    explanations = {}
    skill_names = {key: name for name, key in skill_ids.items()}
    labels = {member.user_id: member.full_name for member in members}
    for result in production[:EXPLANATION_COUNT]:
        explanation = result.explainability.model_dump(mode="json")
        if "skill_sources" in explanation:
            explanation["skill_sources"] = [
                dict(skill=skill_names[source["skill_id"]], proficiency=source["proficiency"],
                     members=[labels[key] for key in source["user_ids"]])
                for source in explanation["skill_sources"]
            ]
        else:
            required = capabilities(result.topic.required_roles)
            available = capabilities(roles)
            explanation["covered_roles"] = sorted(required & available)
            explanation["missing_roles"] = sorted(required - available)
        explanations[result.topic.id] = explanation
    return dict(
        query_id=query_id, roster=case, member_count=len(members), eligible_count=len(pool),
        eligible_topic_ids=[topic.id for topic in pool], rankings=rankings,
        candidate_codes=candidate_codes, explanations=explanations,
    )


def card(code, topic):
    skills = ", ".join(f"{item.name} {item.min_proficiency}/5" for item in topic.prerequisites)
    return (
        f"### {code} · {topic.title}\n\n{topic.description}\n\n"
        f"- Expected deliverables — {topic.expected_deliverables}\n"
        f"- Minimum skill levels — {skills}\n"
        f"- Roles — {', '.join(topic.required_roles)}\n"
        f"- Research interests — {', '.join(item.name for item in topic.interests)}\n"
        f"- Capacity — up to {topic.max_team_size} students. The supervisor has "
        f"{topic.supervisor.remaining_teams} remaining team place(s) at the snapshot.\n"
    )


def explanation_card(explanation):
    criteria = ("skill_score", "role_balance_score", "interest_score")
    rows = [
        f"| {label} | {explanation[key]} | {explanation['weights'][key]} | {explanation['contributions'][key]} |"
        for label, key in zip(("Skills", "Role balance", "Interests"), criteria, strict=True)
    ]
    details = [
        f"- {label} — {', '.join(explanation[key]) or 'None'}"
        for label, key in (
            ("Matched skills", "matched_skills"), ("Matched interests", "matched_interests"),
            ("Covered roles", "covered_roles"), ("Missing roles", "missing_roles"),
            ("Prerequisite gaps", "prerequisite_gaps"),
        )
    ]
    sources = [
        f"- Skill source — {item['skill']} {item['proficiency']}/5 ({', '.join(item['members'])})"
        for item in explanation.get("skill_sources", [])
    ]
    reasons = [f"- Reason — {reason}" for reason in explanation["reasons"]]
    warnings = [f"- Warning — {warning}" for warning in explanation["warnings"]]
    return "\n".join([
        f"**Explanation (score {explanation['score']}/100)**", "",
        "| Criterion | Score / 100 | Weight | Contribution |", "| --- | ---: | ---: | ---: |",
        *rows, "", *details, *sources, *reasons, *warnings, "",
    ])


def write_packet(path, evaluator_id, evaluator_role, phase, case_orders, topic_by_id, header, instructions, study_id):
    path.mkdir(parents=True)
    sections = [f"# {study_id} · {evaluator_id} · {evaluator_role}", instructions.strip()]
    rows = []
    for case, order in case_orders:
        roster = case["roster"]
        context = [f"## Case {case['query_id']}", f"All members have confirmed program {roster['program']}."]
        for index, member in enumerate(roster["members"], 1):
            skills = ", ".join(f"{name} {level}/5" for name, level in member["skills"].items())
            interests = ", ".join(member["interests"])
            context.append(f"- Member {index} — {member['role']}. Skills: {skills}. Interests: {interests}.")
        sections.append("\n\n".join(context[:2]) + "\n\n" + "\n".join(context[2:]))
        for topic_id in order:
            code = case["candidate_codes"][topic_id]
            sections.append(card(code, topic_by_id[topic_id]))
            if phase == "explanation":
                sections.append(explanation_card(case["explanations"][topic_id]))
            rows.append((
                PROTOCOL, study_id, evaluator_id, evaluator_role, case["query_id"], code, phase, "", "", "", "",
            ))
    (path / "packet.md").write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    with (path / "ratings.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


def prepare(output, commit, seed=None):
    output = output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError("Write private pilot files outside the repository")
    source = (EVALUATION / "pilot-cases.json").read_bytes()
    snapshot = json.loads(source)
    records = snapshot["topics"]
    profiles = [member for case in snapshot["cases"] for member in case["members"]]
    skill_names = sorted({name for item in profiles + records for name in item["skills"]})
    interest_names = sorted({name for item in profiles + records for name in item["interests"]})
    skill_ids = {name: index for index, name in enumerate(skill_names, 1)}
    interest_ids = {name: index for index, name in enumerate(interest_names, 1)}
    seed = seed if seed is not None else token_hex(16)
    rng = Random(seed)
    study_id = f"P-{rng.getrandbits(48):012x}"
    topic_ids = rng.sample(range(100, 10000), len(records))
    topics = topics_from_snapshot(records, topic_ids, skill_ids, interest_ids)
    topic_by_id = {topic.id: topic for topic in topics}
    current = {topic_id for topic_id, record in zip(topic_ids, records, strict=True) if record["current_supervisor"]}
    cases = [prepare_case(case, topics, current, skill_ids, interest_ids, rng) for case in snapshot["cases"]]
    with (EVALUATION / "pilot-ratings-template.csv").open(encoding="utf-8", newline="") as file:
        header = next(csv.reader(file))
    instructions = {
        phase: (EVALUATION / f"pilot-{phase}.md").read_text(encoding="utf-8")
        for phase in PHASES
    }
    output.mkdir(mode=0o700)
    evaluations = {}
    for role, assignments in ASSIGNMENTS.items():
        for position, assigned in enumerate(assignments, 1):
            evaluator_id = f"S{position:02d}" if role == "STUDENT" else f"V{position:02d}"
            evaluations[evaluator_id] = dict(role=role)
            for directory, phase in PHASES.items():
                case_orders = []
                for index in assigned:
                    case = cases[index]
                    if phase == "relevance":
                        order = sorted(case["candidate_codes"])
                        order_seed = "cards"
                    else:
                        order = list(case["explanations"])
                        order_seed = "explanations"
                    Random(f"{order_seed}:{PROTOCOL}:{evaluator_id}:{case['query_id']}").shuffle(order)
                    case_orders.append((case, order))
                evaluations[evaluator_id][phase] = {case["query_id"]: order for case, order in case_orders}
                write_packet(output / directory / evaluator_id, evaluator_id, role, phase, case_orders,
                             topic_by_id, header, instructions[directory], study_id)
    manifest = dict(
        protocol_version=PROTOCOL, study_id=study_id, frozen_at_utc=datetime.now(timezone.utc).isoformat(),
        engine_commit=commit, source_sha256=sha256(source).hexdigest(), private_seed=seed,
        python=platform.python_version(), dependencies={name: version(name) for name in ("pydantic", "SQLAlchemy")},
        requirements_lock_sha256=sha256((ROOT / "backend" / "requirements.lock").read_bytes()).hexdigest(),
        top_k=TOP_K, random_seed=RANDOM_SEED, weights=TOPIC_WEIGHTS.model_dump(),
        topic_snapshots=dict(zip(topic_ids, records, strict=True)), cases=cases, evaluators=evaluations,
    )
    raw = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    (output / "manifest.sha256").write_text(f"{sha256(raw).hexdigest()}  manifest.json\n", encoding="ascii")
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    arguments = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", arguments.commit):
        parser.error("--commit must be a full Git SHA")
    manifest = prepare(arguments.output, arguments.commit)
    print(f"{manifest['study_id']}: {len(manifest['cases'])} cases and {len(manifest['evaluators'])} evaluator slots")


if __name__ == "__main__":
    main()
