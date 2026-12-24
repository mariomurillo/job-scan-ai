from fastapi import APIRouter

from app.api import history, llm_settings, meta, resumes, rewrites, scans

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(meta.router)
api_router.include_router(llm_settings.router)
api_router.include_router(resumes.router)
api_router.include_router(history.router)
api_router.include_router(rewrites.router)
api_router.include_router(scans.router)
