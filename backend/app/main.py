import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router
from app.config import Settings
from app.db.session import init_db, make_engine, make_session_factory
from app.errors import register_handlers
from app.llm.keys import KeyStore
from app.logging_config import (
    configure_logging,
    install_redaction,
    register_request_logging,
)
from app.scoring.weights import ENGINE_VERSION


def _register_docx_exporter() -> None:
    """Plan 16e2: the real DOCX exporter, unless one is already registered (tests inject fakes)."""
    from app.errors import AppError
    from app.rewrite.export.docx import DocxResumeExporter
    from app.services.rewrite_export_port import get_docx_exporter, set_docx_exporter

    try:
        get_docx_exporter()
    except AppError:
        set_docx_exporter(DocxResumeExporter())


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title="ResuMatch", version=ENGINE_VERSION)
    app.state.settings = settings
    app.state.llm_keys = KeyStore(os.environ)  # read once; changing keys needs a restart
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    configure_logging(settings.log_level)
    install_redaction(app.state.llm_keys.all_values)
    register_request_logging(app)
    register_handlers(app)

    engine = make_engine(settings)
    init_db(engine)
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.include_router(api_router)
    _register_docx_exporter()

    return app


app = create_app()
