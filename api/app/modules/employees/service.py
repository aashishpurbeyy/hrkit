import secrets
from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from api.app.core.database import apply_updates, paginate
from api.app.core.exceptions import ConflictError, NotFoundError, ValidationError
from api.app.modules.departments.models import Department
from api.app.modules.employees.models import Employee, EmployeeStatus, EmploymentType
from api.app.modules.employees.schemas import EmployeeCreate, EmployeeUpdate


def get_employee(db: Session, employee_id: int) -> Employee:
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise NotFoundError("Employee not found", {"employee_id": employee_id})
    return employee


def _check_department_exists(db: Session, department_id: int | None) -> None:
    if department_id is not None and db.get(Department, department_id) is None:
        raise NotFoundError("Department not found", {"department_id": department_id})


def _ensure_unique(
    db: Session, email: str | None, ni_number: str | None, exclude_id: int | None = None
) -> None:
    def taken(condition) -> bool:
        stmt = select(Employee.id).where(condition)
        if exclude_id is not None:
            stmt = stmt.where(Employee.id != exclude_id)
        return db.scalar(stmt) is not None

    if email and taken(Employee.email == email):
        raise ConflictError("An employee with this email already exists", {"email": email})
    if ni_number and taken(Employee.national_insurance_number == ni_number):
        raise ConflictError(
            "An employee with this National Insurance number already exists",
            {"national_insurance_number": ni_number},
        )


def generate_employee_number() -> str:
    return f"EMP-{secrets.token_hex(4).upper()}"


def list_employees(
    db: Session,
    skip: int,
    limit: int,
    department_id: int | None = None,
    status: EmployeeStatus | None = None,
    employment_type: EmploymentType | None = None,
    search: str | None = None,
) -> tuple[list[Employee], int]:
    stmt = select(Employee).options(selectinload(Employee.department)).order_by(Employee.id)
    if department_id is not None:
        stmt = stmt.where(Employee.department_id == department_id)
    if status is not None:
        stmt = stmt.where(Employee.status == status)
    if employment_type is not None:
        stmt = stmt.where(Employee.employment_type == employment_type)
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Employee.first_name.ilike(term),
                Employee.last_name.ilike(term),
                Employee.email.ilike(term),
                Employee.employee_number.ilike(term),
                Employee.job_title.ilike(term),
            )
        )
    return paginate(db, stmt, skip, limit)


def list_directory(
    db: Session,
    skip: int,
    limit: int,
    department_id: int | None = None,
    search: str | None = None,
) -> tuple[list[Employee], int]:
    """Current staff (everyone not terminated), searchable by name, email and job title only."""
    stmt = (
        select(Employee)
        .options(selectinload(Employee.department))
        .where(Employee.status != EmployeeStatus.TERMINATED)
        .order_by(Employee.first_name, Employee.last_name, Employee.id)
    )
    if department_id is not None:
        stmt = stmt.where(Employee.department_id == department_id)
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Employee.first_name.ilike(term),
                Employee.last_name.ilike(term),
                Employee.email.ilike(term),
                Employee.job_title.ilike(term),
            )
        )
    return paginate(db, stmt, skip, limit)


def get_by_email(db: Session, email: str) -> Employee:
    """The employee record for a sign-in email. Accounts and records are matched by email only."""
    employee = db.scalars(
        select(Employee)
        .options(selectinload(Employee.department))
        .where(func.lower(Employee.email) == email.strip().lower())
    ).first()
    if employee is None:
        raise NotFoundError("No employee record matches your email")
    return employee


def get_directory_entry(db: Session, employee_id: int) -> Employee:
    """One colleague from the directory; leavers are treated as not found."""
    employee = get_employee(db, employee_id)
    if employee.status == EmployeeStatus.TERMINATED:
        raise NotFoundError("Employee not found", {"employee_id": employee_id})
    return employee


def create_employee(db: Session, data: EmployeeCreate) -> Employee:
    email = data.email.lower()
    _ensure_unique(db, email, data.national_insurance_number)
    _check_department_exists(db, data.department_id)
    employee = Employee(
        **data.model_dump(exclude={"email"}),
        email=email,
        employee_number=generate_employee_number(),
    )
    if employee.status == EmployeeStatus.TERMINATED:
        employee.termination_date = date.today()
    db.add(employee)
    db.commit()
    db.refresh(employee)
    return employee


def update_employee(db: Session, employee_id: int, data: EmployeeUpdate) -> Employee:
    employee = get_employee(db, employee_id)
    if data.email is not None:
        data.email = data.email.lower()
    _ensure_unique(db, data.email, data.national_insurance_number, exclude_id=employee.id)
    if "department_id" in data.model_fields_set:
        _check_department_exists(db, data.department_id)

    apply_updates(employee, data)

    # Keep status and termination date consistent.
    if employee.status == EmployeeStatus.TERMINATED:
        employee.termination_date = employee.termination_date or date.today()
    elif data.termination_date is not None:
        raise ValidationError("termination_date can only be set for terminated employees")
    else:
        employee.termination_date = None
    if employee.termination_date and employee.termination_date < employee.hire_date:
        raise ValidationError("termination_date cannot be before hire_date")

    db.commit()
    db.refresh(employee)
    return employee


def delete_employee(db: Session, employee_id: int) -> None:
    """Permanently remove an employee with their payroll records and check history."""
    db.delete(get_employee(db, employee_id))
    db.commit()
