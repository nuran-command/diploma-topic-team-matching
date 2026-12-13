import argparse
import csv
import json
import platform
from collections import defaultdict
from pathlib import Path
from random import Random
from statistics import mean
from time import perf_counter

from app.models.enums import DevelopmentRole, TopicStatus
from app.schemas.profiles import ProfilePublic
from app.schemas.topics import TopicOut
from app.services.matching import capabilities, cosine, jaccard, rank_team_topics

ALGORITHMS = ("multi_criteria", "skills_only", "random")
METRICS = ("skill_coverage", "role_coverage", "interest_overlap", "elapsed_ms")


def synthetic_case(seed, query_id, topic_count):
    rng = Random(f"dataset:{seed}:{query_id}")
    members = []
    for index in range(1 + query_id % 3):
        members.append(ProfilePublic(user_id=index + 1, full_name=f"Synthetic student {index + 1}", primary_role=rng.choice(list(DevelopmentRole)), bio=None, preferred_methodologies=None,
            skills=[dict(skill_id=key, name=f"Skill {key}", category="IT", proficiency=rng.randint(1, 5)) for key in sorted(rng.sample(range(1, 13), rng.randint(0, 6)))],
            interests=[dict(id=key, name=f"Interest {key}") for key in sorted(rng.sample(range(1, 9), rng.randint(0, 3)))]))
    topics = []
    for index in range(topic_count):
        remaining = rng.randint(0, 3)
        topics.append(TopicOut(id=index + 1, supervisor_id=index + 100, title=f"Synthetic topic {index + 1}", description="Synthetic evaluation", expected_deliverables="Prototype", max_team_size=rng.randint(1, 3), status=rng.choice([TopicStatus.AVAILABLE] * 4 + [TopicStatus.ARCHIVED]),
            supervisor=dict(supervisor_id=index + 100, full_name="Synthetic supervisor", max_teams=3, approved_teams=3 - remaining, remaining_teams=remaining),
            prerequisites=[dict(skill_id=key, name=f"Skill {key}", category="IT", min_proficiency=rng.randint(1, 5)) for key in sorted(rng.sample(range(1, 13), rng.randint(1, 4)))],
            required_roles=rng.sample(list(DevelopmentRole), rng.randint(1, 3)), interests=[dict(id=key, name=f"Interest {key}") for key in sorted(rng.sample(range(1, 9), rng.randint(1, 3)))]))
    return members, [member.primary_role for member in members], topics


def context_values(members, roles):
    skills, interests = {}, set()
    for member in members:
        for skill in member.skills:
            skills[skill.skill_id] = max(skills.get(skill.skill_id, 0), skill.proficiency)
        interests.update(item.id for item in member.interests)
    return skills, capabilities(roles), interests


def topic_metrics(skills, roles, interests, topic):
    required_roles = capabilities(topic.required_roles)
    coverage = mean(min(skills.get(item.skill_id, 0) / item.min_proficiency, 1) for item in topic.prerequisites) if topic.prerequisites else 0.0
    return dict(skill_coverage=coverage, role_coverage=len(roles & required_roles) / len(required_roles) if required_roles else 0.0, interest_overlap=jaccard(interests, {item.id for item in topic.interests}))


def rank_case(algorithm, members, roles, candidates, seed):
    if algorithm == "multi_criteria":
        return [item.topic for item in rank_team_topics(members, roles, candidates)]
    if algorithm == "skills_only":
        skills, covered, interests = context_values(members, roles)

        def score(topic):
            required = {item.skill_id: item.min_proficiency for item in topic.prerequisites}
            return cosine(skills, required) * topic_metrics(skills, covered, interests, topic)["skill_coverage"]

        return sorted(candidates, key=lambda topic: (-round(100 * score(topic), 4), topic.id))
    if algorithm == "random":
        result = list(candidates)
        Random(seed).shuffle(result)
        return result
    raise ValueError("Unknown ranking algorithm")


def evaluate(seeds=(13, 42, 2026), queries=10, topics=100, top_k=5):
    if not seeds or len(set(seeds)) != len(seeds) or not 1 <= queries <= 1000 or not 1 <= topics <= 5000 or not 1 <= top_k <= topics:
        raise ValueError("Use unique seeds, 1–1000 queries, 1–5000 topics and top-k within topic count")
    rows = []
    for seed in seeds:
        for query_id in range(queries):
            members, roles, catalog = synthetic_case(seed, query_id, topics)
            candidates = [topic for topic in catalog if topic.status == TopicStatus.AVAILABLE and topic.supervisor.remaining_teams > 0 and topic.max_team_size >= len(members)]
            context = context_values(members, roles)
            for algorithm in ALGORITHMS:
                start = perf_counter()
                ranked = rank_case(algorithm, members, roles, candidates, f"ranking:{seed}:{query_id}")
                elapsed = (perf_counter() - start) * 1000
                selected = ranked[:top_k]
                metrics = [topic_metrics(*context, topic) for topic in selected]
                rows.append(dict(seed=seed, query_id=query_id, member_count=len(members), algorithm=algorithm, candidate_count=len(candidates), requested_k=top_k, selected_count=len(selected), topic_ids=json.dumps([topic.id for topic in selected]), **{key: mean(item[key] for item in metrics) if metrics else 0.0 for key in METRICS if key != "elapsed_ms"}, elapsed_ms=elapsed))
    return rows


def export_results(rows, output_dir, parameters):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "results.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    groups = defaultdict(list)
    for row in rows:
        groups[(row["seed"], row["algorithm"], row["member_count"])].append(row)
    with (output_dir / "summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["seed", "algorithm", "member_count", "queries", *METRICS], lineterminator="\n")
        writer.writeheader()
        for (seed, algorithm, size), group in sorted(groups.items()):
            writer.writerow(dict(seed=seed, algorithm=algorithm, member_count=size, queries=len(group), **{key: mean(row[key] for row in group) for key in METRICS}))
    (output_dir / "metadata.json").write_text(json.dumps(dict(version="synthetic-v1", python=platform.python_version(), platform=platform.platform(), parameters=parameters, timing_boundary="ranking including production explanations for multi_criteria; excludes generation, metrics and CSV"), indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, nargs="+", default=[13, 42, 2026])
    parser.add_argument("--queries", type=int, default=10)
    parser.add_argument("--topics", type=int, default=100)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        rows = evaluate(args.seeds, args.queries, args.topics, args.top_k)
    except ValueError as exception:
        parser.error(str(exception))
    export_results(rows, args.output_dir, dict(seeds=args.seeds, queries=args.queries, topics=args.topics, top_k=args.top_k))
    print(f"Wrote {len(rows)} query/algorithm rows to {args.output_dir}")


if __name__ == "__main__":
    main()
