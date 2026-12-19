"""Fill the database with realistic, self-generated sample data.

Run from the project root:

    uv run python -m api.app.seed           # only if the database is empty
    uv run python -m api.app.seed --reset   # drop all tables and start again

Data goes through the same services as the API, so it obeys the same rules, and bank,
DBS and right-to-work checks are made against the simulated providers.
All names and contact details are fictional.
"""

import argparse
import random
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

import api.app.modules.models  # noqa: F401  (registers every table)
from api.app.core.database import Base, SessionLocal, engine, init_db
from api.app.core.security import Role
from api.app.modules.auth import service as auth_service
from api.app.modules.auth.models import User
from api.app.modules.auth.schemas import UserCreate
from api.app.modules.departments import service as department_service
from api.app.modules.departments.schemas import DepartmentCreate
from api.app.modules.employees import service as employee_service
from api.app.modules.employees.models import Employee, EmployeeStatus, EmploymentType
from api.app.modules.employees.schemas import EmployeeCreate, EmployeeUpdate
from api.app.modules.integrations import service as integration_service
from api.app.modules.integrations.providers import data as provider_data
from api.app.modules.integrations.providers.registry import (
    get_bank_provider,
    get_dbs_provider,
    get_right_to_work_provider,
)
from api.app.modules.integrations.providers.base import DbsLevel
from api.app.modules.integrations.schemas import DbsCheckRequest, RightToWorkCheckRequest
from api.app.modules.payroll import service as payroll_service
from api.app.modules.payroll.models import PayrollStatus
from api.app.modules.payroll.schemas import PayrollDetailUpsert, PayrollRunCreate
from api.app.modules.recruitment import service as recruitment_service
from api.app.modules.recruitment.models import (
    ApplicationStatus,
    Interview,
    InterviewStatus,
    InterviewType,
    JobStatus,
)
from api.app.modules.recruitment.schemas import (
    ApplicationCreate,
    ApplicationStatusUpdate,
    HireRequest,
    InterviewCreate,
    JobPostingCreate,
    JobPostingUpdate,
)

PASSWORD = "Password123!"
STAFF_DOMAIN = "hrkit.example.com"

STAFF_USERS = [
    ("admin", "System Administrator", Role.ADMIN),
    ("hr.manager", "Helen Carter", Role.HR_MANAGER),
    ("payroll", "Raj Patel", Role.PAYROLL_OFFICER),
    ("recruiter", "Sophie Turner", Role.RECRUITER),
    ("employee", "Tom Reed", Role.EMPLOYEE),
]

# name, code, location, budget, description, [(job title, min salary, max salary)]
DEPARTMENTS = [
    ("Human Resources", "HR", "London", 450_000, "People, policy and employee relations",
     [("HR Advisor", 30_000, 38_000), ("HR Business Partner", 45_000, 58_000), ("HR Coordinator", 26_000, 31_000)]),
    ("Finance", "FIN", "London", 620_000, "Accounts, payroll and financial planning",
     [("Accountant", 40_000, 55_000), ("Finance Analyst", 35_000, 46_000), ("Payroll Specialist", 30_000, 38_000)]),
    ("Engineering", "ENG", "Manchester", 1_800_000, "Product development and platform engineering",
     [("Software Engineer", 45_000, 70_000), ("Senior Software Engineer", 65_000, 90_000), ("QA Engineer", 38_000, 52_000)]),
    ("Sales", "SAL", "Birmingham", 900_000, "New business and account management",
     [("Account Executive", 30_000, 42_000), ("Sales Manager", 50_000, 65_000), ("Business Development Rep", 26_000, 32_000)]),
    ("Marketing", "MKT", "Bristol", 520_000, "Brand, campaigns and communications",
     [("Marketing Executive", 28_000, 36_000), ("Content Strategist", 34_000, 45_000)]),
    ("Operations", "OPS", "Leeds", 760_000, "Facilities, logistics and customer support",
     [("Operations Coordinator", 27_000, 34_000), ("Support Specialist", 25_000, 30_000), ("Operations Manager", 48_000, 60_000)]),
]

FIRST_NAMES = [
    "Oliver", "Amelia", "Mohammed", "Isla", "Jack", "Ava", "Harry", "Mia", "George", "Emily",
    "Noah", "Grace", "Arjun", "Chloe", "Leo", "Zara", "Ethan", "Hannah", "Kwame", "Lucy",
    "Daniel", "Aisha", "Samuel", "Ella", "Ryan", "Freya", "Tariq", "Megan", "Liam", "Niamh",
]
LAST_NAMES = [
    "Smith", "Jones", "Williams", "Taylor", "Brown", "Davies", "Evans", "Wilson", "Thomas", "Roberts",
    "Khan", "Patel", "Walker", "Wright", "Robinson", "Thompson", "Hughes", "Edwards", "Green", "Hall",
    "Mensah", "Clarke", "Murphy", "Ali", "Campbell", "Kelly", "Begum", "Morgan", "Shaw", "Nowak",
]
STREETS = ["High Street", "Station Road", "Church Lane", "Victoria Road", "Mill Lane", "Park Avenue", "Queens Road"]
NI_LETTERS = "ABCEGHJKLMNPRSTWXYZ"


def _random_date(rng: random.Random, start: date, end: date) -> date:
    return start + timedelta(days=rng.randrange((end - start).days + 1))


def _ni_number(rng: random.Random, index: int) -> str:
    return f"{rng.choice(NI_LETTERS)}{rng.choice(NI_LETTERS)}{100000 + index * 7919 % 900000:06d}{rng.choice('ABCD')}"


def _previous_months(today: date, count: int) -> list[tuple[date, date]]:
    """The last `count` complete calendar months, oldest first."""
    periods = []
    first_of_month = today.replace(day=1)
    for _ in range(count):
        end = first_of_month - timedelta(days=1)
        first_of_month = end.replace(day=1)
        periods.append((first_of_month, end))
    return list(reversed(periods))


def seed_users(db: Session) -> dict[Role, User]:
    users = {}
    for local_part, name, role in STAFF_USERS:
        users[role] = auth_service.create_user(
            db, UserCreate(email=f"{local_part}@{STAFF_DOMAIN}", full_name=name, role=role, password=PASSWORD)
        )
    return users


def seed_departments(db: Session) -> list:
    return [
        department_service.create_department(
            db,
            DepartmentCreate(name=name, code=code, location=location, budget=Decimal(budget), description=description),
        )
        for name, code, location, budget, description, _ in DEPARTMENTS
    ]


def seed_employees(db: Session, rng: random.Random, departments: list) -> list[tuple[Employee, Decimal]]:
    """Create employees and return each with the salary to give them."""
    people = [(rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES), None) for _ in range(38)]
    # People the simulated providers recognise, to show DBS and right-to-work outcomes.
    people += [("Morgan", "Blake", date(1988, 4, 12)), ("Amara", "Okafor", date(1992, 3, 14))]

    created = []
    for i, (first, last, dob) in enumerate(people):
        dept_index = i % len(DEPARTMENTS)
        title, low, high = rng.choice(DEPARTMENTS[dept_index][5])
        employee = employee_service.create_employee(
            db,
            EmployeeCreate(
                first_name=first,
                last_name=last,
                email=f"{first}.{last}{i + 1}@{STAFF_DOMAIN}".lower(),
                phone=f"07{rng.randrange(100, 999)} {rng.randrange(100000, 999999)}",
                date_of_birth=dob or _random_date(rng, date(1965, 1, 1), date(2003, 12, 31)),
                national_insurance_number=_ni_number(rng, i),
                address=f"{rng.randrange(1, 220)} {rng.choice(STREETS)}, {DEPARTMENTS[dept_index][2]}",
                job_title=title,
                employment_type=rng.choices(
                    [EmploymentType.FULL_TIME, EmploymentType.PART_TIME, EmploymentType.CONTRACT], [80, 12, 8]
                )[0],
                hire_date=_random_date(rng, date(2015, 1, 1), date(2026, 6, 30)),
                department_id=departments[dept_index].id,
            ),
        )
        salary = Decimal(rng.randrange(low, high + 1, 500))
        created.append((employee, salary))

    # A few employees who are not simply active.
    for (employee, _), status in zip(created[3:8], [EmployeeStatus.ON_LEAVE, EmployeeStatus.ON_LEAVE,
                                                    EmployeeStatus.SUSPENDED, EmployeeStatus.TERMINATED,
                                                    EmployeeStatus.TERMINATED], strict=True):
        update = EmployeeUpdate(status=status)
        if status == EmployeeStatus.TERMINATED:
            update.termination_date = _random_date(rng, max(employee.hire_date, date(2026, 1, 1)), date(2026, 8, 31))
        employee_service.update_employee(db, employee.id, update)
    return created


def seed_checks(db: Session, rng: random.Random, employees: list[tuple[Employee, Decimal]], hr: User) -> None:
    dbs, rtw = get_dbs_provider(), get_right_to_work_provider()
    for employee, _ in employees:
        if employee.status == EmployeeStatus.TERMINATED:
            continue
        integration_service.run_dbs_check(
            db, dbs, DbsCheckRequest(employee_id=employee.id, level=DbsLevel.STANDARD), hr.id
        )
        if employee.last_name == "Okafor":
            share_code = "W7K2M9P4Q"  # time-limited permission in the Home Office dataset
        else:
            prefix = rng.choices("UT", [85, 15])[0]
            share_code = prefix + "".join(rng.choices("ABCDEFGHJKLMNPQRSTVWXY23456789", k=8))
        integration_service.run_right_to_work_check(
            db, rtw, RightToWorkCheckRequest(employee_id=employee.id, share_code=share_code), hr.id
        )


def seed_payroll(db: Session, rng: random.Random, employees: list[tuple[Employee, Decimal]], payroll: User) -> None:
    bank = get_bank_provider()
    sort_codes = list(provider_data.SORT_CODES)
    for employee, salary in employees:
        if employee.status == EmployeeStatus.TERMINATED:
            continue
        payroll_service.upsert_payroll_detail(
            db,
            employee.id,
            PayrollDetailUpsert(
                annual_salary=salary,
                tax_code=rng.choices(["1257L", "BR", "1100L"], [85, 5, 10])[0],
                pension_rate=rng.choice([Decimal("3"), Decimal("5"), Decimal("5"), Decimal("8")]),
                bank_account_name=employee.full_name,
                bank_sort_code=rng.choice(sort_codes),
                bank_account_number=provider_data.generate_account_number(rng),
            ),
            bank,
            payroll.id,
        )

    # Three months of payroll: the older two paid, the latest approved and awaiting payment.
    periods = _previous_months(date.today(), 3)
    for index, (start, end) in enumerate(periods):
        payroll_service.run_payroll(db, PayrollRunCreate(period_start=start, period_end=end))
        records, _ = payroll_service.list_records(db, 0, 1000, period_start=start, status=PayrollStatus.DRAFT)
        for record in records:
            payroll_service.approve_record(db, record.id)
            if index < len(periods) - 1:
                payroll_service.pay_record(db, record.id, bank)


def seed_recruitment(db: Session, rng: random.Random, departments: list, users: dict[Role, User]) -> None:
    today = date.today()
    jobs_spec = [
        ("Senior Software Engineer", 2, 2, EmploymentType.FULL_TIME, "Manchester (hybrid)", 65_000, 85_000),
        ("HR Advisor", 0, 1, EmploymentType.FULL_TIME, "London", 30_000, 37_000),
        ("Account Executive", 3, 3, EmploymentType.FULL_TIME, "Birmingham", 30_000, 40_000),
        ("Payroll Specialist", 1, 1, EmploymentType.PART_TIME, "London", 30_000, 36_000),
        ("Support Specialist", 5, 2, EmploymentType.TEMPORARY, "Leeds", 25_000, 29_000),
        ("Content Strategist", 4, 1, EmploymentType.CONTRACT, "Remote", 38_000, 45_000),
    ]
    interviewers = [users[Role.RECRUITER], users[Role.HR_MANAGER]]
    next_slot = datetime.combine(today + timedelta(days=1), datetime.min.time()).replace(hour=9)
    candidate_number = 0

    for job_index, (title, dept_index, vacancies, emp_type, location, low, high) in enumerate(jobs_spec):
        job = recruitment_service.create_job(
            db,
            JobPostingCreate(
                title=title,
                department_id=departments[dept_index].id,
                description=f"We are looking for a {title} to join our {DEPARTMENTS[dept_index][0]} team.",
                employment_type=emp_type,
                location=location,
                salary_min=Decimal(low),
                salary_max=Decimal(high),
                vacancies=vacancies,
                opening_date=today - timedelta(days=rng.randrange(20, 60)),
                closing_date=today + timedelta(days=rng.randrange(10, 45)),
            ),
        )

        for app_index in range(rng.randrange(4, 8)):
            candidate_number += 1
            first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
            application = recruitment_service.create_application(
                db,
                job.id,
                ApplicationCreate(
                    first_name=first,
                    last_name=last,
                    email=f"{first}.{last}.{candidate_number}@example.com".lower(),
                    phone=f"07{rng.randrange(100, 999)} {rng.randrange(100000, 999999)}",
                    cv_url=f"https://files.example.com/cv/{candidate_number}.pdf",
                    source=rng.choice(["website", "referral", "agency", "job board"]),
                ),
            )
            application.applied_at = datetime.now(UTC) - timedelta(days=rng.randrange(1, 20), hours=rng.randrange(24))

            target = rng.choices(
                [ApplicationStatus.APPLIED, ApplicationStatus.SCREENING, ApplicationStatus.INTERVIEW,
                 ApplicationStatus.OFFERED, ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN],
                [20, 20, 25, 10, 20, 5],
            )[0]
            if job_index == 1 and app_index == 0:
                target = ApplicationStatus.OFFERED  # hired below, to show the full pipeline
            path = [ApplicationStatus.SCREENING, ApplicationStatus.INTERVIEW, ApplicationStatus.OFFERED]
            if target == ApplicationStatus.APPLIED:
                steps = []
            elif target in path:
                steps = path[: path.index(target) + 1]
            elif target == ApplicationStatus.REJECTED:
                steps = path[: rng.randrange(0, 3)] + [ApplicationStatus.REJECTED]
            else:
                steps = [ApplicationStatus.WITHDRAWN]

            for step in steps:
                reached_interview = step in (ApplicationStatus.OFFERED, ApplicationStatus.REJECTED) and (
                    application.status == ApplicationStatus.INTERVIEW
                )
                if reached_interview:
                    # A completed first-round interview before the decision.
                    start = datetime.now(UTC).replace(tzinfo=None, minute=0, second=0, microsecond=0) - timedelta(
                        days=rng.randrange(2, 10), hours=rng.randrange(0, 6)
                    )
                    db.add(Interview(
                        application_id=application.id,
                        interviewer_id=rng.choice(interviewers).id,
                        interview_type=rng.choice(list(InterviewType)),
                        scheduled_at=start,
                        ends_at=start + timedelta(minutes=60),
                        duration_minutes=60,
                        location="Video call",
                        status=InterviewStatus.COMPLETED,
                        score=4 if step == ApplicationStatus.OFFERED else rng.choice([1, 2, 3]),
                        feedback="Strong communication and relevant experience."
                        if step == ApplicationStatus.OFFERED
                        else "Did not meet the technical requirements for the role.",
                    ))
                    db.commit()
                recruitment_service.change_status(
                    db,
                    application.id,
                    ApplicationStatusUpdate(
                        status=step,
                        reason="Not enough relevant experience" if step == ApplicationStatus.REJECTED else None,
                    ),
                )

            if target == ApplicationStatus.INTERVIEW:
                # An upcoming interview, on weekdays during working hours.
                while next_slot.weekday() >= 5 or not 9 <= next_slot.hour < 17:
                    next_slot += timedelta(hours=1)
                recruitment_service.schedule_interview(
                    db,
                    application.id,
                    InterviewCreate(
                        scheduled_at=next_slot.replace(tzinfo=UTC),
                        duration_minutes=45,
                        interview_type=rng.choice([InterviewType.VIDEO, InterviewType.IN_PERSON]),
                        interviewer_id=rng.choice(interviewers).id,
                        location="Meeting room 2" if job_index % 2 else "https://meet.example.com/hrkit-interview",
                    ),
                )
                next_slot += timedelta(hours=1)

        if job_index == 1:
            # Hire the first offered candidate for the single HR Advisor vacancy, filling the job.
            offered, _ = recruitment_service.list_applications(db, 0, 1, job.id, ApplicationStatus.OFFERED)
            if offered:
                recruitment_service.hire_applicant(
                    db, offered[0].id, HireRequest(date_of_birth=date(1994, 5, 9), hire_date=today + timedelta(days=14))
                )
        if job_index == 5:
            recruitment_service.update_job(db, job.id, JobPostingUpdate(status=JobStatus.CLOSED))


def seed(db: Session) -> None:
    rng = random.Random(2026)
    users = seed_users(db)
    departments = seed_departments(db)
    employees = seed_employees(db, rng, departments)
    seed_checks(db, rng, employees, users[Role.HR_MANAGER])
    seed_payroll(db, rng, employees, users[Role.PAYROLL_OFFICER])
    seed_recruitment(db, rng, departments, users)


def main() -> None:
    parser = argparse.ArgumentParser(description="Load sample HR data.")
    parser.add_argument("--reset", action="store_true", help="drop all tables and reload the sample data")
    args = parser.parse_args()

    if args.reset:
        Base.metadata.drop_all(bind=engine)
    init_db()
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)) is not None:
            print("The database already has data. Run with --reset to replace it.")
            return
        seed(db)

    print("Sample data loaded. Sign in with any of these accounts (password: %s):" % PASSWORD)
    for local_part, _, role in STAFF_USERS:
        print(f"  {role.value:<16} {local_part}@{STAFF_DOMAIN}")


if __name__ == "__main__":
    main()
