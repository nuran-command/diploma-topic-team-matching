from pydantic import BaseModel, Field

from app.models.enums import DevelopmentRole
from app.schemas.profiles import ProfilePublic
from app.schemas.topics import TopicOut


class Criteria(BaseModel):
    skill_score: float = Field(ge=0, le=100)
    role_balance_score: float = Field(ge=0, le=100)
    interest_score: float = Field(ge=0, le=100)


class Explainability(BaseModel):
    version: str = "v1"
    score: float = Field(ge=0, le=100)
    skill_score: float = Field(ge=0, le=100)
    role_balance_score: float = Field(ge=0, le=100)
    interest_score: float = Field(ge=0, le=100)
    weights: Criteria
    contributions: Criteria
    matched_skills: list[str]
    matched_interests: list[str]
    newly_covered_roles: list[DevelopmentRole] = Field(default_factory=list)
    prerequisite_gaps: list[str] = Field(default_factory=list)
    reasons: list[str]
    warnings: list[str]


class TopicRecommendation(BaseModel):
    topic: TopicOut
    score: float
    explainability: Explainability


class TeammateRecommendation(BaseModel):
    profile: ProfilePublic
    score: float
    explainability: Explainability


class TopicRecommendations(BaseModel):
    items: list[TopicRecommendation]
    total: int
    offset: int
    limit: int


class TeamSkillSource(BaseModel):
    skill_id: int
    proficiency: int
    user_ids: list[int]


class TeamExplainability(Explainability):
    version: str = "team-v1"
    covered_roles: list[DevelopmentRole]
    missing_roles: list[DevelopmentRole]
    skill_sources: list[TeamSkillSource]


class TeamTopicRecommendation(TopicRecommendation):
    explainability: TeamExplainability


class TeamTopicRecommendations(TopicRecommendations):
    team_id: int
    member_user_ids: list[int]
    items: list[TeamTopicRecommendation]


class TeammateRecommendations(BaseModel):
    items: list[TeammateRecommendation]
    team_id: int | None
    total: int
    offset: int
    limit: int


class TopicSkillComparison(BaseModel):
    skill_id: int
    name: str
    min_proficiency: int
    before_proficiency: int
    after_proficiency: int
    met_before: bool
    met_after: bool


class TeamRoleCoverage(BaseModel):
    covered_roles: list[DevelopmentRole]
    missing_roles: list[DevelopmentRole]


class TeamCandidatePreview(BaseModel):
    team_id: int
    topic_id: int
    member_user_ids: list[int]
    candidate_user_id: int
    candidate_role: DevelopmentRole
    skill_requirements: list[TopicSkillComparison]
    role_coverage_before: TeamRoleCoverage
    role_coverage_after: TeamRoleCoverage
    newly_covered_roles: list[DevelopmentRole]
