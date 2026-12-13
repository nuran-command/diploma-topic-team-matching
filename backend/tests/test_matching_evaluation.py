import csv
import json
from random import Random

import pytest

from app.evaluate_matching import context_values, evaluate, export_results, rank_case, synthetic_case, topic_metrics
from tests.test_matching import profile, topic


def stable(rows):
    return [{key: value for key, value in row.items() if key != "elapsed_ms"} for row in rows]


def test_metrics_hand_calculation_and_baselines():
    members = [profile(skills={1: 2}, interests=(1,))]
    roles = [members[0].primary_role]
    skills_match = topic(1, {1: 2}, roles=("ML",), interests=(2,))
    balanced = topic(2, {1: 3}, roles=("BACKEND",), interests=(1,))
    assert topic_metrics(*context_values(members, roles), skills_match) == dict(skill_coverage=1, role_coverage=0, interest_overlap=0)
    assert [item.id for item in rank_case("skills_only", members, roles, [balanced, skills_match], 42)] == [1, 2]
    assert [item.id for item in rank_case("multi_criteria", members, roles, [balanced, skills_match], 42)] == [2, 1]
    expected = [balanced, skills_match]
    Random(42).shuffle(expected)
    assert rank_case("random", members, roles, [balanced, skills_match], 42) == expected


def test_reproducibility_eligibility_and_bounds():
    rows = evaluate([42], queries=6, topics=30, top_k=5)
    assert stable(rows) == stable(evaluate([42], queries=6, topics=30, top_k=5))
    assert stable(rows) != stable(evaluate([43], queries=6, topics=30, top_k=5))
    assert len(rows) == 18 and {row["member_count"] for row in rows} == {1, 2, 3}
    for query_id in range(6):
        members, roles, catalog = synthetic_case(42, query_id, 30)
        eligible = {item.id for item in catalog if item.status == "AVAILABLE" and item.supervisor.remaining_teams > 0 and item.max_team_size >= len(members)}
        group = rows[3 * query_id:3 * query_id + 3]
        assert {row["candidate_count"] for row in group} == {len(eligible)}
        for row in group:
            ids = json.loads(row["topic_ids"])
            assert len(ids) == len(set(ids)) == min(5, len(eligible)) and set(ids) <= eligible
            assert all(0 <= row[key] <= 1 for key in ("skill_coverage", "role_coverage", "interest_overlap"))
            assert row["elapsed_ms"] >= 0


@pytest.mark.parametrize("args", [dict(seeds=[]), dict(seeds=[1, 1]), dict(queries=0), dict(topics=0), dict(top_k=0), dict(top_k=101)])
def test_parameter_validation(args):
    with pytest.raises(ValueError):
        evaluate(**args)


def test_empty_candidates_and_csv_export(tmp_path):
    for algorithm in ("multi_criteria", "skills_only", "random"):
        assert rank_case(algorithm, [profile()], ["BACKEND"], [], 1) == []
    rows = evaluate([7], queries=3, topics=10, top_k=2)
    export_results(rows, tmp_path, {"seeds": [7]})
    with (tmp_path / "results.csv").open() as stream:
        exported = list(csv.DictReader(stream))
    assert len(exported) == 9
    assert json.loads(exported[0]["topic_ids"]) == json.loads(rows[0]["topic_ids"])
    assert json.loads((tmp_path / "metadata.json").read_text())["version"] == "synthetic-v1"
    with (tmp_path / "summary.csv").open() as stream:
        summaries = list(csv.DictReader(stream))
    assert len(summaries) == 9 and all(int(row["queries"]) == 1 for row in summaries)
