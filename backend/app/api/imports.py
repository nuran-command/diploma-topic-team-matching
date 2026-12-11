from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request

from app.api.dependencies import DepartmentAdmin, Session
from app.schemas.imports import ImportPreview, ImportRole
from app.services.imports import MAX_CSV_BYTES, preview_import

router = APIRouter(prefix="/admin/imports", tags=["Import preview"])


@router.post("/preview", response_model=ImportPreview, openapi_extra={"requestBody": {"required": True, "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}}}})
async def preview_csv(request: Request, session: Session, admin: DepartmentAdmin, role: Annotated[ImportRole, Query()]):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "text/csv":
        raise HTTPException(status_code=415, detail="Use Content-Type: text/csv with a raw UTF-8 CSV body")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_CSV_BYTES:
            raise HTTPException(status_code=413, detail="CSV must not exceed 1 MiB")
        content.extend(chunk)
    return await preview_import(session, bytes(content), role)
