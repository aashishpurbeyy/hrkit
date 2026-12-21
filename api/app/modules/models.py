"""Imports every ORM model so SQLAlchemy knows all tables and relationships before use."""

from api.app.modules.auth.models import User
from api.app.modules.departments.models import Department
from api.app.modules.employees.models import Employee
from api.app.modules.integrations.models import ExternalCheck
from api.app.modules.payroll.models import PayrollDetail, PayrollRecord
from api.app.modules.recruitment.models import Interview, JobApplication, JobPosting
from api.app.modules.workspace.models import WorkspaceSettings

__all__ = [
    "Department",
    "Employee",
    "ExternalCheck",
    "Interview",
    "JobApplication",
    "JobPosting",
    "PayrollDetail",
    "PayrollRecord",
    "User",
    "WorkspaceSettings",
]
