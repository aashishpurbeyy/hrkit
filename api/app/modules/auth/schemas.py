from pydantic import BaseModel, EmailStr, Field

from api.app.core.schemas import ORMModel, UtcDatetimeOut
from api.app.core.security import Role


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Token lifetime in seconds")
    role: Role


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=150)
    role: Role = Role.EMPLOYEE
    password: str = Field(min_length=8, max_length=128)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    role: Role | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserRead(ORMModel):
    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool
    last_login_at: UtcDatetimeOut | None
    created_at: UtcDatetimeOut
    employee_id: int | None = Field(default=None, description="The employee record with the same email, if any")
