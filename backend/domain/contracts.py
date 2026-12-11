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
