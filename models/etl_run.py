from sqlalchemy import String, DateTime, Integer
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime, timezone

from models.base import Base


class ETLRun(Base):

    __tablename__ = "etl_runs"

    run_id: Mapped[int] = mapped_column(primary_key=True)

    status: Mapped[str] = mapped_column(String(30))

    records_extracted: Mapped[int] = mapped_column(Integer, default=0)

    records_loaded: Mapped[int] = mapped_column(Integer, default=0)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    error_message: Mapped[str | None] = mapped_column(String(1000))