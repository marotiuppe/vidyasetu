from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

_Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class BranchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    name: str
    code: str
    is_active: bool


class BranchCreate(BaseModel):
    name: _Name
    code: str = Field(min_length=1, max_length=50, pattern=r"^[a-z0-9_-]+$")
    # Only used by the platform super admin; school owners always use their own school.
    school_id: int | None = None


class BranchUpdate(BaseModel):
    name: _Name | None = None
    is_active: bool | None = None
