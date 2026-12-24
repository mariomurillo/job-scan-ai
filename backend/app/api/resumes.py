from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api_schemas import ResumeDetail, ResumeList, ResumeOut
from app.config import Settings
from app.db.models import Resume
from app.db.session import get_db
from app.services import resume_service

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.post("", response_model=ResumeOut, status_code=201)
async def create_resume(
    request: Request,
    response: Response,
    file: UploadFile | None = File(None),  # noqa: B008
    text: str | None = Form(None),
    name: str | None = Form(None),
    db: Session = Depends(get_db),  # noqa: B008
) -> ResumeOut:
    settings: Settings = request.app.state.settings
    data: bytes | None = None
    filename: str | None = None
    if file is not None and file.filename:
        data = await file.read(settings.max_upload_bytes + 1)
        filename = file.filename
    row, created = resume_service.create_resume(
        db, settings, data=data, filename=filename, text=text, name=name
    )
    if not created:
        response.status_code = 200
    return resume_service.to_out(row)


@router.get("", response_model=ResumeList)
def list_resumes(db: Session = Depends(get_db)) -> ResumeList:  # noqa: B008
    rows = db.scalars(select(Resume).order_by(Resume.created_at.desc(), Resume.id)).all()
    return ResumeList(items=[resume_service.to_out(r) for r in rows])


@router.get("/{resume_id}", response_model=ResumeDetail)
def get_resume(resume_id: str, db: Session = Depends(get_db)) -> ResumeDetail:  # noqa: B008
    return resume_service.to_detail(resume_service.get_resume(db, resume_id))


@router.delete("/{resume_id}", status_code=204)
def delete_resume(resume_id: str, db: Session = Depends(get_db)) -> Response:  # noqa: B008
    resume_service.delete_resume(db, resume_id)
    return Response(status_code=204)
