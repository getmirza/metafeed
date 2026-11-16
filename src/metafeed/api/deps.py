"""Shared FastAPI dependencies. `current_user` and `get_db` are bound in `create_app`."""

from __future__ import annotations

from fastapi import Request
from pymongo.database import Database


def get_db(request: Request) -> Database:
    return request.app.state.db
