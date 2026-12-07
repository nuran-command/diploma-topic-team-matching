from typing import Annotated

from fastapi import APIRouter, Path

from app.api.dependencies import CurrentUser, DepartmentAdmin, Session
from app.schemas.profiles import ProfilePublic
from app.schemas.programs import ProgramAssignment, ProgramOut, ProgramWrite
from app.services import programs

router = APIRouter(tags=["Study programs"])
ResourceId = Annotated[int, Path(gt=0, le=2147483647)]


@router.get("/programs", response_model=list[ProgramOut])
async def list_programs(session: Session, user: CurrentUser):
    return await programs.list_programs(session)


@router.post("/programs", response_model=ProgramOut, status_code=201)
async def create_program(data: ProgramWrite, session: Session, admin: DepartmentAdmin):
    return await programs.save_program(session, admin.id, data)


@router.put("/programs/{program_id}", response_model=ProgramOut)
async def update_program(program_id: ResourceId, data: ProgramWrite, session: Session, admin: DepartmentAdmin):
    return await programs.save_program(session, admin.id, data, program_id)


@router.put("/admin/students/{user_id}/program", response_model=ProfilePublic)
async def assign_student_program(user_id: ResourceId, data: ProgramAssignment, session: Session, admin: DepartmentAdmin):
    return await programs.assign_program(session, admin.id, user_id, data.program_id)
