from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Request

from app.api.dependencies import DepartmentAdmin, Session
from app.schemas.imports import ImportPreview, ImportResult, ImportRole
from app.services.imports import MAX_CSV_BYTES, confirm_import, create_confirmation_token, preview_import

router = APIRouter(prefix="/admin/imports", tags=["CSV imports"])
CSV_BODY = {"requestBody": {"required": True, "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}}}}


async def read_csv(request):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "text/csv":
        raise HTTPException(status_code=415, detail="Use Content-Type: text/csv with a raw UTF-8 CSV body")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_CSV_BYTES:
            raise HTTPException(status_code=413, detail="CSV must not exceed 1 MiB")
        content.extend(chunk)
    return bytes(content)


@router.post("/preview", response_model=ImportPreview, openapi_extra=CSV_BODY)
async def preview_csv(request: Request, session: Session, admin: DepartmentAdmin, role: Annotated[ImportRole, Query()]):
    content = await read_csv(request)
    result = await preview_import(session, content, role)
    if result.can_import:
        result.confirmation_token = create_confirmation_token(content, role, admin.id)
    return result


@router.post("/confirm", response_model=ImportResult, status_code=201, openapi_extra=CSV_BODY)
async def confirm_csv(request: Request, session: Session, admin: DepartmentAdmin, role: Annotated[ImportRole, Query()], confirmation_token: Annotated[str, Header(alias="X-Import-Preview-Token", min_length=1, max_length=2048)]):
    return await confirm_import(session, admin.id, await read_csv(request), role, confirmation_token)
