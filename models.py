
from datetime import datetime

from sqlalchemy import (
    Integer,
    String,
    DateTime,
    func
)
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class Configuration(Base):

    __tablename__ = "configurations"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    configuration_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    q: Mapped[str] = mapped_column(
        String(500),
        nullable=False
    )

    location: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    hl: Mapped[str] = mapped_column(
        String(10),
        default="en",
        nullable=False
    )

    gl: Mapped[str] = mapped_column(
        String(10),
        default="in",
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.current_timestamp(),
        nullable=False
    )

