from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from telescope.shared.errors import (
    ClassInUse,
    Conflict,
    DomainError,
    InvalidInput,
    KeyTaken,
    NameTaken,
    NotFound,
    StorageError,
    VersionConflict,
)

HTTP = {
    NotFound: (404, "not_found"),
    NameTaken: (409, "name_taken"),
    KeyTaken: (409, "key_taken"),
    ClassInUse: (409, "class_in_use"),
    VersionConflict: (409, "version_conflict"),
    Conflict: (409, "conflict"),
    InvalidInput: (422, "invalid_request"),
    StorageError: (500, "storage_error"),
}


def body(code: str, message: str, details: dict[str, object] | None = None) -> dict:
    return {"error": {"code": code, **(details or {}), "message": message}}


def install(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain(_: Request, exc: DomainError) -> JSONResponse:
        kind = next(k for k in type(exc).__mro__ if k in HTTP)
        status, code = HTTP[kind]
        return JSONResponse(body(code, str(exc), exc.details()), status_code=status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"][1:])
        return JSONResponse(
            body("invalid_request", f"{where}: {first['msg']}".strip(": ")),
            status_code=422,
        )
