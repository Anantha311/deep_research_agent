from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, StringConstraints


class SessionCreated(BaseModel):
    session_id: UUID


Query = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
    AfterValidator(lambda value: value.replace("\x00", "")),
]


class ResearchRequest(BaseModel):
    query: Query


class Source(BaseModel):
    title: str
    url: str
    domain: str


class TurnOut(BaseModel):
    query: str
    answer: str
    sources: list[Source]
