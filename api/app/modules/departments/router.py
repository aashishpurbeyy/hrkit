from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.app.core.dependencies import CurrentUser, CurrentUserDep, DbSession, PaginationDep, require_roles
from api.app.core.schemas import Page, to_page
from api.app.core.security import Role
from api.app.modules.departments import service
from api.app.modules.departments.schemas import DepartmentCreate, DepartmentRead, DepartmentUpdate
from api.app.modules.employees.schemas import EmployeeRead

router = APIRouter(prefix="/departments", tags=["Departments"])

CanManage = Annotated[CurrentUser, Depends(require_roles(Role.HR_MANAGER))]
CanViewStaff = Annotated[CurrentUser, Depends(require_roles(Role.HR_MANAGER, Role.PAYROLL_OFFICER))]


@router.get("", response_model=Page[DepartmentRead])
def list_departments(
    _: CurrentUserDep,
    db: DbSession,
    page: PaginationDep,
    search: Annotated[str | None, Query(max_length=100)] = None,
) -> Page[DepartmentRead]:
    items, total = service.list_departments(db, page.skip, page.limit, search)
    return Page[DepartmentRead](
        items=service.to_reads(db, items), total=total, skip=page.skip, limit=page.limit
    )


@router.post("", response_model=DepartmentRead, status_code=status.HTTP_201_CREATED)
def create_department(data: DepartmentCreate, _: CanManage, db: DbSession) -> DepartmentRead:
    return service.to_read(db, service.create_department(db, data))


@router.get("/{department_id}", response_model=DepartmentRead)
def get_department(department_id: int, _: CurrentUserDep, db: DbSession) -> DepartmentRead:
    return service.to_read(db, service.get_department(db, department_id))


@router.patch("/{department_id}", response_model=DepartmentRead)
def update_department(
    department_id: int, data: DepartmentUpdate, _: CanManage, db: DbSession
) -> DepartmentRead:
    return service.to_read(db, service.update_department(db, department_id, data))


@router.delete("/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_department(department_id: int, _: CanManage, db: DbSession) -> None:
    """Delete an empty department. Departments with employees or job postings are kept."""
    service.delete_department(db, department_id)


@router.get("/{department_id}/employees", response_model=Page[EmployeeRead])
def list_department_employees(
    department_id: int,
    _: CanViewStaff,
    db: DbSession,
    page: PaginationDep,
    include_terminated: bool = False,
) -> Page[EmployeeRead]:
    items, total = service.list_department_employees(
        db, department_id, page.skip, page.limit, include_terminated
    )
    return to_page(EmployeeRead, items, total, page)


@router.put("/{department_id}/employees/{employee_id}", response_model=EmployeeRead)
def assign_employee(department_id: int, employee_id: int, _: CanManage, db: DbSession) -> EmployeeRead:
    """Assign an employee to this department (moving them from any other)."""
    return EmployeeRead.model_validate(service.assign_employee(db, department_id, employee_id))


@router.delete("/{department_id}/employees/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def unassign_employee(department_id: int, employee_id: int, _: CanManage, db: DbSession) -> None:
    service.unassign_employee(db, department_id, employee_id)
