from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.app.core.dependencies import CurrentUser, DbSession, PaginationDep, require_roles
from api.app.core.schemas import Page, to_page
from api.app.core.security import Role
from api.app.modules.employees import service
from api.app.modules.employees.models import EmployeeStatus, EmploymentType
from api.app.modules.employees.schemas import EmployeeCreate, EmployeeRead, EmployeeUpdate

router = APIRouter(prefix="/employees", tags=["Employees"])

CanRead = Annotated[CurrentUser, Depends(require_roles(Role.HR_MANAGER, Role.PAYROLL_OFFICER))]
CanWrite = Annotated[CurrentUser, Depends(require_roles(Role.HR_MANAGER))]


@router.get("", response_model=Page[EmployeeRead])
def list_employees(
    _: CanRead,
    db: DbSession,
    page: PaginationDep,
    department_id: int | None = None,
    status: EmployeeStatus | None = None,
    employment_type: EmploymentType | None = None,
    search: Annotated[str | None, Query(max_length=100, description="Name, email, number or job title")] = None,
) -> Page[EmployeeRead]:
    items, total = service.list_employees(
        db, page.skip, page.limit, department_id, status, employment_type, search
    )
    return to_page(EmployeeRead, items, total, page)


@router.post("", response_model=EmployeeRead, status_code=status.HTTP_201_CREATED)
def create_employee(data: EmployeeCreate, _: CanWrite, db: DbSession) -> EmployeeRead:
    return EmployeeRead.model_validate(service.create_employee(db, data))


@router.get("/{employee_id}", response_model=EmployeeRead)
def get_employee(employee_id: int, _: CanRead, db: DbSession) -> EmployeeRead:
    return EmployeeRead.model_validate(service.get_employee(db, employee_id))


@router.patch("/{employee_id}", response_model=EmployeeRead)
def update_employee(employee_id: int, data: EmployeeUpdate, _: CanWrite, db: DbSession) -> EmployeeRead:
    return EmployeeRead.model_validate(service.update_employee(db, employee_id, data))


@router.delete("/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_employee(employee_id: int, _: CanWrite, db: DbSession) -> None:
    """Permanently remove an employee. To keep their history, set status to `terminated` instead."""
    service.delete_employee(db, employee_id)
