from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from api.app.core.database import apply_updates, paginate
from api.app.core.exceptions import ConflictError, NotFoundError
from api.app.modules.departments.models import Department
from api.app.modules.departments.schemas import DepartmentCreate, DepartmentRead, DepartmentUpdate
from api.app.modules.employees.models import Employee, EmployeeStatus
from api.app.modules.employees.service import get_employee
from api.app.modules.recruitment.models import JobPosting


def get_department(db: Session, department_id: int) -> Department:
    department = db.get(Department, department_id)
    if department is None:
        raise NotFoundError("Department not found", {"department_id": department_id})
    return department


def headcounts(db: Session, department_ids: list[int]) -> dict[int, int]:
    """Number of non-terminated employees per department."""
    if not department_ids:
        return {}
    rows = db.execute(
        select(Employee.department_id, func.count(Employee.id))
        .where(
            Employee.department_id.in_(department_ids),
            Employee.status != EmployeeStatus.TERMINATED,
        )
        .group_by(Employee.department_id)
    )
    return {department_id: count for department_id, count in rows.all()}


def to_read(db: Session, department: Department) -> DepartmentRead:
    return to_reads(db, [department])[0]


def to_reads(db: Session, departments: list[Department]) -> list[DepartmentRead]:
    counts = headcounts(db, [d.id for d in departments])
    return [
        DepartmentRead.model_validate(d).model_copy(update={"headcount": counts.get(d.id, 0)})
        for d in departments
    ]


def _ensure_unique(db: Session, name: str | None, code: str | None, exclude_id: int | None = None) -> None:
    conditions = []
    if name:
        conditions.append(func.lower(Department.name) == name.lower())
    if code:
        conditions.append(Department.code == code)
    if not conditions:
        return
    stmt = select(Department).where(or_(*conditions))
    if exclude_id is not None:
        stmt = stmt.where(Department.id != exclude_id)
    if db.scalar(stmt) is not None:
        raise ConflictError("A department with this name or code already exists", {"name": name, "code": code})


def list_departments(
    db: Session, skip: int, limit: int, search: str | None = None
) -> tuple[list[Department], int]:
    stmt = select(Department).order_by(Department.name)
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(or_(Department.name.ilike(term), Department.code.ilike(term)))
    return paginate(db, stmt, skip, limit)


def create_department(db: Session, data: DepartmentCreate) -> Department:
    _ensure_unique(db, data.name, data.code)
    department = Department(**data.model_dump())
    db.add(department)
    db.commit()
    db.refresh(department)
    return department


def update_department(db: Session, department_id: int, data: DepartmentUpdate) -> Department:
    department = get_department(db, department_id)
    _ensure_unique(db, data.name, data.code, exclude_id=department.id)
    apply_updates(department, data)
    db.commit()
    db.refresh(department)
    return department


def delete_department(db: Session, department_id: int) -> None:
    department = get_department(db, department_id)
    has_employees = db.scalar(select(Employee.id).where(Employee.department_id == department_id).limit(1))
    if has_employees is not None:
        raise ConflictError("Move or remove this department's employees before deleting it")
    has_jobs = db.scalar(select(JobPosting.id).where(JobPosting.department_id == department_id).limit(1))
    if has_jobs is not None:
        raise ConflictError("This department has job postings; reassign or delete them first")
    db.delete(department)
    db.commit()


def list_department_employees(
    db: Session, department_id: int, skip: int, limit: int, include_terminated: bool = False
) -> tuple[list[Employee], int]:
    get_department(db, department_id)
    stmt = (
        select(Employee)
        .options(selectinload(Employee.department))
        .where(Employee.department_id == department_id)
        .order_by(Employee.last_name, Employee.first_name, Employee.id)
    )
    if not include_terminated:
        stmt = stmt.where(Employee.status != EmployeeStatus.TERMINATED)
    return paginate(db, stmt, skip, limit)


def assign_employee(db: Session, department_id: int, employee_id: int) -> Employee:
    department = get_department(db, department_id)
    employee = get_employee(db, employee_id)
    if employee.status == EmployeeStatus.TERMINATED:
        raise ConflictError("Terminated employees cannot be assigned to a department")
    employee.department = department
    db.commit()
    db.refresh(employee)
    return employee


def unassign_employee(db: Session, department_id: int, employee_id: int) -> None:
    get_department(db, department_id)
    employee = get_employee(db, employee_id)
    if employee.department_id != department_id:
        raise NotFoundError(
            "Employee is not in this department",
            {"employee_id": employee_id, "department_id": department_id},
        )
    employee.department = None
    db.commit()
