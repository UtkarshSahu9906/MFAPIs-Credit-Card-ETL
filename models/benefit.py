from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base


class Benefit(Base):

    __tablename__ = "benefits"

    benefit_id: Mapped[int] = mapped_column(primary_key=True)

    card_id: Mapped[int] = mapped_column(
        ForeignKey("credit_cards.card_id"),
        nullable=False
    )

    benefit_type: Mapped[str] = mapped_column(String(100))

    benefit_description: Mapped[str] = mapped_column(Text)

    frequency: Mapped[str | None] = mapped_column(String(100))

    conditions: Mapped[str | None] = mapped_column(Text)