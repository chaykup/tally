"""Paging query parameters shared by list endpoints."""

from dataclasses import dataclass

from fastapi import Query


@dataclass(frozen=True)
class Page:
    limit: int
    offset: int


def page(
    limit: int = Query(50, ge=1, le=100, description="Maximum rows to return."),
    offset: int = Query(0, ge=0, description="Rows to skip, for paging."),
) -> Page:
    return Page(limit, offset)
