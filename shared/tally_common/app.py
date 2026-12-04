"""Application factory shared by every service."""

from fastapi import APIRouter, FastAPI

from tally_common.errors import ErrorResponse, install_error_handlers

API_PREFIX = "/api/v1"


def build_app(service: str, routers: list[APIRouter], description: str = "") -> FastAPI:
    """A new app with versioned routes, the common error format and a health check."""
    app = FastAPI(
        title=f"Tally {service.capitalize()} Service",
        description=description,
        version="1.0.0",
        responses={422: {"model": ErrorResponse, "description": "Validation failed"}},
    )
    install_error_handlers(app)
    for router in routers:
        app.include_router(router, prefix=API_PREFIX)

    @app.get("/health", tags=["health"])
    def health():
        return {"status": "ok", "service": service}

    return app
