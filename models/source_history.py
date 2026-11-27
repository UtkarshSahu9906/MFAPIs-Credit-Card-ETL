from sqlalchemy import String, Text, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime, timezone

from models.base import Base


class SourceHistory(Base):

    __tablename__ = "source_history"

    source_id: Mapped[int] = mapped_column(primary_key=True)

    entity_id: Mapped[int] = mapped_column(nullable=False)

    source_url: Mapped[str] = mapped_column(Text, nullable=False)

    source_type: Mapped[str] = mapped_column(String(50))

    extracted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    content_hash: Mapped[str | None] = mapped_column(String(64))

    verification_status: Mapped[str] = mapped_column(
        String(30),
        default="PENDING"
    )