"""One JSON error format for every service.

    {"detail": "Order not found"}
    {"detail": "Validation failed", "errors": [{"field": "body.quantity", "message": "..."}]}

`detail` is always a string. `errors` appears only on validation failures (422).
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import errors as pg
from pydantic import BaseModel
from sqlalchemy.exc import DataError, IntegrityError


class FieldError(BaseModel):
    field: str
    message: str


class ErrorResponse(BaseModel):
    detail: str
    errors: list[FieldError] | None = None


def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [
        {"field": ".".join(str(part) for part in e["loc"]), "message": e["msg"]} for e in exc.errors()
    ]
    return JSONResponse({"detail": "Validation failed", "errors": errors}, status_code=422)


def _integrity_error(_request: Request, exc: IntegrityError) -> JSONResponse:
    """Constraints are the final check when endpoints race, so report them as conflicts."""
    if isinstance(exc.orig, pg.UniqueViolation):
        detail = "A record with these values already exists"
    elif isinstance(exc.orig, pg.ForeignKeyViolation):
        detail = "This record is in use, or refers to a record that does not exist"
    else:
        detail = "The change conflicts with a database rule"
    return JSONResponse({"detail": detail}, status_code=409)


def _data_error(_request: Request, _exc: DataError) -> JSONResponse:
    return JSONResponse({"detail": "A value is out of range or not storable"}, status_code=422)


def _server_error(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(IntegrityError, _integrity_error)
    app.add_exception_handler(DataError, _data_error)
    app.add_exception_handler(Exception, _server_error)
