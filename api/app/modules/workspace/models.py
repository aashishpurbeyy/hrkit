from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from api.app.core.database import Base, TimestampMixin


class WorkspaceSettings(TimestampMixin, Base):
    """How the company appears in hrkit: name, colour, logos and the sign-in page. There is only ever one row."""

    __tablename__ = "workspace_settings"

    company_name: Mapped[str] = mapped_column(String(100))
    brand_color: Mapped[str] = mapped_column(String(7))
    login_headline: Mapped[str | None] = mapped_column(String(150))
    login_message: Mapped[str | None] = mapped_column(String(500))
    # Small images stored inline as data: URLs, so no file storage is needed.
    logo: Mapped[str | None] = mapped_column(Text)
    icon: Mapped[str | None] = mapped_column(Text)
