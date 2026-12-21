import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, field_validator

from api.app.core.schemas import ORMModel, UtcDatetimeOut

MAX_IMAGE_BYTES = 256 * 1024
_DATA_URL = re.compile(r"^data:image/(png|svg\+xml|jpeg|webp);base64,([A-Za-z0-9+/]+={0,2})$")


def _check_image(value: str | None) -> str | None:
    if value is None:
        return None
    match = _DATA_URL.match(value)
    if not match:
        raise ValueError("must be a PNG, SVG, JPEG or WebP image")
    if len(match.group(2)) * 3 // 4 > MAX_IMAGE_BYTES:
        raise ValueError("must be 256 KB or smaller")
    return value


Image = Annotated[str | None, Field(default=None, max_length=400_000), AfterValidator(_check_image)]


def _channel(value: int) -> float:
    c = value / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def contrast_with_white(hex_colour: str) -> float:
    r, g, b = (int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))
    luminance = 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)
    return 1.05 / (luminance + 0.05)


class WorkspaceUpdate(BaseModel):
    company_name: str = Field(min_length=1, max_length=100)
    brand_color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    login_headline: str | None = Field(default=None, max_length=150)
    login_message: str | None = Field(default=None, max_length=500)
    logo: Image
    icon: Image

    @field_validator("company_name")
    @classmethod
    def _name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("cannot be blank")
        return value.strip()

    @field_validator("login_headline", "login_message")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("brand_color")
    @classmethod
    def _readable(cls, value: str) -> str:
        # The colour sits behind white text (buttons, the sign-in panel), so it must pass WCAG AA (4.5:1).
        if contrast_with_white(value) < 4.5:
            raise ValueError("is too light for white text; choose a darker colour")
        return value.upper()


class WorkspaceRead(ORMModel):
    company_name: str
    brand_color: str
    login_headline: str | None
    login_message: str | None
    logo: str | None
    icon: str | None
    updated_at: UtcDatetimeOut | None = None
