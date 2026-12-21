"""Collects every module's routes into one router, mounted under the API prefix in main.py."""

from fastapi import APIRouter

from api.app.modules.auth.router import router as auth_router
from api.app.modules.auth.router import users_router
from api.app.modules.departments.router import router as departments_router
from api.app.modules.employees.router import router as employees_router
from api.app.modules.integrations.router import router as integrations_router
from api.app.modules.payroll.router import router as payroll_router
from api.app.modules.recruitment.router import router as recruitment_router
from api.app.modules.workspace.router import router as workspace_router

api_router = APIRouter()
for router in (
    auth_router,
    users_router,
    employees_router,
    departments_router,
    payroll_router,
    recruitment_router,
    integrations_router,
    workspace_router,
):
    api_router.include_router(router)
