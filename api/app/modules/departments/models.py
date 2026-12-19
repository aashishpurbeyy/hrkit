from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.app.core.database import Base, TimestampMixin

if TYPE_CHECKING:
    from api.app.modules.employees.models import Employee
    from api.app.modules.recruitment.models import JobPosting


class Department(TimestampMixin, Base):
    __tablename__ = "departments"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(100))
    budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    employees: Mapped[list["Employee"]] = relationship(back_populates="department")
    job_postings: Mapped[list["JobPosting"]] = relationship(back_populates="department")
