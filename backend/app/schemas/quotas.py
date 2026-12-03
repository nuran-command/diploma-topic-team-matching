from pydantic import BaseModel, ConfigDict, Field


class QuotaWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_teams: int = Field(ge=0, le=2147483647, strict=True)


class SupervisorCapacity(BaseModel):
    supervisor_id: int
    full_name: str
    max_teams: int
    approved_teams: int
    remaining_teams: int


class SupervisorOverview(SupervisorCapacity):
    pending_applications: int
    topics_count: int


class AllocationStatistics(BaseModel):
    total_students: int
    total_supervisors: int
    total_teams: int
    approved_teams: int
    pending_applications: int
    students_in_teams: int
    students_without_team: int
    allocated_students: int
    unallocated_students: int
    allocation_percentage: float
    total_topics: int
    available_topics: int
    allocated_topics: int
    archived_topics: int
    total_supervisor_capacity: int
    remaining_supervisor_capacity: int
    supervisors_at_capacity: int
