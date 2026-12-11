from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Tone = Annotated[float, Field(ge=0, le=1)]
Row = Annotated[list[Tone], Field(min_length=6,max_length=6)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid",allow_inf_nan=False,str_strip_whitespace=True)


class SessionInput(Body):
    stone_id: int = Field(ge=1)
    paper_id: int = Field(ge=1)
    folio: str = Field(pattern=r"^[A-Z0-9-]{3,30}$")


class Grid(Body):
    pixels: list[Row] = Field(min_length=6,max_length=6)


class Patch(Body):
    cell: int = Field(ge=0,le=8)
    pixels: list[Tone] = Field(min_length=4,max_length=4)


class Patches(Body):
    blocks: list[Patch] = Field(min_length=1,max_length=9)


class DryProbe(Body):
    cell: int = Field(ge=0,le=8)
    verified_tone: Tone


class ClassClaimInput(BaseModel):
    """Teacher's circle-and-claim request.

    The workflow is driven by the narrative rather than one rigid wire shape:
    the class can be named by code, or the nine circled rubbings by session id
    or folio.  Unknown/alias fields are retained and normalised by the service
    so callers may use the project's English names or the story's Chinese
    vocabulary.
    """

    model_config = ConfigDict(extra="allow", allow_inf_nan=False, str_strip_whitespace=True)

    class_code: str | None = Field(default=None, max_length=80)
    claim_key: str | None = Field(default=None, max_length=160)
    session_ids: list[int] | None = None
    folios: list[str] | None = None
    reach_side: str | None = Field(default=None, max_length=24)
    orientation: int | str | float | None = None
    mounting: dict | None = None

