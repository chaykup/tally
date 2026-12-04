from fastapi import FastAPI

from app.auth import router as auth_router
from app.users import router as users_router
from tally_common.app import build_app


def create_app() -> FastAPI:
    app = build_app("auth", [auth_router, users_router])

    # Older callers may still use the unversioned URLs.
    app.include_router(auth_router, include_in_schema=False)
    app.include_router(users_router, include_in_schema=False)
    return app


app = create_app()
