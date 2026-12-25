import csv
import json
from collections import Counter
from hashlib import sha256
from random import Random

import pytest

from app.prepare_pilot import EVALUATION, prepare


@pytest.fixture(scope="module")
def pilot(tmp_path_factory):
    output = tmp_path_factory.mktemp("pilot") / "study"
    prepare(output, "a" * 40, seed="test-fixture")
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    return output, manifest


def test_pilot_freezes_shared_eligible_pools_and_rankings(pilot):
    output, manifest = pilot
    assert manifest["engine_commit"] == "a" * 40
    expected_checksum = sha256((output / "manifest.json").read_bytes()).hexdigest()
    assert (output / "manifest.sha256").read_text().split()[0] == expected_checksum
    assert output.stat().st_mode & 0o777 == 0o700
    assert manifest["source_sha256"] == sha256((EVALUATION / "pilot-cases.json").read_bytes()).hexdigest()
    assert manifest["weights"] == {"skill_score": 0.6, "role_balance_score": 0.15, "interest_score": 0.25}
    assert Counter(case["member_count"] for case in manifest["cases"]) == {1: 2, 2: 2, 3: 2}
    counts = {1: 12, 2: 10, 3: 8}
    for case in manifest["cases"]:
        pool = [
            int(key) for key, topic in manifest["topic_snapshots"].items()
            if topic["status"] == "AVAILABLE" and topic["current_supervisor"]
            and topic["remaining_teams"] > 0 and topic["capacity"] >= case["member_count"]
        ]
        assert case["eligible_count"] == len(pool) == counts[case["member_count"]]
        assert case["eligible_topic_ids"] == sorted(pool)
        random_order = sorted(pool)
        Random(f"pilot-v1:42:{case['query_id']}").shuffle(random_order)
        assert case["rankings"]["random"] == random_order[:5]
        assert len(case["rankings"]) == 3
        for ranking in case["rankings"].values():
            assert len(set(ranking)) == len(ranking) == 5
            assert set(ranking) <= set(pool)
        assert set(case["candidate_codes"]) == {str(key) for ranking in case["rankings"].values() for key in ranking}
        assert len(set(case["candidate_codes"].values())) == len(case["candidate_codes"])
        assert list(case["explanations"]) == [str(key) for key in case["rankings"]["multi_criteria"][:3]]
        for explanation in case["explanations"].values():
            assert explanation["score"] == pytest.approx(sum(explanation["contributions"].values()), abs=0.0001)
            for source in explanation.get("skill_sources", []):
                assert set(source) == {"skill", "proficiency", "members"}
                assert all(label.startswith("Member ") for label in source["members"])


def test_pilot_packets_have_independent_slots_and_blinded_blank_forms(pilot):
    output, manifest = pilot
    cases = {case["query_id"]: case for case in manifest["cases"]}
    coverage = Counter()
    for evaluator, assignment in manifest["evaluators"].items():
        assert 1 <= len(assignment["relevance"]) <= 2
        assert assignment["relevance"].keys() == assignment["explanation"].keys()
        for query_id in assignment["relevance"]:
            coverage[query_id, assignment["role"]] += 1
        for folder, phase in (("phase-a", "relevance"), ("phase-b", "explanation")):
            path = output / folder / evaluator
            with (path / "ratings.csv").open(newline="") as file:
                form = csv.DictReader(file)
                assert form.fieldnames == (EVALUATION / "pilot-ratings-template.csv").read_text().strip().split(",")
                rows = list(form)
            packet = (path / "packet.md").read_text()
            expected = []
            for query_id, order in assignment[phase].items():
                case = cases[query_id]
                if phase == "relevance":
                    assert set(order) == {int(key) for key in case["candidate_codes"]}
                else:
                    assert set(order) == set(case["rankings"]["multi_criteria"][:3])
                    assert set(order) <= set(assignment["relevance"][query_id])
                expected.extend((query_id, case["candidate_codes"][str(key)]) for key in order)
            assert [(row["query_id"], row["candidate_id"]) for row in rows] == expected
            for row in rows:
                assert (row["study_id"], row["evaluator_id"], row["evaluator_role"], row["phase"]) == (
                    manifest["study_id"], evaluator, assignment["role"], phase,
                )
                assert all(row[key] == "" for key in ("relevance", "explanation_clarity", "explanation_usefulness", "notes"))
            assert packet.count("### C-") == len(rows)
            assert [packet.index(f"### {code} ·") for _, code in expected] == sorted(
                packet.index(f"### {code} ·") for _, code in expected
            )
            assert not any(label in packet for label in ("multi_criteria", "skills_only", "random", "user_ids"))
            if phase == "relevance":
                assert "Practice" in packet
                assert "**Explanation (score" not in packet
            else:
                assert packet.count("**Explanation (score") == len(rows)
    assert coverage == Counter({(key, role): count for key in cases for role, count in (("STUDENT", 2), ("SUPERVISOR", 1))})


def test_pilot_files_cannot_be_written_in_repository():
    with pytest.raises(ValueError, match="outside the repository"):
        prepare(EVALUATION / "private-study", "a" * 40)
