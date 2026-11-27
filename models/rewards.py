from sqlalchemy import ForeignKey, String, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base


class Reward(Base):

    __tablename__ = "rewards"

    reward_id: Mapped[int] = mapped_column(primary_key=True)

    card_id: Mapped[int] = mapped_column(
        ForeignKey("credit_cards.card_id"),
        nullable=False
    )

    spend_category: Mapped[str] = mapped_column(String(100))

    reward_type: Mapped[str] = mapped_column(String(50))

    reward_rate: Mapped[float | None] = mapped_column(Numeric(10, 2))

    reward_unit: Mapped[str | None] = mapped_column(String(50))

    monthly_cap: Mapped[float | None] = mapped_column(Numeric(12, 2))

    exclusions: Mapped[str | None] = mapped_column(Text)
    