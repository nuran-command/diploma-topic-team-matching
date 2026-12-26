from math import sqrt

from app.models.enums import DevelopmentRole
from app.schemas.profiles import ProfilePublic
from app.schemas.recommendations import Criteria, Explainability, TeammateRecommendation, TeamCandidatePreview, TeamExplainability, TeamRoleCoverage, TeamSkillSource, TopicSkillComparison, TeamTopicRecommendation, TopicRecommendation
from app.schemas.topics import TopicOut

TOPIC_WEIGHTS = Criteria(skill_score=0.60, role_balance_score=0.15, interest_score=0.25)
TEAMMATE_WEIGHTS = Criteria(skill_score=0.40, role_balance_score=0.40, interest_score=0.20)


def capabilities(roles) -> set[DevelopmentRole]:
    result = set(roles)
    if DevelopmentRole.FULLSTACK in result:
        result.remove(DevelopmentRole.FULLSTACK)
        result.update((DevelopmentRole.FRONTEND, DevelopmentRole.BACKEND))
    return result


def cosine(left: dict[int, int], right: dict[int, int]) -> float:
    denominator = sqrt(sum(value * value for value in left.values()) * sum(value * value for value in right.values()))
    return min(1.0, sum(value * right.get(key, 0) for key, value in left.items()) / denominator) if denominator else 0.0


def jaccard(left: set[int], right: set[int]) -> float:
    return len(left & right) / len(left | right) if left or right else 0.0


def explanation(skill, role, interest, weights, matched_skills, matched_interests, reasons, warnings, **details) -> Explainability:
    values = dict(skill_score=100 * skill, role_balance_score=100 * role, interest_score=100 * interest)
    contributions = Criteria(**{key: round(value * getattr(weights, key), 4) for key, value in values.items()})
    return Explainability(
        score=round(sum(contributions.model_dump().values()), 4),
        **{key: round(value, 4) for key, value in values.items()},
        weights=weights, contributions=contributions,
        matched_skills=sorted(matched_skills), matched_interests=sorted(matched_interests),
        reasons=reasons, warnings=warnings, **details,
    )


def topic_recommendation(profile: ProfilePublic, topic: TopicOut) -> TopicRecommendation:
    skills = {item.skill_id: item.proficiency for item in profile.skills}
    return score_topic(skills, capabilities([profile.primary_role]), {item.id for item in profile.interests}, topic)


def score_topic(skills, own_roles, own_interests, topic):
    required = {item.skill_id: item.min_proficiency for item in topic.prerequisites}
    coverage = sum(min(skills.get(key, 0) / value, 1) for key, value in required.items()) / len(required) if required else 0.0
    wanted_roles = capabilities(topic.required_roles)
    interests = {item.id for item in topic.interests}
    matched_interests = [item.name for item in topic.interests if item.id in own_interests]
    gaps = [item.name for item in topic.prerequisites if skills.get(item.skill_id, 0) < item.min_proficiency]
    warnings = []
    if not skills:
        warnings.append("Your profile has no skills; skill score is zero")
    if not required:
        warnings.append("Topic has no prerequisites; skill score is zero")
    if not own_interests or not interests:
        warnings.append("Research interests are incomplete; interest score is zero")
    if not wanted_roles:
        warnings.append("Topic has no required roles; role score is zero")
    reasons = [f"Supervisor has {topic.supervisor.remaining_teams} remaining team places"]
    if gaps:
        reasons.append("Prerequisite levels not yet met: " + ", ".join(sorted(gaps)))
    if matched_interests:
        reasons.append("Shared interests: " + ", ".join(sorted(matched_interests)))
    if own_roles & wanted_roles:
        reasons.append("Covers required roles: " + ", ".join(sorted(own_roles & wanted_roles)))
    result = explanation(
        cosine(skills, required) * coverage,
        len(own_roles & wanted_roles) / len(wanted_roles) if wanted_roles else 0.0,
        jaccard(own_interests, interests), TOPIC_WEIGHTS,
        [item.name for item in topic.prerequisites if item.skill_id in skills], matched_interests,
        reasons, warnings, prerequisite_gaps=sorted(gaps),
    )
    return TopicRecommendation(topic=topic, score=result.score, explainability=result)


def teammate_recommendation(context: list[ProfilePublic], roles, candidate: ProfilePublic) -> TeammateRecommendation:
    skills = {}
    interests = set()
    for profile in context:
        for item in profile.skills:
            skills[item.skill_id] = max(skills.get(item.skill_id, 0), item.proficiency)
        interests.update(item.id for item in profile.interests)
    candidate_skills = {item.skill_id: item.proficiency for item in candidate.skills}
    total = sum(candidate_skills.values())
    skill_score = sum(max(value - skills.get(key, 0), 0) for key, value in candidate_skills.items()) / total if total else 0.0
    covered = capabilities(roles)
    offered = capabilities([candidate.primary_role])
    new_roles = offered - covered
    role_score = max(0, (len(new_roles) - 0.25 * len(offered & covered)) / len(offered))
    candidate_interests = {item.id for item in candidate.interests}
    shared_interests = [item.name for item in candidate.interests if item.id in interests]
    reasons = []
    if new_roles:
        reasons.append("Covers missing roles: " + ", ".join(sorted(new_roles)))
    if offered & covered:
        reasons.append("Duplicates covered roles: " + ", ".join(sorted(offered & covered)))
    if skill_score:
        reasons.append("Adds new skills or higher proficiency levels")
    if shared_interests:
        reasons.append("Shared interests: " + ", ".join(sorted(shared_interests)))
    warnings = []
    if not skills:
        warnings.append("Context has no skills; complementarity is based on incomplete data")
    if not candidate_skills:
        warnings.append("Candidate has no skills; skill score is zero")
    if not interests or not candidate_interests:
        warnings.append("Research interests are incomplete; interest score is zero")
    result = explanation(
        skill_score, role_score, jaccard(interests, candidate_interests), TEAMMATE_WEIGHTS,
        [item.name for item in candidate.skills if item.skill_id in skills], shared_interests,
        reasons, warnings, newly_covered_roles=sorted(new_roles),
    )
    return TeammateRecommendation(profile=candidate, score=result.score, explainability=result)


def rank_topics(profile, topics):
    return sorted((topic_recommendation(profile, topic) for topic in topics), key=lambda item: (-item.score, item.topic.id))


def rank_team_topics(context, roles, topics):
    if not context or len(context) != len(roles):
        raise ValueError("Team ranking requires profiles and their accepted team roles")
    skills, interests, skill_owners = {}, set(), {}
    for profile in context:
        for skill in profile.skills:
            if skill.proficiency > skills.get(skill.skill_id, 0):
                skills[skill.skill_id] = skill.proficiency
                skill_owners[skill.skill_id] = {profile.user_id}
            elif skill.proficiency == skills[skill.skill_id]:
                skill_owners[skill.skill_id].add(profile.user_id)
        interests.update(item.id for item in profile.interests)
    covered = capabilities(roles)
    ranked = []
    for topic in topics:
        if topic.max_team_size < len(context):
            continue
        result = score_topic(skills, covered, interests, topic)
        wanted = capabilities(topic.required_roles)
        sources = [TeamSkillSource(skill_id=item.skill_id, proficiency=skills[item.skill_id], user_ids=sorted(skill_owners[item.skill_id])) for item in sorted(topic.prerequisites, key=lambda item: item.skill_id) if item.skill_id in skills]
        details = result.explainability.model_dump(exclude={"version"})
        details["warnings"] = [warning.replace("Your profile", "Team") for warning in details["warnings"]]
        if any(not profile.skills for profile in context):
            details["warnings"].append("Some accepted members have no declared skills; team data is incomplete")
        details["reasons"].append(f"Uses {len(context)} accepted members; maximum proficiency per skill and union of interests and team roles")
        if wanted - covered:
            details["reasons"].append("Missing required roles: " + ", ".join(sorted(wanted - covered)))
        explained = TeamExplainability(**details, covered_roles=sorted(wanted & covered), missing_roles=sorted(wanted - covered), skill_sources=sources)
        ranked.append(TeamTopicRecommendation(topic=topic, score=result.score, explainability=explained))
    return sorted(ranked, key=lambda item: (-item.score, item.topic.id))


def compare_team_topic_coverage(team_id, context, roles, candidate, candidate_role, topic):
    before = rank_team_topics(context, roles, [topic])[0].explainability
    after = rank_team_topics([*context, candidate], [*roles, candidate_role], [topic])[0].explainability
    before_levels = {skill.skill_id: skill.proficiency for skill in before.skill_sources}
    after_levels = {skill.skill_id: skill.proficiency for skill in after.skill_sources}

    skills = []
    for requirement in topic.prerequisites:
        before_level = before_levels.get(requirement.skill_id, 0)
        after_level = after_levels.get(requirement.skill_id, 0)
        skills.append(TopicSkillComparison(
            skill_id=requirement.skill_id, name=requirement.name, min_proficiency=requirement.min_proficiency,
            before_proficiency=before_level, after_proficiency=after_level,
            met_before=before_level >= requirement.min_proficiency,
            met_after=after_level >= requirement.min_proficiency,
        ))
    return TeamCandidatePreview(
        team_id=team_id, topic_id=topic.id, member_user_ids=[profile.user_id for profile in context],
        candidate_user_id=candidate.user_id, candidate_role=candidate_role,
        skill_requirements=skills,
        role_coverage_before=TeamRoleCoverage(covered_roles=before.covered_roles, missing_roles=before.missing_roles),
        role_coverage_after=TeamRoleCoverage(covered_roles=after.covered_roles, missing_roles=after.missing_roles),
        newly_covered_roles=sorted(set(after.covered_roles) - set(before.covered_roles)),
    )


def rank_teammates(context, roles, candidates):
    return sorted((teammate_recommendation(context, roles, candidate) for candidate in candidates), key=lambda item: (-item.score, item.profile.user_id))
