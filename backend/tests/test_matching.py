from time import perf_counter

import pytest

from app.models.enums import DevelopmentRole
from app.schemas.profiles import ProfilePublic
from app.schemas.topics import TopicOut
from app.services.matching import cosine, rank_teammates, rank_topics, teammate_recommendation, topic_recommendation


def profile(user_id=1, role="BACKEND", skills=None, interests=(1,)):
    return ProfilePublic(
        user_id=user_id, full_name=f"Student {user_id}", primary_role=role, bio=None, preferred_methodologies=None,
        skills=[dict(skill_id=key, name=f"Skill {key}", category="IT", proficiency=value) for key, value in (skills or {}).items()],
        interests=[dict(id=key, name=f"Interest {key}") for key in interests],
    )


def topic(topic_id=1, prerequisites=None, roles=("BACKEND",), interests=(1,)):
    return TopicOut(
        id=topic_id, supervisor_id=10, title="Topic", description="Description", expected_deliverables="Results", max_team_size=3, status="AVAILABLE",
        supervisor=dict(supervisor_id=10, full_name="Supervisor", max_teams=2, approved_teams=1, remaining_teams=1),
        prerequisites=[dict(skill_id=key, name=f"Skill {key}", category="IT", min_proficiency=value) for key, value in (prerequisites or {}).items()],
        required_roles=list(roles), interests=[dict(id=key, name=f"Interest {key}") for key in interests],
    )


@pytest.mark.parametrize("left,right,expected", [({}, {}, 0), ({1: 5}, {}, 0), ({1: 5}, {2: 5}, 0), ({1: 3, 2: 4}, {1: 3, 2: 4}, 1), ({1: 3, 2: 4}, {1: 5}, 0.6)])
def test_cosine_known_vectors(left, right, expected):
    assert cosine(left, right) == pytest.approx(expected)


def test_topic_score_hand_calculation_and_proficiency():
    result = topic_recommendation(profile(skills={1: 3, 2: 4}, interests=(1, 2)), topic(prerequisites={1: 5}, interests=(1, 3)))
    assert result.explainability.skill_score == 36
    assert result.explainability.interest_score == pytest.approx(100 / 3, abs=0.0001)
    assert result.score == pytest.approx(21.6 + 15 + 8.3333)
    assert result.explainability.prerequisite_gaps == ["Skill 1"]
    low = topic_recommendation(profile(skills={1: 1}), topic(prerequisites={1: 5}))
    high = topic_recommendation(profile(skills={1: 5}), topic(prerequisites={1: 5}))
    assert low.score == 52 and high.score == 100


def test_fullstack_role_expansion():
    result = topic_recommendation(profile(role="FULLSTACK"), topic(roles=("FRONTEND", "BACKEND", "ML")))
    assert result.explainability.role_balance_score == pytest.approx(200 / 3, abs=0.0001)
    assert topic_recommendation(profile(role="BACKEND"), topic(roles=("FULLSTACK",))).explainability.role_balance_score == 50


def test_teammate_complementarity_and_duplicate_penalty():
    context = [profile(skills={1: 5})]
    candidates = [profile(2, "BACKEND", {1: 5}), profile(3, "FRONTEND", {1: 5}), profile(4, "ML", {2: 5}), profile(5, "FULLSTACK", {1: 5})]
    ranked = rank_teammates(context, [DevelopmentRole.BACKEND], candidates)
    assert [item.profile.user_id for item in ranked] == [4, 3, 5, 2]
    assert [item.score for item in ranked] == [100, 60, 35, 20]
    assert ranked[0].explainability.newly_covered_roles == [DevelopmentRole.ML]
    assert ranked[-1].explainability.matched_skills == ["Skill 1"]


def test_team_union_and_maximum_levels():
    context = [profile(skills={1: 2}, interests=(1,)), profile(2, "FRONTEND", {1: 5}, (2,))]
    result = teammate_recommendation(context, [DevelopmentRole.BACKEND, DevelopmentRole.FRONTEND], profile(3, "ML", {1: 5, 2: 5}, (1, 2)))
    assert result.score == 80
    assert result.explainability.skill_score == 50


def test_empty_profiles_are_finite_and_explained():
    empty = profile(interests=())
    result = topic_recommendation(empty, topic(roles=(), interests=()))
    assert result.score == 0 and len(result.explainability.warnings) == 4
    teammate = teammate_recommendation([empty], [DevelopmentRole.BACKEND], profile(2, interests=()))
    assert teammate.score == 0 and len(teammate.explainability.warnings) == 3


def test_weights_contributions_bounds_and_stable_ties():
    own = profile(skills={1: 3, 2: 4})
    results = rank_topics(own, [topic(2, {1: 4}), topic(1, {1: 4})])
    assert [item.topic.id for item in results] == [1, 2]
    teammates = rank_teammates([own], [DevelopmentRole.BACKEND], [profile(3, "ML"), profile(2, "ML")])
    assert [item.profile.user_id for item in teammates] == [2, 3]
    for item in [*results, *teammates]:
        explanation = item.explainability
        assert sum(explanation.weights.model_dump().values()) == pytest.approx(1)
        assert sum(explanation.contributions.model_dump().values()) == pytest.approx(item.score, abs=0.0001)
        assert item.score == explanation.score and 0 <= item.score <= 100


def test_500_candidate_ranking_performance():
    own = profile(skills={key: 3 for key in range(1, 23)}, interests=range(1, 9))
    candidates = [profile(index + 2, "FRONTEND", {key: 1 + (index + key) % 5 for key in range(1, 23)}, range(1, 9)) for index in range(500)]
    timings = []
    for _ in range(3):
        started = perf_counter()
        results = rank_teammates([own], [DevelopmentRole.BACKEND], candidates)
        timings.append(perf_counter() - started)
        assert len(results) == 500
    print(f"500-profile engine timings: {timings}")
    assert max(timings) < 3.0
