from sqlalchemy import ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base


class Eligibility(Base):

    __tablename__ = "eligibility"

    eligibility_id: Mapped[int] = mapped_column(primary_key=True)

    card_id: Mapped[int] = mapped_column(
        ForeignKey("credit_cards.card_id"),
        nullable=False
    )

    minimum_age: Mapped[int | None] = mapped_column(Integer)

    maximum_age: Mapped[int | None] = mapped_column(Integer)

    minimum_monthly_salary: Mapped[float | None] = mapped_column(Numeric(12, 2))

    minimum_annual_income: Mapped[float | None] = mapped_column(Numeric(12, 2))

    employment_type: Mapped[str | None] = mapped_column(String(100))

    eligibility_notes: Mapped[str | None] = mapped_column(Text)