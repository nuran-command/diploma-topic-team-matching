import csv
import json
import sys
from hashlib import sha256
from pathlib import Path

import pytest

from app.analyze_pilot import checked_ratings, main, read_manifest, report, write_report


def freeze(path, data):
    raw = json.dumps(data).encode()
    path.write_bytes(raw)
    path.with_suffix(".sha256").write_text(f"{sha256(raw).hexdigest()}  {path.name}\n")


def case(query, size, count, ranked):
    return dict(
        query_id=query, member_count=size, eligible_count=count, eligible_topic_ids=list(range(1, count + 1)),
        rankings=dict(zip(("multi_criteria", "skills_only", "random"), ranked, strict=True)),
        candidate_codes={str(topic): f"{query}-{topic}" for topic in range(1, count + 1)},
    )


@pytest.fixture
def frozen_study(tmp_path):
    cases = [
        case("QA", 1, 7, ([1, 2, 3, 4, 5], [1, 2, 3, 4, 6], [1, 2, 3, 6, 7])),
        case("QB", 2, 6, ([1, 2, 3, 4, 5], [1, 2, 3, 4, 6], [1, 2, 3, 5, 6])),
        case("QC", 3, 2, ([1, 2], [2, 1], [1, 2])),
        case("QD", 3, 0, ([], [], [])),
    ]
    by_query = {entry["query_id"]: entry for entry in cases}
    evaluators = {}
    pairs = {"S01": ("QA", "QB"), "S02": ("QA",), "S03": ("QA",), "V01": ("QA",), "S04": ("QC",), "S05": ("QD",)}
    for evaluator, queries in pairs.items():
        evaluators[evaluator] = dict(
            role="SUPERVISOR" if evaluator.startswith("V") else "STUDENT",
            relevance={query: by_query[query]["eligible_topic_ids"] for query in queries},
            explanation={query: by_query[query]["rankings"]["multi_criteria"][:3] for query in queries},
        )
    path = tmp_path / "manifest.json"
    freeze(path, dict(
        protocol_version="pilot-v1", study_id="study-1", engine_commit="a" * 40, top_k=5,
        cases=cases, evaluators=evaluators,
    ))
    return path


def row(evaluator="S01", query="QA", number=1, phase="relevance", relevance="", clarity="", usefulness="", notes=""):
    role = "SUPERVISOR" if evaluator.startswith("V") else "STUDENT"
    return ["pilot-v1", "study-1", evaluator, role, query, f"{query}-{number}", phase, relevance, clarity, usefulness, notes]


def write_csv(path, rows):
    template = Path(__file__).resolve().parents[2] / "docs" / "evaluation" / "pilot-ratings-template.csv"
    header = template.read_text().strip().split(",")
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def test_paired_metrics_exclude_incomplete_blocks_and_macro_average_cases(frozen_study, tmp_path):
    study = read_manifest(frozen_study)
    rows = []
    for evaluator, query, grades in (
        ("S01", "QA", (0, 1, 2, 3, 3, 0, 0)),
        ("S02", "QA", (3, 2, 1, 0, 0, 3, 3)),
        ("V01", "QA", (3, 2, 1, 0, 0, 3, 3)),
        ("S01", "QB", (0, 1, 2, 3, 3, 0)),
        ("S03", "QA", (3, "", 3, 3, 3, 3)),
    ):
        rows.extend(row(evaluator, query, number, relevance=grade) for number, grade in enumerate(grades, 1))
    rows.extend([
        row("S01", phase="explanation", clarity=2, usefulness=4, notes="Fictional note, line one\nand line two"),
        row("S03", number=2, phase="explanation", clarity=5),
        row("V01", phase="explanation", clarity=3, usefulness=1),
    ])
    ratings = checked_ratings([write_csv(tmp_path / "ratings.csv", rows)], study.study_id, study.cards)
    result = report(study, ratings)

    qa_students = result["cases"]["QA"]["by_role"]["STUDENT"]
    assert qa_students["complete_blocks"] == 2
    assert qa_students["incomplete_blocks"] == 1
    assert qa_students["missing_rows"] == qa_students["blank_grades"] == 1
    assert qa_students["incomplete_reasons"] == {"missing_rows": 1, "blank_relevance": 1}
    assert qa_students["metrics"] == pytest.approx({
        "multi_criteria": 1.5, "skills_only": 1.5, "random": 1.5,
        "multi_criteria_minus_skills_only": 0, "multi_criteria_minus_random": 0,
    })
    assert result["cases"]["QA"]["pooled_candidate_count"] == 7
    assert result["cases"]["QA"]["shared_candidate_count"] == 5
    assert result["cases"]["QC"]["k"] == 2
    assert result["cases"]["QC"]["by_role"]["STUDENT"]["incomplete_reasons"] == {"no_rows_submitted": 1}
    assert result["cases"]["QD"]["k"] == 0
    assert result["cases"]["QD"]["by_role"]["STUDENT"]["unassessable_blocks"] == 1

    students = result["by_role"]["STUDENT"]
    assert students["overall"]["metrics"]["multi_criteria_minus_skills_only"] == pytest.approx(0.3)
    assert students["overall"]["metrics"]["multi_criteria_minus_random"] == pytest.approx(0.3)
    assert students["overall"]["evaluated_cases"] == 2
    assert students["overall"]["incomplete_blocks"] == 2
    assert students["overall"]["eligible_cases"] == 3
    assert students["overall"]["missing_case_ids"] == ["QC"]
    assert students["overall"]["unassessable_case_ids"] == ["QD"]
    assert students["by_roster_size"]["2"]["metrics"]["multi_criteria_minus_skills_only"] == pytest.approx(0.6)
    assert students["by_roster_size"]["3"]["metrics"] is None
    supervisors = result["by_role"]["SUPERVISOR"]
    assert supervisors["overall"]["metrics"]["multi_criteria_minus_skills_only"] == pytest.approx(-0.6)
    assert supervisors["overall"]["metrics"]["multi_criteria_minus_random"] == pytest.approx(-1.2)
    assert students["explanations"]["clarity"] == dict(
        rated=2, median=3.5, missing_rows=12, blank_grades=0, missing=12,
        counts={"1": 0, "2": 1, "3": 0, "4": 0, "5": 1},
    )
    assert students["explanations"]["usefulness"]["blank_grades"] == 1
    assert supervisors["explanations"]["usefulness"]["median"] == 1

    output = tmp_path / "results.json"
    write_report(output, result)
    contents = output.read_text()
    assert output.stat().st_mode & 0o777 == 0o600
    assert "Fictional note" not in contents and "S01" not in contents and "V01" not in contents
    with pytest.raises(FileExistsError):
        write_report(output, result)


@pytest.mark.parametrize(("index", "value", "message"), [
    (0, "pilot-v2", "invalid protocol"),
    (1, "other-study", "different study"),
    (2, "S99", "issued card"),
    (3, "SUPERVISOR", "issued card and role"),
    (4, "QB", "issued card"),
    (5, "QC-1", "issued card"),
    (6, "practice", "invalid phase"),
    (7, "12", "invalid relevance"),
    (7, "3.0", "invalid relevance"),
    (7, "4", "invalid relevance"),
    (8, "4", "other phase"),
    (10, "  =1+1", "formula-like notes"),
])
def test_invalid_csv_rows(frozen_study, tmp_path, index, value, message):
    study = read_manifest(frozen_study)
    invalid = row()
    invalid[index] = value
    path = write_csv(tmp_path / "ratings.csv", [invalid])
    with pytest.raises(ValueError, match=message):
        checked_ratings([path], study.study_id, study.cards)


def test_duplicate_cross_file_and_orphan_explanation(frozen_study, tmp_path):
    study = read_manifest(frozen_study)
    first = write_csv(tmp_path / "one.csv", [row(relevance=2)])
    second = write_csv(tmp_path / "two.csv", [row(relevance=1)])
    with pytest.raises(ValueError, match="duplicate rating"):
        checked_ratings([first, second], study.study_id, study.cards)
    orphan = write_csv(tmp_path / "orphan.csv", [row(number=2, phase="explanation", clarity=3)])
    with pytest.raises(ValueError, match="needs a recorded phase A row"):
        checked_ratings([orphan, first], study.study_id, study.cards)
    unissued = write_csv(tmp_path / "unissued.csv", [row(number=4, phase="explanation", clarity=3)])
    with pytest.raises(ValueError, match="issued card"):
        checked_ratings([unissued], study.study_id, study.cards)


def test_cli_checks_issued_forms_without_manifest_and_analyzes_frozen_study(frozen_study, tmp_path, monkeypatch, capsys):
    issued = write_csv(tmp_path / "issued.csv", [row()])
    response = write_csv(tmp_path / "returned.csv", [row(relevance=0)])
    monkeypatch.setattr(sys, "argv", ["pilot", "validate", "--issued", str(issued), "--ratings", str(response)])
    main()
    assert "Validated 1 submitted rows for 1 issued cards" in capsys.readouterr().out
    output = tmp_path / "summary.json"
    monkeypatch.setattr(sys, "argv", [
        "pilot", "analyze", "--manifest", str(frozen_study), "--ratings", str(response), "--output", str(output),
    ])
    main()
    data = json.loads(output.read_text())
    assert data["cases"]["QA"]["by_role"]["STUDENT"]["complete_blocks"] == 0
    assert data["manifest_sha256"] == sha256(frozen_study.read_bytes()).hexdigest()
    output.unlink()
    frozen_study.write_text("{}")
    with pytest.raises(SystemExit) as failure:
        main()
    assert failure.value.code == 2
    assert "checksum" in capsys.readouterr().err
    assert not output.exists()


def test_rejects_unsafe_report_path(tmp_path):
    (tmp_path / ".git").mkdir()
    with pytest.raises(ValueError, match="outside Git"):
        write_report(tmp_path / "private.json", {})


def test_explanation_scale_requires_integer_from_one_to_five(frozen_study, tmp_path):
    study = read_manifest(frozen_study)
    path = write_csv(tmp_path / "ratings.csv", [
        row(relevance=0), row(phase="explanation", clarity=0),
    ])
    with pytest.raises(ValueError, match="invalid explanation_clarity"):
        checked_ratings([path], study.study_id, study.cards)


def test_empty_ratings_have_missing_counts_without_scores(frozen_study, tmp_path):
    study = read_manifest(frozen_study)
    path = write_csv(tmp_path / "ratings.csv", [])
    result = report(study, checked_ratings([path], study.study_id, study.cards))
    assert result["cases"]["QB"]["by_role"]["STUDENT"]["incomplete_reasons"] == {"no_rows_submitted": 1}
    summary = result["by_role"]["STUDENT"]
    assert summary["overall"]["metrics"] is None
    assert summary["overall"]["evaluated_cases"] == 0
    assert summary["explanations"]["clarity"]["median"] is None


def test_malformed_csv_is_rejected(frozen_study, tmp_path):
    study = read_manifest(frozen_study)
    path = write_csv(tmp_path / "invalid.csv", [])
    with path.open("a", encoding="utf-8") as stream:
        stream.write('"unclosed\n')
    with pytest.raises(ValueError, match="invalid UTF-8 CSV"):
        checked_ratings([path], study.study_id, study.cards)
