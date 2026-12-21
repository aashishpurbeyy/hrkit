from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.app.core.dependencies import CurrentUser, CurrentUserDep, DbSession, PaginationDep, require_roles
from api.app.core.schemas import Page, to_page
from api.app.core.security import Role
from api.app.modules.auth import service as auth_service
from api.app.modules.employees import service
from api.app.modules.employees.models import EmployeeStatus, EmploymentType
from api.app.modules.employees.schemas import DirectoryEntry, EmployeeCreate, EmployeeRead, EmployeeUpdate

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


@router.get("/directory", response_model=Page[DirectoryEntry])
def list_directory(
    _: CurrentUserDep,
    db: DbSession,
    page: PaginationDep,
    department_id: int | None = None,
    search: Annotated[str | None, Query(max_length=100, description="Name, email or job title")] = None,
) -> Page[DirectoryEntry]:
    """The staff directory, open to every signed-in user. Leavers are left out."""
    items, total = service.list_directory(db, page.skip, page.limit, department_id, search)
    return to_page(DirectoryEntry, items, total, page)


@router.get("/me", response_model=EmployeeRead)
def get_my_record(current: CurrentUserDep, db: DbSession) -> EmployeeRead:
    """The signed-in user's own employee record, matched by email. 404 if they don't have one."""
    user = auth_service.get_user(db, current.id)
    return EmployeeRead.model_validate(service.get_by_email(db, user.email))


@router.get("/directory/{employee_id}", response_model=DirectoryEntry)
def get_directory_entry(employee_id: int, _: CurrentUserDep, db: DbSession) -> DirectoryEntry:
    """One colleague's directory entry, open to every signed-in user. Leavers are not found."""
    return DirectoryEntry.model_validate(service.get_directory_entry(db, employee_id))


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
