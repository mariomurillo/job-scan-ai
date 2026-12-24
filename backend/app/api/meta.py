from fastapi import APIRouter, Request

from app.api_schemas import HealthOut, LimitsOut, LlmMetaOut, MetaOut
from app.config import Settings
from app.llm.registry import PROVIDERS
from app.llm.settings_store import resolve
from app.nlp.taxonomy import taxonomy_version
from app.scoring.weights import ENGINE_VERSION

router = APIRouter(tags=["meta"])


@router.get("/meta", response_model=MetaOut)
def meta(request: Request) -> MetaOut:
    s: Settings = request.app.state.settings
    with request.app.state.session_factory() as db:
        r = resolve(db, s, request.app.state.llm_keys)
    return MetaOut(
        engine_version=ENGINE_VERSION,
        taxonomy_version=taxonomy_version(),
        limits=LimitsOut(
            max_upload_bytes=s.max_upload_bytes,
            max_text_chars=s.max_text_chars,
            min_job_text_chars=s.min_job_text_chars,
        ),
        llm=LlmMetaOut(
            provider=r.provider,
            label=PROVIDERS[r.provider].label if r.provider in PROVIDERS else r.provider,
            is_remote=r.is_remote,
            usable=r.usable,
        ),
    )


@router.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    return HealthOut(status="ok", engine_version=ENGINE_VERSION)
