import argparse
import csv
import json
import os
from collections import Counter
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from statistics import mean, median

PROTOCOL = "pilot-v1"
ROLES = ("STUDENT", "SUPERVISOR")
PHASES = ("relevance", "explanation")
ALGORITHMS = ("multi_criteria", "skills_only", "random")
HEADER = (
    "protocol_version", "study_id", "evaluator_id", "evaluator_role", "query_id", "candidate_id",
    "phase", "relevance", "explanation_clarity", "explanation_usefulness", "notes",
)
ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Card:
    evaluator_id: str
    query_id: str
    candidate_id: str
    phase: str


@dataclass(frozen=True)
class Rating:
    role: str
    relevance: int | None
    clarity: int | None
    usefulness: int | None
    location: str


@dataclass(frozen=True)
class Case:
    size: int
    eligible_count: int
    rankings: dict[str, tuple[str, ...]]
    pool: set[str]


@dataclass(frozen=True)
class Study:
    study_id: str
    engine_commit: str
    checksum: str
    cases: dict[str, Case]
    assignments: dict[tuple[str, str], str]
    cards: dict[Card, str]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer_rating(value, allowed, location, column):
    if value == "":
        return None
    require(len(value) == 1 and value in allowed, f"{location}: invalid {column}")
    return int(value)


def read_forms(paths, issued=False):
    study_id = None
    roles = {}
    forms = {}
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file, strict=True)
            try:
                require(tuple(next(reader, ())) == HEADER, f"{path}: invalid CSV header")
                for row in reader:
                    if not row:
                        continue
                    location = f"{path}:{reader.line_num}"
                    require(len(row) == len(HEADER), f"{location}: wrong number of CSV columns")
                    require(not any("\x00" in cell for cell in row), f"{location}: unexpected null byte")
                    protocol, study, evaluator, role, query, candidate, phase, relevance, clarity, usefulness, notes = row
                    require(protocol == PROTOCOL, f"{location}: invalid protocol version")
                    require(all(value and value == value.strip() for value in (study, evaluator, query, candidate)),
                            f"{location}: missing or malformed identifier")
                    require(study_id in (None, study), f"{location}: mixed study IDs")
                    study_id = study
                    require(role in ROLES and roles.setdefault(evaluator, role) == role,
                            f"{location}: inconsistent evaluator role")
                    require(phase in PHASES, f"{location}: invalid phase")
                    extra_grades = (clarity, usefulness) if phase == "relevance" else (relevance,)
                    require(not any(extra_grades), f"{location}: rating belongs to the other phase")
                    require(not notes.lstrip().startswith(("=", "+", "-", "@")), f"{location}: formula-like notes")
                    if issued:
                        require(not any((relevance, clarity, usefulness, notes)), f"{location}: issued form must be blank")
                    card = Card(evaluator, query, candidate, phase)
                    require(card not in forms, f"{location}: duplicate rating row")
                    forms[card] = Rating(
                        role,
                        integer_rating(relevance, "0123", location, "relevance"),
                        integer_rating(clarity, "12345", location, "explanation_clarity"),
                        integer_rating(usefulness, "12345", location, "explanation_usefulness"),
                        location,
                    )
            except (csv.Error, UnicodeError) as error:
                raise ValueError(f"{path}:{reader.line_num}: invalid UTF-8 CSV") from error
    return study_id, forms


def checked_ratings(paths, expected_study_id, cards):
    study_id, ratings = read_forms(paths)
    require(study_id in (None, expected_study_id), "Ratings belong to a different study")
    for card, rating in ratings.items():
        require(cards.get(card) == rating.role, f"{rating.location}: row does not match an issued card and role")
        if card.phase == "explanation":
            require(replace(card, phase="relevance") in ratings,
                    f"{rating.location}: explanation needs a recorded phase A row")
    return ratings


def read_manifest(path):
    raw = path.read_bytes()
    checksum = sha256(raw).hexdigest()
    recorded = path.with_suffix(".sha256").read_text(encoding="ascii").split()
    require(recorded == [checksum, path.name], "Manifest checksum does not match the frozen copy")
    manifest = json.loads(raw)
    try:
        require(manifest["protocol_version"] == PROTOCOL and manifest["top_k"] == 5,
                "Manifest protocol or top-k differs from the pilot protocol")
        cases, assignments, cards = {}, {}, {}
        case_topics = {}
        for entry in manifest["cases"]:
            query = entry["query_id"]
            eligible_topic_ids = entry["eligible_topic_ids"]
            eligible = set(eligible_topic_ids)
            size, count = entry["member_count"], entry["eligible_count"]
            require(query not in cases and size in (1, 2, 3) and len(eligible_topic_ids) == len(eligible) == count,
                    "Manifest contains invalid case counts")
            rankings = entry["rankings"]
            require(set(rankings) == set(ALGORITHMS), "Manifest must contain all three rankings")
            for ordered in rankings.values():
                require(len(ordered) == min(5, count) and len(set(ordered)) == len(ordered) and set(ordered) <= eligible,
                        "Manifest contains an invalid ranking")
            topic_ids = {topic for ordered in rankings.values() for topic in ordered}
            codes = entry["candidate_codes"]
            require(set(codes) == {str(topic) for topic in topic_ids} and len(set(codes.values())) == len(codes),
                    "Manifest contains an invalid candidate mapping")
            cases[query] = Case(size, count, {
                algorithm: tuple(codes[str(topic)] for topic in rankings[algorithm])
                for algorithm in ALGORITHMS
            }, set(codes.values()))
            case_topics[query] = (topic_ids, set(rankings["multi_criteria"][:3]), codes)
        for evaluator, assignment in manifest["evaluators"].items():
            role = assignment["role"]
            require(role in ROLES and assignment["relevance"].keys() == assignment["explanation"].keys(),
                    "Manifest contains an invalid evaluator assignment")
            for query in assignment["relevance"]:
                assignments[evaluator, query] = role
                relevance_topics, explanation_topics, codes = case_topics[query]
                for phase, expected in zip(PHASES, (relevance_topics, explanation_topics), strict=True):
                    actual = assignment[phase][query]
                    require(set(actual) == expected and len(actual) == len(expected),
                            "Manifest contains an invalid packet order")
                    for topic in actual:
                        cards[Card(evaluator, query, codes[str(topic)], phase)] = role
        return Study(manifest["study_id"], manifest["engine_commit"], checksum, cases, assignments, cards)
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError("Invalid pilot manifest structure") from error


def average_metrics(samples):
    if not samples:
        return None
    return {key: mean(sample[key] for sample in samples) for key in samples[0]}


def summarize_case(case, query, role, assignments, ratings):
    samples = []
    reasons = Counter()
    assigned = 0
    missing_rows = 0
    blank_grades = 0
    for (evaluator, assigned_query), assigned_role in assignments.items():
        if (assigned_query, assigned_role) != (query, role):
            continue
        assigned += 1
        if not case.pool:
            continue
        grades = {}
        absent = blank = 0
        for candidate in case.pool:
            rating = ratings.get(Card(evaluator, query, candidate, "relevance"))
            if rating is None:
                absent += 1
            elif rating.relevance is None:
                blank += 1
            else:
                grades[candidate] = rating.relevance
        missing_rows += absent
        blank_grades += blank
        if absent or blank:
            if absent == len(case.pool):
                reasons["no_rows_submitted"] += 1
            else:
                if absent:
                    reasons["missing_rows"] += 1
                if blank:
                    reasons["blank_relevance"] += 1
            continue
        scores = {
            algorithm: mean(grades[candidate] for candidate in ranked)
            for algorithm, ranked in case.rankings.items()
        }
        scores["multi_criteria_minus_skills_only"] = scores["multi_criteria"] - scores["skills_only"]
        scores["multi_criteria_minus_random"] = scores["multi_criteria"] - scores["random"]
        samples.append(scores)
    return dict(
        assigned_blocks=assigned, complete_blocks=len(samples),
        incomplete_blocks=assigned - len(samples) if case.pool else 0,
        unassessable_blocks=0 if case.pool else assigned,
        missing_rows=missing_rows, blank_grades=blank_grades,
        incomplete_reasons=dict(sorted(reasons.items())), metrics=average_metrics(samples),
    )


def summarize_cases(cases, role):
    unassessable, missing, evaluated = [], [], []
    block_counts = dict(assigned_blocks=0, complete_blocks=0, incomplete_blocks=0, unassessable_blocks=0)
    reasons = Counter()
    for query, case in cases.items():
        summary = case["by_role"][role]
        for field in block_counts:
            block_counts[field] += summary[field]
        reasons.update(summary["incomplete_reasons"])
        metrics = summary["metrics"]
        if not case["eligible_count"]:
            unassessable.append(query)
        elif metrics is None:
            missing.append(query)
        else:
            evaluated.append(metrics)
    return dict(
        eligible_cases=len(cases) - len(unassessable), evaluated_cases=len(evaluated),
        missing_case_ids=missing, unassessable_case_ids=unassessable, metrics=average_metrics(evaluated),
        **block_counts, incomplete_reasons=dict(sorted(reasons.items())),
    )


def summarize_explanations(cards, ratings, role):
    expected = [card for card, assigned_role in cards.items() if card.phase == "explanation" and assigned_role == role]
    submitted = [ratings[card] for card in expected if card in ratings]
    result = {"expected_rows": len(expected), "submitted_rows": len(submitted)}
    for criterion in ("clarity", "usefulness"):
        values = [getattr(rating, criterion) for rating in submitted]
        grades = [value for value in values if value is not None]
        counts = Counter(grades)
        result[criterion] = dict(
            rated=len(grades), median=median(grades) if grades else None,
            missing_rows=len(expected) - len(submitted), blank_grades=len(submitted) - len(grades),
            missing=len(expected) - len(grades), counts={str(value): counts[value] for value in range(1, 6)},
        )
    return result


def report(study, ratings):
    cases = {}
    for query, case in study.cases.items():
        repeats = Counter(candidate for ranking in case.rankings.values() for candidate in ranking)
        cases[query] = dict(
            member_count=case.size, eligible_count=case.eligible_count, k=min(5, case.eligible_count),
            pooled_candidate_count=len(case.pool), shared_candidate_count=sum(count > 1 for count in repeats.values()),
            by_role={role: summarize_case(case, query, role, study.assignments, ratings) for role in ROLES},
        )
    by_role = {}
    for role in ROLES:
        by_size = {}
        for size in sorted({case.size for case in study.cases.values()}):
            group = {query: case for query, case in cases.items() if case["member_count"] == size}
            by_size[str(size)] = summarize_cases(group, role)
        by_role[role] = dict(
            overall=summarize_cases(cases, role), by_roster_size=by_size,
            explanations=summarize_explanations(study.cards, ratings, role),
        )
    return dict(
        protocol_version=PROTOCOL, study_id=study.study_id, engine_commit=study.engine_commit,
        manifest_sha256=study.checksum, cases=cases, by_role=by_role,
    )


def write_report(path, data):
    path = path.resolve()
    require(not path.is_relative_to(ROOT) and not any((parent / ".git").exists() for parent in path.parents),
            "Write the private pilot report outside Git")
    encoded = json.dumps(data, indent=2, allow_nan=False) + "\n"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    with os.fdopen(os.open(path, flags, 0o600), "w", encoding="utf-8") as file:
        file.write(encoded)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate")
    validate.add_argument("--issued", type=Path, nargs="+", required=True)
    analyze = commands.add_parser("analyze")
    analyze.add_argument("--manifest", type=Path, required=True)
    analyze.add_argument("--output", type=Path, required=True)
    for command in (validate, analyze):
        command.add_argument("--ratings", type=Path, nargs="+", required=True)
    arguments = parser.parse_args()
    try:
        if arguments.command == "validate":
            study_id, issued = read_forms(arguments.issued, issued=True)
            require(study_id is not None, "Issued forms contain no cards")
            cards = {card: row.role for card, row in issued.items()}
            ratings = checked_ratings(arguments.ratings, study_id, cards)
            print(f"Validated {len(ratings)} submitted rows for {len(cards)} issued cards.")
            for phase, fields in (("relevance", ("relevance",)), ("explanation", ("clarity", "usefulness"))):
                expected = sum(card.phase == phase for card in cards)
                if not expected:
                    continue
                received = [rating for card, rating in ratings.items() if card.phase == phase]
                blanks = ", ".join(f"{field}={sum(getattr(row, field) is None for row in received)}" for field in fields)
                print(f"{phase}: {expected - len(received)} missing rows. Blank grades: {blanks}.")
        else:
            study = read_manifest(arguments.manifest)
            ratings = checked_ratings(arguments.ratings, study.study_id, study.cards)
            write_report(arguments.output, report(study, ratings))
            print(f"Validated {len(ratings)} submitted rows and wrote the private report.")
    except (OSError, ValueError) as error:
        parser.exit(2, f"Pilot CSV: {error}\n")


if __name__ == "__main__":
    main()
