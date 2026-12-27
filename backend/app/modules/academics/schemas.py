from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

_YearName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
_ClassName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
_SectionName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]


class AcademicYearOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    name: str
    start_date: date
    end_date: date
    is_current: bool


class AcademicYearCreate(BaseModel):
    name: _YearName
    start_date: date
    end_date: date
    is_current: bool = False
    school_id: int | None = None  # only used by the platform super admin

    @model_validator(mode="after")
    def _dates(self) -> "AcademicYearCreate":
        if self.end_date <= self.start_date:
            raise ValueError("The end date must be after the start date")
        return self


class AcademicYearUpdate(BaseModel):
    name: _YearName | None = None
    start_date: date | None = None
    end_date: date | None = None
    is_current: bool | None = None


class ClassOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    branch_id: int
    name: str
    level: int


class ClassCreate(BaseModel):
    name: _ClassName
    level: int = Field(ge=1, le=12)
    # Required unless the creator belongs to a single branch.
    branch_id: int | None = None


class ClassUpdate(BaseModel):
    name: _ClassName | None = None
    level: int | None = Field(default=None, ge=1, le=12)


class SectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    branch_id: int
    class_id: int
    name: str


class SectionCreate(BaseModel):
    class_id: int
    name: _SectionName


class SectionUpdate(BaseModel):
    name: _SectionName
