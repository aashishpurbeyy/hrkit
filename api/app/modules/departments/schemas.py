from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from api.app.core.schemas import ORMModel, UtcDatetimeOut

DepartmentCode = Annotated[
    str, Field(min_length=2, max_length=10, pattern=r"^[A-Za-z0-9]+$"), AfterValidator(str.upper)
]
Budget = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    code: DepartmentCode
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=100)
    budget: Budget | None = None


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    code: DepartmentCode | None = None
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=100)
    budget: Budget | None = None


class DepartmentRef(ORMModel):
    """Short form used inside other resources."""

    id: int
    name: str
    code: str


class DepartmentRead(ORMModel):
    id: int
    name: str
    code: str
    description: str | None
    location: str | None
    budget: Decimal | None
    headcount: int = Field(default=0, description="Employees in the department who are not terminated")
    created_at: UtcDatetimeOut
    updated_at: UtcDatetimeOut
