from datetime import date
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from app.core.schema_types import UtcDateTime
from app.modules.admissions.assistant_models import LeadStatus
from app.modules.students.schemas import Name200, _check_phone

Opt200 = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None,
    BeforeValidator(lambda v: (v.strip() or None) if isinstance(v, str) else v),
]
Opt300 = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None,
    BeforeValidator(lambda v: (v.strip() or None) if isinstance(v, str) else v),
]
Opt1000 = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None,
    BeforeValidator(lambda v: (v.strip() or None) if isinstance(v, str) else v),
]
Question300 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
Question300Required = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]
Answer2000 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Language = Literal["en", "mr"]


def _drop_blank_questions(v: Any) -> Any:
    """Blank entries in the visitor's question history are dropped, not refused."""
    if isinstance(v, list):
        return [s for s in v if not (isinstance(s, str) and not s.strip())]
    return v


# ---- public chat ----


class FaqPublic(BaseModel):
    id: int
    question: str
    answer: str
    keywords: str | None
    language: str
    branch_id: int | None


class AssistantOut(BaseModel):
    enabled: bool
    faqs: list[FaqPublic]


class LeadReference(BaseModel):
    reference: str


class LeadIn(BaseModel):
    """An enquiry from the public chat. Unknown fields are refused; `website` is a honeypot (must
    stay empty); `consent` must be true; `questions` are the visitor's own questions, as typed."""

    model_config = ConfigDict(extra="forbid")

    parent_name: Name200
    student_name: Opt200 = None
    phone: str
    branch_id: int | None = Field(default=None, ge=1)
    class_id: int | None = Field(default=None, ge=1)
    preferred_visit_date: date | None = None
    questions: Annotated[list[Question300], BeforeValidator(_drop_blank_questions)] = Field(
        default_factory=list, max_length=20
    )
    consent: Literal[True]
    website: Annotated[str, StringConstraints(max_length=200)] = ""

    _phone = field_validator("phone")(_check_phone)


# ---- staff: enquiries ----


class LeadOut(BaseModel):
    id: int
    parent_name: str
    student_name: str | None
    phone: str
    branch_id: int | None
    branch_name: str | None
    class_id: int | None
    class_name: str | None
    preferred_visit_date: date | None
    lead_status: LeadStatus
    note: str | None
    chat_history: list[str]
    created_at: UtcDateTime


class LeadPage(BaseModel):
    items: list[LeadOut]
    total: int
    page: int
    page_size: int


class LeadPatch(BaseModel):
    """Every field optional. Sending `note: null` clears the note."""

    model_config = ConfigDict(extra="forbid")

    lead_status: LeadStatus | None = None
    note: Opt1000 = None
    preferred_visit_date: date | None = None


# ---- staff: chat answers ----


class FaqOut(BaseModel):
    id: int
    branch_id: int | None
    branch_name: str | None
    question: str
    answer: str
    keywords: str | None
    language: str
    sort_order: int
    active: bool
    created_at: UtcDateTime
    updated_at: UtcDateTime


class FaqIn(BaseModel):
    """A new answer. `branch_id` null means every branch (school owner only); management always
    writes for its own branch."""

    model_config = ConfigDict(extra="forbid")

    question: Question300Required
    answer: Answer2000
    keywords: Opt300 = None
    language: Language = "en"
    sort_order: int = Field(default=0, ge=0, le=10000)
    active: bool = True
    branch_id: int | None = Field(default=None, ge=1)


class FaqPatch(BaseModel):
    """Every field optional. The branch of an answer cannot be changed; delete and add instead."""

    model_config = ConfigDict(extra="forbid")

    question: Question300Required | None = None
    answer: Answer2000 | None = None
    keywords: Opt300 = None
    language: Language | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10000)
    active: bool | None = None
