from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status: int = 400,
        field: str | None = None,
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.details = details
        self.code = code
        self.message = message
        self.status = status
        self.field = field


class ParseError(AppError):
    def __init__(
        self, code: str, message: str, status: int = 422, field: str | None = None
    ) -> None:
        super().__init__(code, message, status, field)


def _body(
    code: str, message: str, field: str | None, details: dict[str, object] | None = None
) -> dict[str, dict[str, object]]:
    err: dict[str, object] = {"code": code, "message": message}
    if field is not None:
        err["field"] = field
    if details is not None:
        err["details"] = details
    return {"error": err}


async def _app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return JSONResponse(
        _body(exc.code, exc.message, exc.field, exc.details), status_code=exc.status
    )


async def _validation_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = [str(p) for p in first.get("loc", ()) if p not in ("body", "query", "path")]
    field = str(loc[-1]) if loc else None
    message = str(first.get("msg", "Invalid request"))
    return JSONResponse(_body("validation_error", message, field), status_code=422)


def register_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
