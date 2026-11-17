"""Request bodies for the projects API. Limits come from docs/v1/tasks/T02-projects-api.md."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)]
Topic = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=500)]
Visibility = Literal["public", "private"]


class ProjectSettingsBody(BaseModel):
    """Only the keys given are stored; a missing key means the default."""

    outside_enabled: bool | None = None
    feed_cap: int | None = Field(default=None, ge=3, le=15)
    in_all_feed: bool | None = None


class ProjectCreate(BaseModel):
    title: Title
    topic: Topic
    visibility: Visibility = "public"
    settings: ProjectSettingsBody | None = None


class ProjectPatch(BaseModel):
    title: Title | None = None
    topic: Topic | None = None
    visibility: Visibility | None = None
    settings: ProjectSettingsBody | None = None


class SourceCreate(BaseModel):
    kind: Literal["rss", "item"]
    url: str = Field(min_length=1, max_length=2000)


class ReactionBody(BaseModel):
    kind: Literal["add", "reject"]
